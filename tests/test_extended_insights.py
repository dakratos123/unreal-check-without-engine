import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import project_insights as pi


class Insights(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'Game'
        self.root.mkdir()
        (self.root/'Game.Build.cs').touch()
        (self.root/'Game.h').write_text('struct A { void Run(); void Stop(); };')
        (self.root/'Game.cpp').write_text('#include "Game.h"\nvoid A::Run(){ if(active){ Stop(); } }\nvoid A::Stop(){Run();}\n'+'//text\n'*500)
        (self.root/'Secret.h').write_text('int secret;')
        self.info=pi.index(self.root)

    def test_map(self):
        self.assertEqual(pi.reach(self.info['graphs']['Methods'],'A::Stop'),['A::Run'])
        self.assertEqual(self.info['methods']['A::Run']['complexity'],2)
        self.assertIn('Game.cpp',pi.graph(self.info))
        self.assertIn('A::Run',pi.markdown(self.info,pi.uc.scan(self.root)))

    def test_packs(self):
        packs=list(pi.packs(self.root,self.info,'A::Run',256))
        self.assertGreater(len(packs),2)
        self.assertTrue(all(len(x)<=768 for x in packs))
        self.assertIn('Game.h',''.join(packs))
        self.assertNotIn('secret',''.join(packs))

    def test_proposal(self):
        new=self.root.parent/'proposal.h'
        new.write_text('UCLASS()\nclass ABroken {};')
        plan,added=pi.candidate(self.root,'Game.h',new)
        self.assertTrue(any(x['level']=='error' for x in added))
        self.assertEqual((self.root/'Game.h').read_bytes(),plan[0][1])
        with self.assertRaises(ValueError):
            pi.candidate(self.root,'../proposal.h',new)
