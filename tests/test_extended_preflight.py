import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import development
import unreal_check as uc
import ue_review as review


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.game=self.root/'My Game'
        shutil.copytree(ROOT/'tests/Fine',self.game)
        self.h=self.game/'Source/Fine/Door.h'

    def findings(self):
        return uc.scan(self.game)['findings']

    def test_conflicts_and_metadata(self):
        source=self.h.read_text()
        self.h.write_text(source.replace('Server, Reliable','Server, Client, Reliable, Unreliable')
                          .replace('BlueprintReadOnly','BlueprintReadOnly, BlueprintReadWrite, VisibleAnywhere, EditAnywhere'))
        messages=str(self.findings())
        for part in ('single RPC target','both Reliable','either Blueprint','Edit or Visible'):
            self.assertIn(part,messages)
        self.h.write_text(source.replace('Server, Reliable','Server, meta=(DisplayName="Reliable, Client")'))
        messages=str(self.findings())
        self.assertIn('must be Reliable',messages)
        self.assertNotIn('single RPC target',messages)

    def test_duplicate_round_trip(self):
        gen='#include "Door.generated.h"'
        source=self.h.read_text()
        original=source.replace('#pragma once','#pragma once\n'+gen)
        old=original.replace('\n','\r\n').encode('utf-8-sig')
        self.h.write_bytes(old)
        row,=self.findings()
        self.assertIn('duplicate generated',row['message'])
        plan=review.propose(self.game,row)
        self.assertIn('-'+gen,review.preview([plan]))
        self.assertEqual(self.h.read_bytes(),old)
        with patch.object(Path,'home',return_value=self.root):
            review.apply(self.game,[plan])
            self.assertEqual(self.h.read_bytes(),source.replace('\n','\r\n').encode('utf-8-sig'))
            self.assertFalse(self.findings())
            review.undo(self.game)
            self.assertEqual(self.h.read_bytes(),old)
        for extra in ('#if TEST\n'+gen+'\n#endif',gen+' // reason','#include "Other.generated.h"\n'+gen):
            self.h.write_text(source.replace(gen,extra+'\n'+gen))
            self.assertIsNone(review.propose(self.game,row))

    def test_constant_branch(self):
        graph='''Begin Object Class=/Script/BlueprintGraph.K2Node_IfThenElse Name="Branch"
CustomProperties Pin (PinName="Condition",DefaultValue="false")
End Object'''
        self.assertIn('CONSTANT-BRANCH',str(development.blueprint(graph)))
        self.assertNotIn('CONSTANT-BRANCH',str(development.blueprint(
            graph.replace('DefaultValue', 'LinkedTo=(Other '+32*'A'+',),DefaultValue'))))

    def test_action(self):
        output=self.root/'output'
        summary=self.root/'summary'
        env=dict(os.environ,GITHUB_WORKSPACE=str(self.root),PROJECT_DIR='My Game',STRICT='false',
                 RUNNER_TEMP=str(self.root),GITHUB_OUTPUT=str(output),GITHUB_STEP_SUMMARY=str(summary))
        def run():
            return subprocess.run([sys.executable,'-I',str(ROOT/'integrations/ci_scan.py')],env=env).returncode
        self.assertEqual(run(),0)
        self.h.write_text(self.h.read_text().replace(', Category = "Door"',''))
        self.assertEqual(run(),0)
        env['STRICT']='true'
        self.assertEqual(run(),1)
        self.h.write_text(self.h.read_text().replace('Server, Reliable','Server'))
        env['STRICT']='false'
        self.assertEqual(run(),1)
        path=output.read_text().splitlines()[-1].split('=',1)[1]
        self.assertIn('My%20Game/Source/Fine/Door.h',json.dumps(json.loads(Path(path).read_text())))
        self.assertIn('1 errors',summary.read_text(encoding='utf8'))
