import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import unreal_check as uc


class Options(unittest.TestCase):
    def test_packs_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'A.Build.cs').touch()
            for i in range(10):
                (root/f'{i}.cpp').write_text(f'int i{i};')
            target=root/'test.cpp'
            target.write_text('FPlatformProcess::Sleep(2);')
            packs=[ROOT/'integrations/example-rules.json']
            result=uc.scan(root,workers=1,packs=packs)
            self.assertEqual(result['warnings'],1)
            self.assertEqual(result,uc.scan(root,workers=2,packs=packs,cache=False))
            self.assertGreater(uc.scan_options.cached.cache_info().currsize,0)
            self.assertEqual(uc.scan(root,packs=packs,ignore=['EXT-DEBUG-PAUSE'])['warnings'],0)
            target.write_bytes(b' '*(1024**2+1))
            with self.assertRaises(ValueError):
                uc.scan(root,max_mb=1)
