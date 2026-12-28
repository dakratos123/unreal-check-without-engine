import io
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import portable_updates as up


class Update(unittest.TestCase):
    def test_stage(self):
        sha='a'*40
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as archive:
            for name in ('desktop.py','unreal_check.py','Start.cmd'):
                archive.writestr(up.REPO.split('/')[1]+'-'+sha+'/'+name,b'test')
        data.seek(0)
        metadata=json.dumps({'sha':sha}).encode()
        with tempfile.TemporaryDirectory() as tmp, patch.object(up.urllib.request,'urlopen',
            side_effect=[io.BytesIO(metadata),data,io.BytesIO(metadata),io.BytesIO(b'{"sha":"../bad"}')]):
            result=up.stage(tmp)
            self.assertTrue(result.exists())
            self.assertEqual(up.stage(tmp),result)
            with self.assertRaises(ValueError):
                up.stage(tmp)
