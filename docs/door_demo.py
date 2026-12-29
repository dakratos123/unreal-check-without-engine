"""Run four isolated cases against a trusted Unreal Check source checkout."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

INCLUDE = '#include "Door.generated.h"'
CASES = [
    ('Missing registration', 'Door.cpp', 'DOREPLIFETIME(ADoor, bOpen);', ''),
    ('Two RPC targets', 'Door.h', 'Server, Reliable', 'Server, Client, Reliable'),
    ('Two reliability flags', 'Door.h', 'Server, Reliable', 'Server, Reliable, Unreliable'),
    ('Duplicate header', 'Door.h', INCLUDE, INCLUDE + '\n' + INCLUDE),
]


def scan(root, copy):
    run = subprocess.run(
        [sys.executable, str(root / 'unreal_check.py'), str(copy),
         '--format', 'json', '--no-cache'],
        capture_output=True, encoding='utf-8')
    if run.returncode not in (0, 1):
        raise RuntimeError(run.stderr or 'Incomplete scan')
    return [row['message'] for row in json.loads(run.stdout)['findings']
            if row['level'] == 'error']


def main(root):
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / 'Fine'
        shutil.copytree(root / 'tests' / 'Fine', copy)
        if scan(root, copy):
            raise RuntimeError('Expected a clean starting fixture')
        for label, name, before, after in CASES:
            target = copy / 'Source' / 'Fine' / name
            original = target.read_bytes()
            if original.count(before.encode()) != 1:
                raise RuntimeError(f'Fixture changed in {name}')
            target.write_bytes(original.replace(before.encode(), after.encode()))
            errors = scan(root, copy)
            print(label, ' | '.join(errors) or 'no error', sep=' -> ')
            target.write_bytes(original)
        if scan(root, copy):
            raise RuntimeError('Unexpected error after restoring the fixture')
        print('Zero errors before and after the four cases.')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
