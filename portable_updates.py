"""Optional side-by-side source updates. No project paths leave this process."""
from pathlib import Path
import json
import re
import tempfile
import urllib.request
import zipfile

REPO='dakratos123/unreal-check-without-engine'


def stage(folder):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    with urllib.request.urlopen(f'https://api.github.com/repos/{REPO}/commits/main',timeout=15) as response:
        sha=json.loads(response.read(2*1024*1024))['sha']
    if not re.fullmatch('[0-9a-f]{40}',sha):
        raise ValueError('Unexpected commit identifier')
    dest=folder/f'UnrealCheck-{sha}.zip'
    if dest.exists():
        return dest
    url=f'https://codeload.github.com/{REPO}/zip/{sha}'
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path=Path(temp)/'source.zip'
        with urllib.request.urlopen(url,timeout=30) as response, path.open('wb') as out:
            while True:
                data=response.read(65536)
                if not data:
                    break
                out.write(data)
                if out.tell()>32*1024**2:
                    raise ValueError('Unexpected source archive size')
        with zipfile.ZipFile(path) as archive:
            prefix=REPO.split('/')[1]+'-'+sha+'/'
            if not all(prefix+f in archive.namelist() for f in ('desktop.py','unreal_check.py','Start.cmd')):
                raise ValueError('Incomplete source archive')
            if sum(f.file_size for f in archive.infolist())>128*1024**2 or archive.testzip():
                raise ValueError('Invalid source archive')
        path.rename(dest)
    return dest
