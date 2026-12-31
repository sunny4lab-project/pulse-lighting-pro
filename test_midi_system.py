"""The MIDI driver is asked from one thread without windows, and a driver that hangs holds nobody for ever. Simulated driver."""
import threading
import time
import types
import unittest

import midi_input
import midi_system
import signal_output


class Driver:
    def __init__(self, slow=0):
        self.threads, self.slow, self.closed = [], slow, 0

    def _asked(self):
        self.threads.append(threading.current_thread())
        time.sleep(self.slow)

    def get_input_names(self):
        self._asked()
        return ["Pads"]

    def get_output_names(self):
        self._asked()
        return ["Desk"]

    def open_input(self, name, callback=None):
        self._asked()
        if name != "Pads":
            raise OSError(f"unknown port {name!r}")
        return types.SimpleNamespace(close=lambda: setattr(self, "closed", self.closed + 1), callback=callback)

    open_output = open_input


class MidiSystemTests(unittest.TestCase):
    def test_every_question_comes_from_the_same_thread_and_never_from_the_windows(self):
        driver = Driver()
        system = midi_system.MidiSystem(driver)
        self.assertEqual((system.get_input_names(), system.get_output_names()), (["Pads"], ["Desk"]))
        self.assertIsNotNone(system.open_input("Pads", callback=print).callback)
        other = threading.Thread(target=system.get_input_names)
        other.start()
        other.join(5)
        self.assertEqual((len(driver.threads), set(driver.threads)), (4, {system.thread}))
        self.assertIsNot(system.thread, threading.current_thread())

    def test_what_the_driver_says_reaches_the_person(self):
        with self.assertRaisesRegex(OSError, "unknown port 'Gone'"):
            midi_system.MidiSystem(Driver()).open_input("Gone")

    def test_a_driver_that_hangs(self):
        driver = Driver(slow=.4)
        system, began = midi_system.MidiSystem(driver, wait=.1), time.monotonic()
        with self.assertRaisesRegex(OSError, "does not answer"):
            system.open_input("Pads")
        self.assertLess(time.monotonic() - began, .35)
        end = time.monotonic() + 5
        while not driver.closed and time.monotonic() < end:
            time.sleep(.01)
        self.assertEqual(driver.closed, 1)        # it opened too late: closed again
        driver.slow = 0
        self.assertEqual(system.get_input_names(), ["Pads"])

    def test_the_program_uses_it(self):
        self.assertIs(midi_input.MidiInput(None)._backend(), midi_system.SYSTEM)
        self.assertIs(signal_output.SignalOutput(None).backend(), midi_system.SYSTEM)


if __name__ == "__main__":
    unittest.main()
