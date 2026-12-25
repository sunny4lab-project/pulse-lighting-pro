"""The loopback test ports have one user at a time. A lock file of its own: no port is opened here."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import mock_ports

HERE = os.path.dirname(os.path.abspath(__file__))


class PortTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(mock_ports, "LOCK", os.path.join(tempfile.mkdtemp(prefix="pulse-ports-"), "lock"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self, code):
        return subprocess.Popen([sys.executable, "-c", f"import mock_ports as p, time; p.LOCK = {mock_ports.LOCK!r}; {code}"], cwd=HERE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def ends(self, code):
        process = self.start(code)
        process.communicate(timeout=30)
        return process.returncode

    def test_a_second_program_waits_for_its_turn(self):
        first = self.start("p.acquire('first'); print('in', flush=True); time.sleep(1.0)")
        self.addCleanup(first.communicate)
        self.assertEqual(first.stdout.readline().strip(), "in")
        began = time.monotonic()
        mock_ports.acquire("second", 20)
        self.addCleanup(mock_ports.release)
        self.assertGreater(time.monotonic() - began, .5)

    def test_after_the_wait_it_says_who_has_them(self):
        mock_ports.acquire("the long rehearsal")
        self.addCleanup(mock_ports.release)
        out, error = self.start("p.acquire('late', .3)").communicate(timeout=30)
        self.assertIn("the long rehearsal", error)
        self.assertIn("late was not started", error)

    def test_a_killed_program_leaves_them_free(self):
        first = self.start("p.acquire('first'); print('in', flush=True); time.sleep(60)")
        first.stdout.readline()
        first.kill()
        first.communicate()
        mock_ports.acquire("second", 5)
        mock_ports.release()

    def test_the_same_program_may_take_them_twice(self):
        mock_ports.acquire()
        mock_ports.acquire()
        mock_ports.release()
        self.assertEqual(self.ends("p.acquire('x', .2)"), 1)
        mock_ports.release()
        self.assertEqual(self.ends("p.acquire('x', 5)"), 0)

    def test_every_check_that_listens_there_takes_the_lock(self):
        for name in sorted(os.listdir(HERE)):
            if name.startswith(("test_", "verify_")) and name.endswith(".py"):
                with open(os.path.join(HERE, name), encoding="utf-8") as source:
                    text = source.read()
                if any(f'bind(("127.0.0.1", {port}))' in text or f'bind(("127.0.0.1",{port}))' in text for port in mock_ports.PORTS) \
                        or "(6454, 5568)" in text and "bind(" in text:
                    self.assertIn("mock_ports.", text, name)


if __name__ == "__main__":
    unittest.main()
