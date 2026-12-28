"""python tests/test_all.py"""
import shutil, subprocess, sys, tempfile
from pathlib import Path
here = Path(__file__).resolve().parent; root = here.parent


def run(script, *args):
    r = subprocess.run([sys.executable, str(root/script), *map(str, args)], capture_output=True, text=True)
    return r.returncode, r.stdout+r.stderr


code, out = run('unreal_check.py', here/'Fine')
assert code == 0 and '0 errors, 0 warnings' in out, out
code, out = run('unreal_check.py', here/'Broken')
expected = ['the generated include must be the last one', 'ALamp::bLit: replicated, but there is no DOREPLIFETIME', 'OnRep_Watts is not a UFUNCTION', 'UHT does not know std::string',
            'use a sized type, not unsigned long', 'ALamp::Tags: a property of AActor has the same name', 'ServerSwitch: an RPC must be Reliable or Unreliable',
            'the parameter Watts repeats a property of ALamp', 'ServerDim_Implementation has no body', 'ClientFlash: an RPC cannot return a value', 'Blink: a UFUNCTION cannot be overloaded',
            'ALamp::Heat: a Blueprint property cannot be private', 'LampRow: GENERATED_BODY() is missing', 'LampRow: the name needs the prefix F']
missing = [e for e in expected if e not in out]
assert code == 1 and not missing, (missing, out)
assert 'Lamp.h:11: error: ALamp::bLit' in out, out
if shutil.which('clang++'):
    code, out = run('unreal_check.py', here/'Fine', '--types'); assert code == 0, out
    code, out = run('unreal_check.py', here/'Broken', '--types'); assert "Lamp.cpp:3: error: use of undeclared identifier 'GetActorLocatoin'" in out, out
with tempfile.TemporaryDirectory() as work:
    log = Path(work, 'Build.log'); lines = [f'[2026.01.01-10.00.00:001][{i%999:3d}]LogInit: line {i}' for i in range(5000)]
    lines[1000] = 'C:\\Game\\Lamp.cpp(33): error C2039: "Foo": is not a member of "ALamp"'
    lines[1001:1031] = [f'[2026.01.01-10.00.00:001][  1]LogMaterial: Error: Missing texture {10000+i}' for i in range(30)]
    log.write_text('\n'.join(lines), encoding='utf-16')
    code, out = run('log_summary.py', log)
    assert '31 errors (2 different)' in out and 'error C2039' in out and '(30x)' in out and len(out.splitlines()) < 15, out
print('All tests passed.')
