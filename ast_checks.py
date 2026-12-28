"""Inspect filtered Clang JSON ASTs for risky work in tick methods."""
import json
import subprocess
import tempfile
from pathlib import Path


def walk_nodes(node):
    yield node
    for child in node.get('inner', []):
        yield from walk_nodes(child)


def inspect_ast(raw, file, source):
    decoder = json.JSONDecoder()
    offset = 0
    while offset < len(raw):
        if raw[offset].isspace():
            offset += 1
            continue
        tree,offset = decoder.raw_decode(raw,offset)
        for method in walk_nodes(tree):
            if method.get('kind') != 'CXXMethodDecl' or method.get('name') not in ('Tick','TickComponent','NativeTick'):
                continue
            loc = method.get('loc',{})
            if 'includedFrom' in loc or loc.get('file','').replace('\\','/').split('/')[-1] != file.name:
                continue
            line = loc.get('presumedLine',loc.get('line',0)-1)
            if not 1 <= line <= len(source.splitlines()):
                continue
            for node in walk_nodes(method):
                if node.get('kind')=='CXXDynamicCastExpr':
                    yield line,'dynamic_cast inside Tick. Verify RTTI settings and cache stable casts.'
                if node.get('kind')=='CXXNewExpr' and not node.get('isPlacement'):
                    yield line,'Heap allocation inside Tick. Consider reusing storage.'


def run(flags, target, file, source):
    # Filter before JSON serialization to avoid dumping the entire C++ standard library.
    with tempfile.TemporaryFile() as output:
        try:
            result = subprocess.run(flags+['-Xclang','-ast-dump=json','-Xclang','-ast-dump-filter=Tick',str(target)],
                                    stdout=output,stderr=subprocess.PIPE,timeout=120,
                                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f'AST timeout: {file}') from exc
        if result.returncode or output.tell()>32*1024*1024:
            raise RuntimeError(f'AST unavailable or over 32 MiB for {file}')
        output.seek(0)
        yield from inspect_ast(output.read().decode('utf-8'),Path(file),source)
