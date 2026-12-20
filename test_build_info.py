import json
import sys
import tempfile
import unittest
from unittest import mock

import build_info


class BuildInfoTests(unittest.TestCase):
    def test_packaged_revision_is_read_from_the_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            written = build_info.write_build_info(folder, "abc123", "ui/workstation-redesign", "test")
            with mock.patch.object(sys, "_MEIPASS", folder, create=True):
                info = build_info.build_info()
        self.assertEqual((info["revision"], info["source"], info["branch"]), ("abc123", "packaged", "ui/workstation-redesign"))
        self.assertEqual(info["built"], written["built"])

    def test_a_checkout_reports_its_git_revision(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(sys, "_MEIPASS", folder, create=True):
            info = build_info.build_info()
        self.assertEqual(info["source"], "checkout")
        self.assertTrue(info["revision"])

    def test_a_damaged_file_is_not_trusted(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(f"{folder}/build_info.json", "w") as handle:
                handle.write("{not json")
            with mock.patch.object(sys, "_MEIPASS", folder, create=True):
                self.assertEqual(build_info.build_info()["source"], "checkout")


if __name__ == "__main__":
    unittest.main()
