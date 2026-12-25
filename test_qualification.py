"""The verdict of a qualification run: every single miss has to turn it, and a busy computer never counts."""
import copy
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import qualification as q
from output_stats import FrameTiming

GOOD = {
    "minutes": 180, "elapsed_minutes": 180.03, "frames": 269571, "frames_due": 270000, "dmx_late": 0, "dmx_dropped": 0, "write_errors": 22,
    "write_errors_expected": 22, "write_errors_unexpected": [],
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
        for values in ({"dmx_late": 1}, {"dmx_dropped": 1}, {"write_errors": 23},
                       {"write_errors_unexpected": [{"route": "Network"}], "write_errors_expected": 21}, {"write_errors_expected": 21}, {"output_faults": [{"at_s": 5}]}, {"output_running_at_end": False},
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

    def test_a_run_that_stopped_taking_readings_fails(self):
        """25 December, d724be7: the readings ended at minute 134 of 180 and the last one was reported as the end."""
        for kept in (GOOD["samples"][:135], GOOD["samples"][:60] + GOOD["samples"][61:], GOOD["samples"][5:], GOOD["samples"][:1], []):
            with self.subTest(readings=len(kept)):
                self.assertEqual(self.changed(samples=kept), q.FAILED)
        self.assertEqual(q.longest_without_reading({**GOOD, "samples": GOOD["samples"][:135]}), 46.0)
        short = {"minutes": 1, "elapsed_minutes": 1.03, "samples": GOOD["samples"][:2]}
        self.assertLessEqual(q.longest_without_reading(short), q.READING_GAP_MINUTES)

    def test_no_unplug_test_begins_without_time_to_finish(self):
        self.assertEqual(q.unplug_times(180, 15), [15 * n for n in range(1, 12)])
        self.assertEqual(q.unplug_times(20, 2), [2 * n for n in range(1, 10)])
        self.assertEqual((len(q.unplug_times(6, .4)), len(q.unplug_times(5, 1.2)), q.unplug_times(1, 0), q.unplug_times(2, .95)), (14, 4, [], [.95]))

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


class ReadingTests(unittest.TestCase):
    """The readings around a reconnect, where the new output session has sent no frame, one or two."""
    @staticmethod
    def session(frames, start=1.0, errors=0):
        timing = FrameTiming(.04)
        for n in range(frames):
            timing.record(now=start + n * .04)
        for _ in range(errors):
            timing.error("mock", "unplugged", now=start)
        return timing.summary(now=start + 1)

    def test_a_new_session_without_an_interval_does_not_stop_the_total(self):
        before = self.session(50, errors=2)
        for frames in (0, 1, 2):
            with self.subTest(frames=frames):
                total = q.combine_sessions([before, self.session(frames, start=9.0)])
                self.assertEqual((total["frames"], total["write_errors"], total["late"], total["dropped"], total["sessions"]), (50 + frames, 2, 0, 0, 2))
                self.assertEqual(total["jitter_ms"], before["jitter_ms"])
                self.assertEqual(total["rate_hz"], 25.0 if frames == 2 else None)

    def test_jitter_that_nobody_knows_stays_unknown(self):
        for counts in ((0,), (1,), (0, 1), (1, 1, 0)):
            self.assertIsNone(q.combine_sessions([self.session(n) for n in counts])["jitter_ms"])

    def test_late_frames_and_errors_of_every_session_are_kept(self):
        late = FrameTiming(.04)
        for now in (1.0, 1.04, 1.16):
            late.record(now=now)
        total = q.combine_sessions([late.summary(now=2), self.session(1, errors=1), self.session(2, errors=2)])
        self.assertEqual((total["late"], total["dropped"], total["write_errors"], total["max_interval_ms"]), (1, 2, 3, 120.0))

    @staticmethod
    def timetable(last, delays=(), fail=()):
        """Runs keep_reading on a pretended clock. delays {reading: s late}. Returns (times of the readings, errors, missed)."""
        now, errors, taken, waiting, delays = [100.0], [], [], [], dict(delays)

        def take():
            taken.append(round(now[0] - 100, 1))
            if len(taken) - 1 in fail:
                raise TypeError("no jitter yet")
        tick = q.keep_reading(lambda ms, call: waiting.append((ms, call)), take, errors, last, clock=lambda: now[0])
        tick()
        while waiting:
            ms, call = waiting.pop()
            now[0] += ms / 1000 + delays.pop(len(taken), 0)
            call()
        return taken, errors, tick.missed

    def test_a_reading_every_minute_to_the_very_end(self):
        taken, errors, missed = self.timetable(180)
        self.assertEqual((taken, errors, missed), ([60.0 * n for n in range(181)], [], 0))

    def test_a_failed_reading_is_recorded_and_the_next_one_still_comes(self):
        taken, errors, missed = self.timetable(5, fail=(2, 4))
        self.assertEqual((len(taken), errors, missed), (6, ["reading: TypeError: no jitter yet"] * 2, 0))

    def test_late_callbacks_do_not_push_the_later_readings_back(self):
        taken, _errors, missed = self.timetable(6, delays={2: 20, 3: 45, 5: 59})
        self.assertEqual((taken, missed), ([0, 60, 140, 225, 240, 359, 360], 0))

    def test_readings_missed_by_a_long_delay_are_counted_and_not_made_up(self):
        taken, _errors, missed = self.timetable(6, delays={2: 130})
        self.assertEqual((taken, missed), ([0, 60, 250, 300, 360], 2))
        samples = [{"minute": t / 60, "memory_mb": 250, "others_percent": 4} for t in taken]
        self.assertGreater(q.longest_without_reading({"samples": samples, "elapsed_minutes": 6.03}), q.READING_GAP_MINUTES)
        self.assertEqual(self.timetable(3, delays={1: 500})[::2], ([0, 560], 2))          # never more than were due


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
