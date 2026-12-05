import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from show_project import load_show, save_show
from show_recovery import recovery_directory, save_snapshot, snapshots


class RecoveryTests(unittest.TestCase):
    def test_retention_deduplication_and_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp)/"Sunday.json"
            patch=EnterprisePatch()
            patch.add(Fixture("Dimmer",1,37,1,{"Dimmer":1}))
            patch.blackout=False
            cues={(2,3):{"Dimmer":{"Dimmer":104}}}
            def write(path):
                save_show(path,patch,cues,cue_names={(2,3):"Worship"},timeline=[(2,3,0)])
            write(project)
            original=project.read_bytes()
            self.assertEqual(save_snapshot(project,write,2),1)
            self.assertEqual(save_snapshot(project,write,2),1)
            for level in (42,75):
                patch.set_level(["Dimmer"],"Dimmer",level)
                save_snapshot(project,write,2)
            directory=recovery_directory(project)
            before=snapshots(directory)
            self.assertEqual(len(before),2)
            result=subprocess.run([sys.executable,"-c",
                "import os,sys; from show_recovery import save_snapshot;"
                "exec('def crash(p):\\n p.write_text(\"partial\")\\n os._exit(19)');"
                "save_snapshot(sys.argv[1],crash,2)",str(project)],capture_output=True)
            self.assertEqual(result.returncode,19,result.stderr)
            self.assertEqual(snapshots(directory),before)
            self.assertEqual(project.read_bytes(),original)
            data=load_show(before[0],include_programming=True,include_cue_names=True)
            self.assertTrue(data[0].blackout)
            self.assertEqual(data[0].levels["Dimmer"]["Dimmer"],75)
            self.assertEqual(data[-2],[(2,3,0)])
            self.assertEqual(data[-1][(2,3)],"Worship")
