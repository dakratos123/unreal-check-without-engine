from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unreal_check as uc


class Symbols(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        (self.root/'Game.Build.cs').touch()
        self.header=self.root/'Item.h'
        self.cpp=self.root/'Item.cpp'
        self.header.write_text('struct Item {\n Object* Ptr;\n void Missing(int n);\n void Drop();\n void Use();\n};')

    def test_bad(self):
        self.cpp.write_text("""Item::Item() {}
void Item::Drop(){delete Ptr;}
void Item::Use(){
 Missing(3); Drop(); Ptr->Read();
 Title.AddDynamic(this,&Item::Use);
 World.SetTimer(Handle,this,&Item::Use,2,true);
 AsyncTask(ENamedThreads::AnyBackgroundThreadNormalTask, [this](){ SetActorLocation(V); });
 auto W=CreateWidget<Panel>(this); W->AddToViewport();
 uint8 X=256; auto Owner=GetOwner(); Owner->Move();
}""")
        (self.root/'Other.cpp').write_text('void Item::Use(){}')
        out=uc.render(uc.scan(self.root))
        for tag in 'LINK-DUP LINK-MISSING INIT LIFETIME-CALL DELEGATE TIMER THREAD WIDGET NARROW OWNER'.split():
            self.assertIn('['+tag+']',out)

    def test_good(self):
        self.cpp.write_text("""Item::Item(){ Ptr=nullptr; }
void Item::Missing(int value){}
void Item::Drop(){delete Ptr; Ptr=nullptr;}
void Item::Use(){ Missing(1); Drop(); if (Ptr) Ptr->Read(); }""")
        self.assertEqual(uc.scan(self.root)['findings'],[])

    def test_rpc(self):
        self.header.write_text('''#include "Item.generated.h"
UCLASS()
class AItem : public AActor {
GENERATED_BODY()
UPROPERTY(Replicated) TArray<int32> Scores;
UFUNCTION(Client,Reliable) void ClientShow();
UFUNCTION(NetMulticast,Reliable) void Broadcast();
};''')
        self.cpp.write_text('void AItem::ClientShow_Implementation(){ Broadcast(); }\nvoid AItem::Broadcast_Implementation(){ Visible=true; }')
        out=uc.render(uc.scan(self.root))
        for tag in ('LATE-JOIN','RPC-OWNER','NET-SIZE'):
            self.assertIn('['+tag+']',out)
