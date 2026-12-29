import os
import tempfile
import time
import unittest

import leftovers
from patch_engine import Fixture
from enterprise_pool import EnterprisePatch
from show_project import load_show, save_show
from show_recovery import recovery_directory, save_snapshot


class LeftoverTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def make(self, name, age=3600, folder=None):
        path = os.path.join(folder or self.folder, name)
        with open(path, "w") as out:
            out.write("x")
        os.utime(path, (time.time() - age,) * 2)
        return path

    def test_only_this_programs_old_unfinished_files_go(self):
        ours = [".pulse-ab12_xyz.tmp", ".pulse-backup-ab12cd34", ".pulse-settings-ab12cd34", ".profile-ab12cd34.tmp",
                ".effect-presets-ab12cd34"]
        kept = ["Sunday.json", "Sunday.json.bak", ".pulse-notes.tmp", ".pulse-ab12cd34.tmp.json", ".profile-mine", "a.tmp"]
        for name in ours + kept:
            self.make(name)
        self.make(".pulse-fresh123.tmp", age=30)                     # another copy may be writing it now
        self.assertEqual(sorted(leftovers.clean(self.folder)), sorted(ours))
        self.assertEqual(sorted(os.listdir(self.folder)), sorted([*kept, ".pulse-fresh123.tmp"]))
        self.assertEqual(leftovers.clean(os.path.join(self.folder, "missing")), [])

    def test_an_old_link_with_such_a_name_stays(self):
        show, link = self.make("Sunday.json"), os.path.join(self.folder, ".pulse-linklink.tmp")
        try:
            os.symlink(show, link)
        except OSError as error:
            if getattr(error, "winerror", None) != 1314:             # Windows lets only some accounts make links
                raise
            self.skipTest("this Windows account may not make links")
        self.assertEqual(leftovers.clean(self.folder, now=time.time() + 3600), [])       # old enough: it stays for being a link
        self.assertEqual(sorted(os.listdir(self.folder)), [".pulse-linklink.tmp", "Sunday.json"])

    def test_a_snapshot_folder_goes_only_when_nothing_else_is_in_it(self):
        for name, extra in ((".write-ab12cd34", None), (".write-zz12cd34", "mine.txt")):
            folder = os.path.join(self.folder, name)
            os.mkdir(folder)
            for item in filter(None, ("snapshot.json", ".pulse-ab12cd34.tmp", extra)):
                self.make(item, folder=folder)
            os.utime(folder, (time.time() - 3600,) * 2)
        self.assertEqual(leftovers.clean(self.folder), [".write-ab12cd34"])
        self.assertEqual(len(os.listdir(os.path.join(self.folder, ".write-zz12cd34"))), 3)

    def test_saving_a_show_and_a_snapshot_tidies_up(self):
        patch = EnterprisePatch()
        patch.add(Fixture("Par", 1, 1, 1, {"Dimmer": 1}))
        show = os.path.join(self.folder, "Show.json")
        stale = self.make(".pulse-ab12cd34.tmp")
        save_show(show, patch, {}, backup=True)
        self.assertFalse(os.path.exists(stale))
        recovery = recovery_directory(show)
        recovery.mkdir()
        stale = self.make(".pulse-ab12cd34.tmp", folder=str(recovery))
        save_snapshot(show, lambda path: save_show(path, patch, {}), 3)
        self.assertFalse(os.path.exists(stale))
        self.assertEqual(len(load_show(show)[0].fixtures), 1)


if __name__ == "__main__":
    unittest.main()
