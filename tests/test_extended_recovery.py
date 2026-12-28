from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import recovery as r


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=patch.object(Path,'home',return_value=Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)
        self.root=Path(tmp.name).resolve()/'Game'
        self.root.mkdir()
        self.src=self.root/'Item.cpp'
        self.src.write_text('v1')

    def test_restore(self):
        first=r.snapshot(self.root)
        self.assertTrue(r.mark_success(self.root,first))
        self.src.write_text('v2')
        self.assertFalse(r.mark_success(self.root,first))
        second=r.snapshot(self.root)
        self.assertEqual(r.compare(self.root,first,second),{'Item.cpp':'modified'})
        plan=r.plan(self.root,'green','Item.cpp')
        self.src.write_text('changed')
        with self.assertRaises(ValueError):
            r.restore(self.root,plan)
        r.restore(self.root,r.plan(self.root,first))
        self.assertEqual(self.src.read_text(),'v1')
        self.src.unlink()
        r.restore(self.root,r.plan(self.root,second))
        self.assertEqual(self.src.read_text(),'v2')
        self.assertTrue(r.timeline(self.root))

    def test_git(self):
        def git(*args):
            return subprocess.check_output(['git',*args],cwd=self.root,text=True).strip()
        git('init','-q')
        git('config','user.name','Test')
        git('config','user.email','test@example.org')
        git('add','.')
        git('commit','-qm','base')
        self.src.write_text('stage')
        git('add','.')
        self.src.write_text('work')
        ref=r.git_checkpoint(self.root)
        self.assertEqual(git('show',ref+':Item.cpp'),'work')
        self.assertEqual(git('show','HEAD:Item.cpp'),'v1')
        self.assertEqual(git('show',':Item.cpp'),'stage')

    def test_quarantine(self):
        (self.root/'Test.uproject').write_text('{}')
        folder=self.root/'Saved/Logs'
        folder.mkdir(parents=True)
        (folder/'out.log').write_text('test')
        with self.assertRaises(ValueError):
            r.quarantine(self.root,['Source'])
        backup=r.quarantine(self.root,['Saved/Logs'])
        self.assertEqual((backup/'Saved/Logs/out.log').read_text(),'test')
