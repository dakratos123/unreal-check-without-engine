"""Cases found by running the checker on public Unreal projects of other people."""
import contextlib, io, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import unreal_check as uc

HEAD = '#pragma once\n#include "CoreMinimal.h"\n#include "A.generated.h"\n'


class Projects(unittest.TestCase):
    def run_on(self, header, source='#include "A.h"\n', level='error', name='A'):
        with tempfile.TemporaryDirectory() as folder:
            module = Path(folder)/'Source'/'M'; module.mkdir(parents=True)
            (module/'M.Build.cs').write_text('class M : ModuleRules {}')
            (module/f'{name}.h').write_text(header, encoding='utf-8'); (module/f'{name}.cpp').write_text(source, encoding='utf-8')
            return [r['message'] for r in uc.scan(folder, cache=False)['findings'] if r['level'] == level]

    def cls(self, body, parent='AActor', macro='GENERATED_BODY()', name='ATest'):
        return HEAD+f'UCLASS()\nclass M_API {name} : public {parent}\n{{\n\t{macro}\n{body}\n}};\n'

    def test_enum_alone_needs_no_generated_header(self):
        self.assertEqual([], self.run_on('#pragma once\nUENUM(BlueprintType)\nenum class EKind : uint8 { A, B };\n'))
        self.assertTrue(self.run_on('#pragma once\nUSTRUCT()\nstruct FKind { GENERATED_BODY() };\n'))

    def test_old_body_macro_is_public(self):
        prop = '\tUPROPERTY(BlueprintReadWrite, Category="X") int32 Value;'
        self.assertEqual([], self.run_on(self.cls(prop, macro='GENERATED_UCLASS_BODY()')))
        self.assertTrue(any('cannot be private' in m for m in self.run_on(self.cls(prop))))

    def test_bit_field(self):
        text = 'public:\n\tUPROPERTY(BlueprintReadWrite, Category="X") uint32 bFlag%s;'
        self.assertEqual([], self.run_on(self.cls(text % ' : 1')))
        self.assertTrue(any('no uint32' in m for m in self.run_on(self.cls(text % ''))))

    def test_engine_callback_override(self):
        src = '#include "A.h"\nvoid ATest::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& O) const { DOREPLIFETIME(ATest, Move); }\n'
        text = 'public:\n\tUPROPERTY(ReplicatedUsing=%s) FMove Move;\n\tvirtual void %s()%s;'
        self.assertEqual([], self.run_on(self.cls(text % (('OnRep_ReplicatedMovement',)*2+(' override',))), src))
        self.assertTrue(any('is not a UFUNCTION' in m for m in self.run_on(self.cls(text % ('OnRep_Move', 'OnRep_Move', '')), src)))

    def test_parameter_and_property_order(self):
        prop, fn = '\tUPROPERTY() int32 Speed;\n', '\tUFUNCTION() void SetSpeed(int32 Speed);\n'
        self.assertEqual([], self.run_on(self.cls('public:\n'+fn+prop)))
        self.assertTrue(any('repeats a property' in m for m in self.run_on(self.cls('public:\n'+prop+fn))))

    def test_include_in_condition_after_generated(self):
        tail = 'UCLASS()\nclass ATest : public AActor { GENERATED_BODY() };\n'
        self.assertEqual([], self.run_on(HEAD+'#if NEW_ENGINE\n\t#include "Other.h"\n#endif\n'+tail))
        self.assertIn('the generated include must be the last one', self.run_on(HEAD+'#include "Other.h"\n'+tail))
        self.assertIn('duplicate generated include', self.run_on(HEAD+'#include "A.generated.h"\n#if X\n#endif\n'+tail))

    def test_functions_with_brackets_in_parameters(self):
        for given in ('UPARAM(ref) TArray<int32>& Rows, std::string Bad', 'std::string Bad, FString Name = TEXT("a (b")',
                      'FVector V = FVector(1, 2, 3), std::string Bad', 'UPARAM(DisplayName="A, (b)") int32 V, std::string Bad'):
            self.assertTrue(any('UHT does not know' in m for m in self.run_on(self.cls(f'public:\n\tUFUNCTION() void Go({given});'))), given)
        text = 'public:\n\tUPROPERTY() int32 Label;\n\tUFUNCTION() void Go(UPARAM(DisplayName="Label") int32 V);'
        self.assertEqual([], self.run_on(self.cls(text)))

    def test_punctuation_in_strings(self):
        text = 'public:\n\tUPROPERTY(EditAnywhere, meta=(ToolTip="Up to 10 (or more; see {docs}")) size_t Bad;'
        self.assertTrue(any('sized type' in m for m in self.run_on(self.cls(text))))

    def test_registration(self):
        src = '#include "A.h"\nvoid %s::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& O) const { %s }\n'
        text = 'public:\n\tUPROPERTY(replicated) int32 Value;\n\tUPROPERTY(Replicated) int32 Other;'
        found = self.run_on(self.cls(text), src % ('ATest', 'DOREPLIFETIME(ATest, Other); DOREPLIFETIME_ACTIVE_OVERRIDE(ATest, Value, true);'))
        self.assertEqual(['ATest::Value: replicated, but there is no DOREPLIFETIME for it'], found)
        # A plain object may be sent by its owner. That is advice, not an error.
        owned = self.cls(text, 'UObject', name='UTest')
        self.assertEqual([], self.run_on(owned, src % ('UTest', '')))
        self.assertEqual(2, sum('DOREPLIFETIME' in m for m in self.run_on(owned, src % ('UTest', ''), 'warning')))

    def test_pure_virtual_implementation(self):
        text = 'public:\n\tUFUNCTION(BlueprintNativeEvent) void Go(int32 V);\n\tvirtual void Go_Implementation(int32 V)PURE_VIRTUAL(,);'
        self.assertEqual([], self.run_on(self.cls(text)))

    def test_interface(self):
        text = (HEAD+'UINTERFACE()\nclass UUse : public UInterface { GENERATED_BODY() };\n\nclass M_API IUse\n{\n\tGENERATED_BODY()\npublic:\n'
                '\tUFUNCTION(BlueprintNativeEvent) bool Use(AActor* Who);\n%s};\n')
        declared = '\tvirtual bool Use_Implementation(AActor* Who)%s\n'
        for middle, source in (('', ''), (declared % ' { return true; }', ''), (declared % ' = 0;', ''),
                               (declared % ';', 'bool IUse::Use_Implementation(AActor* Who) { return true; }')):
            self.assertEqual([], self.run_on(text % middle, '#include "A.h"\n'+source), middle)
        self.assertEqual(['IUse::Use_Implementation has no body'], self.run_on(text % (declared % ';')))

    def test_same_signature_written_differently(self):
        text = 'public:\n\tATest(int32 V);\n\tint32 Get(const FVector& P, ::FThing* T) const;\n\tvoid Use();'
        src = '#include "A.h"\nATest::ATest(int32 V) : Super(V) {}\nint ATest::Get(FVector const& P, FThing* T) const { return 1; }\nvoid ATest::Use() { Get(X, Y); ATest(1); }\n'
        self.assertFalse([m for m in self.run_on(self.cls(text), src, 'warning') if 'SIGNATURE' in m or 'LINK' in m])

    def test_damaged_file_is_quick(self):
        start = time.monotonic()
        for junk in (' '*20000, 'UPROPERTY('+'a('*300, 'UFUNCTION(Server) void '+'a, '*3000, 'UPROPERTY() int32 X'+' '*20000+'!', '"'*501):
            self.run_on(self.cls('public:\n\tvoid Go()'+junk), 'void ATest::Go()'+junk)
        self.assertLess(time.monotonic()-start, 20)

    def test_fix_works_with_block_comments(self):
        text = ('/* License\n * #include "No.h"\n */\n#pragma once\n\n#include "CoreMinimal.h"\n#include "A.generated.h"\n#include "Other.h" // why\n\n'
                '/** Doc */\nUCLASS()\nclass ATest : public AActor\n{\n\tGENERATED_BODY()\n#if WITH_EDITOR\n#endif\n};\n')
        with tempfile.TemporaryDirectory() as folder:
            module = Path(folder)/'Source'/'M'; module.mkdir(parents=True)
            (module/'M.Build.cs').write_text('class M : ModuleRules {}'); header = module/'A.h'; header.write_bytes(text.encode())
            row = next(r for r in uc.scan(folder, cache=False)['findings'] if r['level'] == 'error')
            _, before, after = uc.workflow.propose(Path(folder).resolve(), row)
            self.assertEqual(before, text.encode())
            self.assertEqual(after.decode(), text.replace('#include "A.generated.h"\n', '').replace('// why\n', '// why\n#include "A.generated.h"\n'))
            header.write_text(text.replace('#include "Other.h"', '#if X\n#endif\n#include "Other.h"'))
            self.assertIsNone(uc.workflow.propose(Path(folder).resolve(), row))

    def test_console_without_the_letter(self):
        with tempfile.TemporaryDirectory() as folder:
            module = Path(folder)/'Žába'/'M'; module.mkdir(parents=True)
            (module/'M.Build.cs').write_text('class M : ModuleRules {}'); (module/'A.h').write_text('UCLASS()\nclass ATest : public AActor { };\n')
            env = dict(os.environ, PYTHONIOENCODING='ascii')
            done = subprocess.run([sys.executable, str(ROOT/'unreal_check.py'), folder, '--no-cache'], capture_output=True, env=env)
            self.assertEqual(1, done.returncode, done.stderr)


if __name__ == '__main__':
    unittest.main()
