"""The verdict of a qualification run: every single miss has to turn it, and a busy computer never counts."""
import copy
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import qualification as q

GOOD = {
    "minutes": 180, "elapsed_minutes": 180.03, "frames": 269571, "frames_due": 270000, "dmx_late": 0, "dmx_dropped": 0, "write_errors": 22,
    "output_faults": [], "output_running_at_end": True, "faults_requested": 11, "blackout_checks": 359, "blackout_failures": 0, "error_count": 0,
    "injected_faults": [{"ok": True, "write_errors_in_window": 2} for _ in range(11)], "loopback_sequence_errors": 0, "tk_longest_stall_ms": 312.0,
    "samples": [{"minute": m, "memory_mb": 250.0 + m % 3, "others_percent": 4.0} for m in range(181)],
    "source": {"revision": "a" * 40, "clean": True}, "source_at_end": {"revision": "a" * 40, "clean": True}}


def judge(record):
    return q.verdict(q.rehearsal_limits(record), q.host_limits(record))


class VerdictTests(unittest.TestCase):
    def changed(self, **values):
        record = copy.deepcopy(GOOD)
        record.update(values)
        return judge(record)

    def test_a_clean_run_passes(self):
        self.assertEqual(judge(GOOD), q.PASSED)

    def test_every_single_miss_fails(self):
        eleven = GOOD["injected_faults"]
        for values in ({"dmx_late": 1}, {"dmx_dropped": 1}, {"write_errors": 23}, {"output_faults": [{"at_s": 5}]}, {"output_running_at_end": False},
                       {"elapsed_minutes": 179.9}, {"frames": 260000}, {"frames": 0, "frames_due": 0}, {"blackout_checks": 0}, {"blackout_failures": 1},
                       {"error_count": 1}, {"injected_faults": eleven[:10]}, {"injected_faults": [*eleven[:10], {"ok": False, "write_errors_in_window": 2}]},
                       {"injected_faults": [*eleven[:10], {"ok": True, "write_errors_in_window": 0}]}, {"loopback_sequence_errors": 1},
                       {"tk_longest_stall_ms": 501}):
            with self.subTest(values=str(values)[:60]):
                self.assertEqual(self.changed(**values), q.FAILED)

    def test_growing_or_unmeasured_memory_fails(self):
        growing = [{"minute": m, "memory_mb": 250 + m * .3, "others_percent": 4.0} for m in range(181)]
        self.assertEqual(self.changed(samples=growing), q.FAILED)
        self.assertEqual(self.changed(samples=growing[:20]), q.FAILED)

    def test_a_busy_computer_or_an_unknown_source_does_not_qualify(self):
        busy = copy.deepcopy(GOOD["samples"])
        busy[90]["others_percent"] = 31.0
        unknown = copy.deepcopy(GOOD["samples"])
        unknown[90]["others_percent"] = None
        for values in ({"samples": busy}, {"samples": unknown}, {"samples": [dict(s, others_percent=16.0) for s in GOOD["samples"]]},
                       {"source": {"revision": "a" * 40, "clean": False}}, {"source_at_end": {"revision": "b" * 40, "clean": True}},
                       {"source": {"revision": None, "clean": False}}):
            self.assertEqual(self.changed(**values), q.NOT_QUALIFYING)

    def test_a_failure_is_never_excused_by_a_busy_computer(self):
        self.assertEqual(self.changed(dmx_late=3, samples=[dict(s, others_percent=90.0) for s in GOOD["samples"]]), q.FAILED)

    def test_only_passed_ends_with_zero(self):
        self.assertEqual([k for k, code in q.CODES.items() if code == 0], [q.PASSED])
        self.assertEqual(q.verdict([], []), q.FAILED)


class ReservationTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(q, "LOCK", os.path.join(tempfile.mkdtemp(prefix="pulse-lock-"), "lock"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def other(self, code):
        return subprocess.run([sys.executable, "-c", f"import qualification as q; q.LOCK = {q.LOCK!r}; {code}"], capture_output=True, text=True,
                              cwd=os.path.dirname(os.path.abspath(q.__file__)))

    def test_heavy_work_and_a_second_run_stand_aside_and_it_ends_with_the_process(self):
        self.assertEqual(self.other("q.stand_aside('A build')").returncode, 0)
        with q.Reserved("a test"):
            build = self.other("q.stand_aside('A build')")
            self.assertEqual(build.returncode, 1)
            self.assertIn("a test", build.stderr)
            self.assertEqual(self.other("q.Reserved('b').__enter__()").returncode, 1)
        self.assertEqual(self.other("q.stand_aside('A build')").returncode, 0)

    def test_this_computer_can_be_measured(self):
        import time
        watch = q.HostWatch()
        time.sleep(1.2)
        self.assertIsNotNone(watch.others())
        self.assertGreater(q.memory_mb()[0], 5)


if __name__ == "__main__":
    unittest.main()
