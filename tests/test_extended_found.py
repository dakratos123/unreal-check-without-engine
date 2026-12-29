"""Mistakes found by trying the tool on real projects."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import development
import recovery
import ue_review
import unreal_check as uc

HEADER='''#pragma once
#include "CoreMinimal.h"
#include "A.generated.h"
UCLASS()
class AA : public AActor
{
GENERATED_BODY()
public:
%s
};
'''


class Found(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.put('G.uproject','{}')
        self.put('Source/G/G.Build.cs','public class G : ModuleRules {}')

    def put(self,name,data):
        f=self.root/name
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes(data if isinstance(data,bytes) else data.encode())

    def messages(self,header,source):
        self.put('Source/G/A.h',HEADER%header)
        self.put('Source/G/A.cpp','#include "A.h"\n'+source)
        return ' '.join(r['message'] for r in uc.scan(self.root)['findings'])

    def test_same_type_written_differently(self):
        for header,source in [('void F(const m0::P& X); void G();','void AA::F(const P& X) { }\nvoid AA::G() { F(1); }'),
                              ('void F(class UX* M); void G();','void AA::F(UX* M) { }\nvoid AA::G() { F(0); }'),
                              ('void F(int32 X);','void AA::F(const int32 X) { }'),
                              ('void F(UX* X);','void AA::F(UX* const X) { }'),
                              ('void F(int32 X); void F(FTag A, FTags B = FTags(1,2));','void AA::F(FTag A, FTags B) { }')]:
            self.assertEqual('',self.messages(header,source),source)

    def test_real_differences_remain(self):
        for header,source in [('void F(int32 X);','void AA::F(float X) { }'),
                              ('void F(int32 X);','void AA::F(int32 X) const { }'),
                              ('void F(const UX* X);','void AA::F(UX* X) { }'),
                              ('void F(const FString& X);','void AA::F(FString& X) { }')]:
            self.assertIn('SIGNATURE',self.messages(header,source),source)

    def test_second_body_in_another_branch(self):
        two='void AA::F() { int a; }\n%s\nvoid AA::F() { }\n'
        self.assertIn('LINK-DUP',self.messages('void F();',two%''))
        self.assertNotIn('LINK-DUP',self.messages('void F();','#if WITH_EDITOR\n'+two%'#else'+'#endif\n'))

    def test_utf16_header_is_read(self):
        self.put('Source/G/A.h','UCLASS()\nclass AA : public AActor {\n};\n'.encode('utf-16'))
        self.assertEqual(2,uc.scan(self.root)['errors'])

    def test_one_odd_file_does_not_stop_other_fixes(self):
        bad='#include "%s.generated.h"\n#include "Z.h"\nUCLASS()\nclass A%s : public AActor {\nGENERATED_BODY()\n};\n'
        self.put('Source/G/B.h',('// \xe9\n'+bad%('B','B')).encode('latin-1'))
        self.put('Source/G/C.h',bad%('C','C'))
        plans=[p for r in uc.scan(self.root)['findings'] if (p:=ue_review.propose(self.root,r))]
        self.assertEqual(['Source/G/C.h'],[p[0] for p in plans])

    def test_quarantine_on_another_drive(self):
        self.put('Saved/Logs/a.log','x')
        with tempfile.TemporaryDirectory() as home, mock.patch('pathlib.Path.home',return_value=Path(home)), \
                mock.patch('os.rename',side_effect=OSError(18,'cross-device')):
            folder=recovery.quarantine(self.root,['Saved/Logs'])
            self.assertEqual('x',(folder/'Saved/Logs/a.log').read_text())
        self.assertFalse((self.root/'Saved/Logs').exists())

    def test_unreal_csv_footer_is_not_a_frame(self):
        self.put('p.csv','EVENTS,FrameTime,GPUTime\n,16.6,12\n,17.0,12\nEVENTS,FrameTime,GPUTime\n[Frames],5000,[X],5000\n')
        result=development.profile(self.root/'p.csv')
        self.assertEqual((2,17.0),(result['frames'],result['frameMs']['peak']))


if __name__=='__main__':
    unittest.main()
