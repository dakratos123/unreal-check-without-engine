from pathlib import Path
import tempfile
import unittest
import sys
import json
import shutil
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import development as dev


class Games(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.game=self.root/'Game'
        shutil.copytree(ROOT/'tests/Fine',self.game)

    def test_graph(self):
        def node(name,target):
            return f'''Begin Object Class=/Script/BlueprintGraph.K2Node_Event Name="{name}"
EventReference=(MemberName="ReceiveTick")
CustomProperties Pin (Direction="EGPD_Output",PinType.PinCategory="exec",LinkedTo=({target} {'A'*32},))
End Object
'''
        result=dev.blueprint(node('A','B')+node('B','A'))
        self.assertEqual(result['executionEdges'],2)
        self.assertIn('EXEC-CYCLE',str(result))
        self.assertIn('TICK',str(result))
        self.assertEqual(dev.blueprint(node('A','Missing'))['outsideSelection'],['Missing'])
        with self.assertRaises(ValueError):
            dev.blueprint('not a graph')

    def test_perf(self):
        before=self.root/'before.csv'
        after=self.root/'after.csv'
        before.write_text('FrameTime,GameThread,GPU\n10,4,8\n10,5,8\n')
        after.write_text('FrameMs,CPUms,GPUms,Fn:Tick,VRAM_MB\n10,3,7,2,200\n70,3,65,6,320\nNaN,3,4,5,0\n')
        result=dev.profile(after,before)
        self.assertEqual(result['hitchesOver50ms'],1)
        self.assertEqual(result['averageFPS'],25)
        self.assertEqual(result['changeVsBaseline']['averageFPS'],-75)
        self.assertEqual(result['metrics']['vram']['peak'],320)
        self.assertEqual(result['slowFunctionsMs'][0][1],4)
        self.assertEqual(result['fpsTimeline'][0],100)

    def test_guardian(self):
        folder=self.game/'Source/Fine'
        h=folder/'Door.h'
        h.write_text(h.read_text().replace('void ServerOpen(bool bWide);','void NewOpen();'))
        (folder/'Fine.Build.cs').write_text('PublicDependencyModuleNames.Add("UMG");')
        report=dev.guardian(self.game,ROOT/'tests/Fine')
        self.assertIn('ServerOpen',str(report['removedOrChangedAPI']))
        self.assertIn('UMG',str(report['newDependencies']))
        self.assertTrue(report['newFindings'])

    def test_packaging(self):
        (self.game/'Config').mkdir()
        (self.game/'Config/DefaultEngine.ini').write_text('GameDefaultMap=/Game/Level.Level\nGlobalDefaultGameMode=/Script/Game.Mode')
        stage=self.root/'stage'
        stage.mkdir()
        (stage/'Game.pdb').touch()
        (stage/'Game.target').write_text('{"RuntimeDependencies":[{"Path":"$(EngineDir)/Example.dll"}]}')
        result=dev.packaging(self.game,stage)
        self.assertIn('Missing map',str(result))
        self.assertIn('Example.dll',str(result))
        self.assertEqual(result['developerFiles'],['Game.pdb'])

    def test_assets(self):
        p=self.root/'assets.json'
        p.write_text(json.dumps([dict(path='Tree',type='StaticMesh',triangles=150000,collision=False,lods=1),
                                 dict(path='Image',width=8192,height=1024,referencers=0)]))
        result=dev.assets(p)
        self.assertEqual(result['rgba8BaseLevelBytes'],8192*1024*4)
        self.assertEqual(len(result['review']),4)
