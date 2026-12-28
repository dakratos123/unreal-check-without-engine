from pathlib import Path
import tempfile
import shutil
import unittest
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import ue_api
import check_suite as suite
import assistant_tools
from unittest.mock import patch


class Suite(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.game=self.root/'Game'
        shutil.copytree(ROOT/'tests/Fine',self.game)
        self.file=self.game/'Source/Fine/Test.cpp'

    def test_api(self):
        src=self.root/'Engine/Source/Runtime/Engine/Public/Game'
        src.mkdir(parents=True)
        (self.root/'Engine/Build').mkdir()
        (self.root/'Engine/Build/Build.version').write_text('{"MajorVersion":5,"MinorVersion":6}')
        (src/'Item.h').write_text('''class ENGINE_API UBase {
public:
 static void Set(int n, bool b = true);
 UE_DEPRECATED(5.5, "Use Set")
 static void Old();
};
class UItem : public UBase {};
''')
        db=self.root/'ue.db'
        self.assertEqual(ue_api.create(self.root,db)['rows'],4)
        self.assertEqual(ue_api.lookup(db,'UItem::Set')['matches'][0]['header'],'Game/Item.h')
        self.file.write_text('void Test(){ UItem::Set(2); UItem::Old(); UItem::Fake(); UItem::Set(); }')
        result=suite.full(self.game,version='5.6',api_db=db)
        self.assertEqual(result['warnings'],3,result)
        with self.assertRaises(ValueError):
            ue_api.check(self.game,db,'5.5')

    def test_handoff(self):
        report=suite.full(self.game)
        self.assertEqual(report['suite']['codeScore'],100)
        self.assertIn('100/100',suite.summary(report,True))
        self.file.write_text('void Bad(){ int *p = nullptr; p->Read(); }')
        folder=self.root/'handoff'
        data=suite.export_ai(self.game,folder,suite.full(self.game),report)
        self.assertTrue(data['new'])
        self.assertTrue((folder/'CLAUDE.md').exists())
        self.assertTrue((folder/'AGENTS.md').exists())
        with self.assertRaises(FileExistsError):
            suite.export_ai(self.game,folder,report)

    def test_resolve(self):
        groups=suite.resolve(['x: error MSB3073: build failed','x.cpp(1): fatal error C1083: foo.h',
                              'y.cpp(2): fatal error C1083: foo.h'])
        self.assertEqual(groups[0]['code'],'C1083')
        self.assertEqual(groups[0]['count'],2)

    def test_watch_deltas(self):
        with patch.object(Path,'home',return_value=self.root):
            before,status=assistant_tools.cycle(self.game)
            self.assertEqual(status['errors'],0)
            self.file.write_text('void Bad(){ int *p = nullptr; p->Read(); }')
            during,status=assistant_tools.cycle(self.game,before)
            self.assertTrue(status['new'])
            self.assertTrue((Path(status['handoff'])/'HANDOFF.md').is_file())
            self.file.unlink()
            _,status=assistant_tools.cycle(self.game,during)
            self.assertGreater(status['resolved'],0)
