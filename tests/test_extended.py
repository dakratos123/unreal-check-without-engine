import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unreal_check as uc


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.src = self.root/'Source'/'Game'
        self.src.mkdir(parents=True)
        (self.src/'Game.Build.cs').write_text('class Game : ModuleRules {}')
        self.h = self.src/'Pawn.h'
        self.cpp = self.src/'Pawn.cpp'
        self.h.write_text('#pragma once\n#include "Pawn.generated.h"\nUCLASS()\nclass APawnTest : public AActor {\n GENERATED_BODY()\n};\n')

    def test_analysis(self):
        (self.root/'Game.uproject').write_text('{"EngineAssociation":"5.5","Plugins":[{"Name":"Other","Enabled":true}]}')
        (self.src/'Other.h').write_text('#include "Pawn.h"')
        self.h.write_text('''#include "Other.h"
#include "Game/Missing.h"
#include "Blueprint/UserWidget.h"
#include "Pawn.generated.h"
UCLASS()
class APawnTest : public AActor {
 GENERATED_BODY()
 UObject* Unsafe;
 UPROPERTY(Replicated) int32 Count;
 UFUNCTION(Server,Reliable) void ServerGo();
 UFUNCTION(Client,Reliable) void ClientGo();
 void Tick(float dt);
 private: void NeverCalled();
};''')
        self.cpp.write_text('''APawnTest::APawnTest(){ bReplicates = false; }
void APawnTest::Tick(int dt) {
    ServerGo(); Count++; GetAllActorsOfClass(); Cast<X>(); Cast<X>(); Cast<X>();
    auto ptr = new Test(); auto n = nullptr; n->Open(); Items[Items.Num()];
    delete x; x->Open(); while(true){} ANY_PACKAGE; List.SetNum(2,false);
}
void APawnTest::ClientGo_Implementation(){Count = 0; ServerGo_Implementation();}
void APawnTest::One(){ someLongFunctionName(argumentOne); someLongFunctionName(argumentTwo); someLongFunctionName(argumentThree); }
void APawnTest::Two(){ someLongFunctionName(argumentOne); someLongFunctionName(argumentTwo); someLongFunctionName(argumentThree); }
''')
        report = uc.scan(self.root)
        self.assertEqual(report['version'],'5.5')
        result = uc.render(report)
        for code in 'PLUGIN-EXTERNAL INCLUDE DEPENDENCY CYCLE SIGNATURE GC UNUSED NULL INDEX LIFETIME LOOP LEAK SYNC RPC-DIRECT RPC-RATE REPLICATION TICK CAST UE-VERSION DUPLICATE'.split():
            self.assertIn('['+code+']',result)
        self.assertNotIn('[UE-VERSION]',uc.render(uc.scan(self.root,version='5.0')))

    def test_literals(self):
        self.cpp.write_text('const char* s="p=nullptr; p->Go();"; // while(true){}')
        self.assertFalse(uc.scan(self.root)['findings'])

    @unittest.skipUnless(shutil.which('clang++'),'needs Clang')
    def test_real_ast(self):
        self.h.write_text('struct Example { void Tick(float); };')
        self.cpp.write_text('#include "Pawn.h"\nvoid Example::Tick(float) { int *p = new int; delete p; }')
        result=uc.render(uc.scan(self.root,ast=True))
        self.assertIn('Pawn.cpp:2: warning: [AST]',result)


if __name__ == '__main__':
    unittest.main()
