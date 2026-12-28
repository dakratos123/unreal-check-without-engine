import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import unreal_check as uc
import ue_review as w


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()/'game'
        shutil.copytree(ROOT/'tests/Broken',self.root)
        home=patch.object(Path,'home',return_value=self.root.parent)
        home.start()
        self.addCleanup(home.stop)
        self.h=self.root/'Source/Broken/Lamp.h'
        self.report=uc.scan(self.root)

    def plan(self):
        return w.propose(self.root,uc.scan(self.root)['findings'][0])

    def test_backup(self):
        old=b'\xef\xbb\xbf'+self.h.read_text().replace('\n','\r\n').encode()
        self.h.write_bytes(old)
        plan=self.plan()
        self.assertIn('generated.h',w.preview([plan]))
        w.apply(self.root,[plan])
        self.assertEqual(self.h.read_bytes().count(b'\r\n'),old.count(b'\r\n'))
        self.assertEqual(w.compare(uc.scan(self.root),self.report),([],1))
        w.undo(self.root)
        self.assertEqual(self.h.read_bytes(),old)
        self.h.write_bytes(old.replace(b'#include "Lamp.generated.h"\r\n',b''))
        w.apply(self.root,[self.plan()])
        self.assertEqual(self.h.read_bytes(),plan[2])
        self.h.write_text('edited')
        with self.assertRaises(ValueError):
            w.undo(self.root)
        self.assertEqual(self.h.read_text(),'edited')

    def test_protection(self):
        plan=self.plan()
        self.h.write_text('#if TEST\n'+self.h.read_text()+'\n#endif')
        self.assertIsNone(self.plan())
        with self.assertRaises(ValueError):
            w.apply(self.root,[plan])
        with self.assertRaises(ValueError):
            w.source(self.root,'../Game.h')

    def test_formats(self):
        results=json.loads(uc.render(self.report,'sarif'))['runs'][0]['results']
        self.assertEqual(len(results),len(self.report['findings']))
        self.assertIn('Lamp.h',w.prompt(self.root,self.report,self.report['findings']))
        self.assertEqual(w.compare(self.report,self.report),([],0))

    def test_git(self):
        def git(*args):
            subprocess.run(['git',*args],cwd=self.root,check=True,capture_output=True)
        git('init')
        git('add','.')
        git('-c','user.name=Test','-c','user.email=test@example.com','commit','-m','base')
        self.h.write_text('changed')
        (self.root/'New.h').touch()
        self.assertEqual(w.changed(self.root,'HEAD'),{'Source/Broken/Lamp.h','New.h'})
        subprocess.run([sys.executable,str(ROOT/'integrations/install_hooks.py'),str(self.root)],check=True)
        if sys.platform!='win32':
            with self.assertRaises(subprocess.CalledProcessError):
                git('-c','user.name=Test','-c','user.email=test@example.com','commit','--allow-empty','-m','broken')
