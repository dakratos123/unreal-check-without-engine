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

import json
from unittest.mock import patch
sys.path.insert(0, str(root))
import unreal_check as uc

with tempfile.TemporaryDirectory(prefix='Game test ') as folder:
    game = Path(folder)
    desc = game/'Game.uproject'
    desc.write_text('{}')
    a, b = [game/'Source'/n for n in ('Alpha','Beta')]
    for module in (a,b):
        module.mkdir(parents=True)
        (module/(module.name+'.Build.cs')).touch()
    assert run('unreal_check.py',desc)[0] == 2
    assert run('unreal_check.py',game/'Missing.uproject')[0] == 2
    (a/'Shared.cpp').write_text('#include "Same.h"\nint x = First + missing_symbol;\n')
    (b/'Shared.cpp').write_text('#include "Same.h"\nint y = Second;\n')
    (a/'Same.h').write_text('constexpr int First = 1;')
    (b/'Same.h').write_text('constexpr int Second = 2;')
    with patch.object(uc.shutil,'which',return_value=None):
        try:
            uc.scan(desc,True)
        except RuntimeError as err:
            assert 'clang++' in str(err)
        else:
            raise AssertionError('missing clang was ignored')
    with patch.object(uc.shutil,'which',return_value='clang++'), patch.object(
            uc.subprocess,'run',return_value=subprocess.CompletedProcess([],1,stderr='driver failure')):
        try:
            uc.scan(desc,True)
        except RuntimeError as err:
            assert 'driver failure' in str(err)
        else:
            raise AssertionError('compiler failure ignored')
    if shutil.which('clang++'):
        code,out = run('unreal_check.py',desc,'--types')
        assert code==1 and 'Alpha/Shared.cpp:2' in out.replace('\\','/') and 'missing_symbol' in out and '1 errors' in out, out
        (a/'Shared.cpp').write_text('#include "Same.h"\nint x = First;')
        code,out = run('unreal_check.py',desc,'--types')
        assert code == 0,out
    (a/'Actors.h').write_text('''#include "Actors.generated.h"
    UCLASS(
        BlueprintType
    )
    class AFirst : public AActor {
        GENERATED_BODY()
    public:
        UPROPERTY(ReplicatedUsing=OnRep_Value) int32 Value;
        UFUNCTION(Server, Reliable, WithValidation) void ServerAct();
    };
    UCLASS()
    class ASecond : public AActor {
        GENERATED_BODY()
    public:
        UFUNCTION() void OnRep_Value();
    };
    USTRUCT()
    struct FRow { int32 Count; };
''')
    (a/'Actors.cpp').write_text('''void ASecond::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const {
DOREPLIFETIME(ThisClass, Value);
}
void AFirst::ServerAct_Implementation() {}
''')
    code,out = run('unreal_check.py', desc,'--format','json')
    data=json.loads(out)
    assert code == 1 and data['errors']==4 and data['modules']==2,out
    for part in ('OnRep_Value is not','FRow: GENERATED_BODY','ServerAct_Validate has no body','no DOREPLIFETIME'):
        assert part in out, out
    h=a/'Actors.h'
    h.write_text(h.read_text().replace('class AFirst : public AActor','class AFirst : public ABase')
                 .replace('struct FRow {','struct FRow { GENERATED_BODY()')+
                 '\nUCLASS()\nclass ABase : public AActor { GENERATED_BODY() public: UFUNCTION() void OnRep_Value(); };')
    cpp=a/'Actors.cpp'
    cpp.write_text(cpp.read_text().replace('ASecond::','AFirst::')+'\nbool AFirst::ServerAct_Validate(){return true;}')
    code,out=run('unreal_check.py',desc,'--format','html')
    assert code==0 and '0 errors' in out,out
    log=game/'Build.log'
    log.write_text('a.cpp: error C1234: issue\na.cpp: error C2345: issue\na.cpp: error C1234: issue')
    code,out=run('log_summary.py',log)
    assert '3 errors (2 different)' in out and '(2x)' in out,out
    assert run('log_summary.py',log,0)[0]==2
print('All tests passed. Clang checks:', 'enabled' if shutil.which('clang++') else 'skipped')
