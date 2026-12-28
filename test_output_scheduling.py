import sys
import threading
import time
import unittest
from unittest import mock

import output_scheduling


class OutputSchedulingTests(unittest.TestCase):
    def tearDown(self):
        output_scheduling.end_output()

    def test_switch_interval_is_short_only_while_output_runs(self):
        before = sys.getswitchinterval()
        report = output_scheduling.begin_output()
        self.assertEqual(sys.getswitchinterval(), output_scheduling.SWITCH_INTERVAL)
        self.assertEqual(report["switch_interval_ms"], 1.0)
        output_scheduling.begin_output()                     # a restart while live changes nothing
        output_scheduling.end_output()
        self.assertEqual(sys.getswitchinterval(), before)
        output_scheduling.end_output()                       # stopping twice is harmless
        self.assertEqual(output_scheduling.state(), {"active": 0})

    def test_windows_timer_and_macos_app_nap_are_requested_and_released(self):
        calls = []
        winmm = mock.Mock(timeBeginPeriod=lambda n: calls.append(("begin", n)) or 0,
                          timeEndPeriod=lambda n: calls.append(("end", n)) or 0)
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(output_scheduling.ctypes, "windll", mock.Mock(winmm=winmm), create=True):
            self.assertTrue(output_scheduling.begin_output()["windows_timer_1ms"])
            output_scheduling.end_output()
        self.assertEqual(calls, [("begin", 1), ("end", 1)])
        with mock.patch.object(sys, "platform", "darwin"), \
                mock.patch.object(output_scheduling, "_mac_begin", return_value="token") as begin, \
                mock.patch.object(output_scheduling, "_mac_end") as end:
            self.assertEqual(output_scheduling.begin_output()["macos_app_nap"], "off while output runs")
            output_scheduling.end_output()
        begin.assert_called_once()
        end.assert_called_once_with("token")

    def test_a_platform_refusal_never_stops_output(self):
        with mock.patch.object(sys, "platform", "darwin"), \
                mock.patch.object(output_scheduling, "_mac_begin", side_effect=OSError("no Foundation")):
            report = output_scheduling.begin_output()
        self.assertIn("could not be turned off", report["macos_app_nap"])
        self.assertEqual(sys.getswitchinterval(), output_scheduling.SWITCH_INTERVAL)

    def test_the_output_thread_reports_its_priority(self):
        result = []
        thread = threading.Thread(target=lambda: result.append(output_scheduling.boost_output_thread()))
        thread.start()
        thread.join()
        self.assertTrue(result[0])
        if sys.platform == "darwin":
            self.assertEqual(result, ["macOS real-time"])

    def test_a_mac_that_refuses_real_time_gets_the_next_best(self):
        with mock.patch.object(sys, "platform", "darwin"), \
                mock.patch.object(output_scheduling, "_mac_realtime", return_value=4), \
                mock.patch.object(output_scheduling.ctypes, "CDLL",
                                  return_value=mock.Mock(pthread_set_qos_class_self_np=lambda *_: 0)):
            self.assertEqual(output_scheduling.boost_output_thread(), "macOS QoS user-interactive")
        output_scheduling._realtime.discard(threading.current_thread())      # only this test sends from the main thread

    @unittest.skipUnless(sys.platform == "darwin", "macOS scheduling")
    def test_other_threads_get_a_steady_priority_only_while_output_runs(self):
        """A thread pushed off the processor while it holds Python's lock kept the output thread waiting (63 ms on an Intel Mac)."""
        import ctypes
        libc = output_scheduling._pthread()

        def level(thread):
            policy, value = ctypes.c_int(), output_scheduling._Priority()
            self.assertEqual(libc.pthread_getschedparam(thread.ident, ctypes.byref(policy), ctypes.byref(value)), 0)
            return policy.value, value.priority
        done, SCHED_RR = threading.Event(), 2
        self.addCleanup(done.set)

        def start(target=done.wait):
            thread = threading.Thread(target=target, daemon=True)
            thread.start()
            return thread

        def output():
            output_scheduling.boost_output_thread()
            ready.set()
            done.wait()
        main, helper = threading.main_thread(), start()
        before = level(main), level(helper)
        report = output_scheduling.begin_output()
        self.assertGreaterEqual(report["macos_steady_threads"], 2)
        self.assertEqual((level(main), level(helper)), ((SCHED_RR, 47), (SCHED_RR, 47)))
        ready = threading.Event()
        sender = start(output)
        ready.wait(5)
        realtime, later = level(sender), start()
        output_scheduling.steady_new_threads()
        self.assertEqual(level(later), (SCHED_RR, 47))        # a helper holds the same lock as the window: 31 made late frames
        self.assertEqual(level(sender), realtime)                # the output thread keeps its own class
        output_scheduling.end_output()
        self.assertEqual((level(main), level(helper)), before)
        self.assertEqual(level(later)[0], before[1][0])
        output_scheduling.steady_new_threads()                   # output is off: nothing happens
        self.assertEqual(level(helper), before[1])

    @unittest.skipUnless(sys.platform == "darwin", "macOS scheduling")
    def test_the_output_thread_wakes_on_time(self):
        """Without it a 40 ms wait took 40 to 50 ms here, and up to 117 ms on a busy Mac."""
        late = []

        def wait():
            output_scheduling.boost_output_thread()
            for _ in range(20):
                before = time.perf_counter()
                threading.Event().wait(.04)
                late.append((time.perf_counter() - before) * 1000 - 40)
        thread = threading.Thread(target=wait)
        thread.start()
        thread.join()
        self.assertLess(sorted(late)[len(late) // 2], 2, late)


if __name__ == "__main__":
    unittest.main()
