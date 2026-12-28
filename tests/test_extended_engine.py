from pathlib import Path
import os
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import asset_checks
import engine_tools as eng


class Tools(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()/'My Game'
        self.root.mkdir()
        (self.root/'Test.uproject').write_text('{}')

    def test_assets(self):
        content=self.root/'Content'
        content.mkdir()
        for name in ('Box.uasset','Copy.uasset'):
            (content/name).write_bytes(b'test')
        (content/'Large texture.png').write_bytes(b'\x89PNG\r\n\x1a\n0000IHDR'+struct.pack('>II',8192,256))
        (self.root/'Test.cpp').write_text('TEXT("/Game/Box.Box"); TEXT("/Game/Missing.Missing"); // "/Game/No"')
        result=asset_checks.audit(self.root)
        self.assertEqual(len(result['duplicates']),1)
        self.assertEqual(result['noTextReference'],['/Game/Copy'])
        self.assertEqual(list(result['missingLiteralPaths']),['/Game/Missing'])
        self.assertEqual(result['largeSourceTextures'][0][1],8192)

    @unittest.skipUnless(sys.platform.startswith('linux') or sys.platform=='win32','unsupported platform')
    def test_command(self):
        with self.assertRaises(ValueError):
            eng.command(self.root,self.root)
        script=eng.script(self.root)
        script.parent.mkdir(parents=True)
        script.touch()
        with patch.dict(os.environ,UE_ROOT=str(self.root)):
            self.assertIn(self.root,eng.installations())
        self.assertEqual(eng.command(self.root,self.root)[1],'TestEditor')
        with self.assertRaises(ValueError):
            eng.command(self.root,self.root,'bad target!')
        if sys.platform.startswith('linux'):
            script.write_text('#!/bin/sh\necho "example.cpp: error C1083: missing"\nexit 1\n')
            script.chmod(0o755)
            with patch.object(Path,'home',return_value=self.root.parent):
                result=eng.build(self.root,self.root)
            self.assertEqual(result['exit'],1)
            self.assertIn('include',result['hint'])
