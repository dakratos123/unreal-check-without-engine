"""Read-only inventory of Content files and literal /Game paths."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import re
import struct
import unreal_check as uc


def dimensions(f):
    with f.open('rb') as stream:
        header=stream.read(32)
    if header.startswith(b'\x89PNG\r\n\x1a\n') and header[12:16]==b'IHDR' and len(header)>=24:
        return struct.unpack('>II',header[16:24])
    if header[:2]==b'BM' and len(header)>=26:
        return tuple(map(abs,struct.unpack('<ii',header[18:26])))
    return None


def audit(root,limit=4096):
    root=Path(root).resolve()
    content=root/'Content'
    if not content.is_dir() or content.is_symlink():
        raise ValueError('Select a project containing a local Content folder')
    sizes=Counter()
    groups=defaultdict(list)
    packages=set()
    bad=[]
    large=[]
    refs=defaultdict(set)
    for f in uc.walk(content):
        if f.is_symlink() or not f.is_file():
            continue
        rel=f.relative_to(content)
        size=f.stat().st_size
        for parent in rel.parents:
            sizes[parent.as_posix()]+=size
        if size:
            groups[size].append(f)
        if f.suffix.lower() in ('.uasset','.umap'):
            packages.add('/Game/'+rel.with_suffix('').as_posix())
        if re.search(r'[^A-Za-z0-9_./-]',rel.as_posix()):
            bad.append(rel.as_posix())
        if f.suffix.lower() in ('.png','.bmp'):
            dims=dimensions(f)
            if dims and max(dims)>limit:
                large.append([rel.as_posix(),*dims])
    duplicates=[]
    for group in groups.values():
        if len(group)<2:
            continue
        hashed=defaultdict(list)
        for f in group:
            digest=hashlib.sha256()
            with f.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):
                    digest.update(chunk)
            hashed[digest.hexdigest()].append(f.relative_to(content).as_posix())
        duplicates.extend(v for v in hashed.values() if len(v)>1)
    for f in uc.walk(root):
        if f.suffix not in uc.SOURCES+('.ini',) or f.is_symlink():
            continue
        data=uc.strip_comments(f.read_text(encoding='utf-8-sig',errors='replace'))
        for m in re.finditer(r'''/Game/[\w/-]+(?=[.'":\s,)])''',data):
            if not m[0].endswith('/'):
                refs[m[0]].add(f.relative_to(root).as_posix())
    return {'bytesByFolder':dict(sizes.most_common()),'duplicates':duplicates,'unusualNames':bad,
            'largeSourceTextures':large,'missingLiteralPaths':{k:sorted(v) for k,v in refs.items() if k not in packages},
            'noTextReference':sorted(packages-refs.keys()),
            'note':'Binary references, dynamic loads and redirects are not resolved. Do not delete assets based on this list.'}
