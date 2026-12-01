from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from integration_core import CommandQueue
from midi_input import MidiInput, Timecode


class MidiTests(unittest.TestCase):
    def test_drop_frame_conversion(self):
        self.assertAlmostEqual(Timecode(0, 10, 0, 0, "29.97 drop").seconds(), 599.9994)
        self.assertEqual(Timecode(0, 0, 1, 15, "30").seconds(), 1.5)

    def test_port_lifecycle_and_mapping(self):
        backend = Mock()
        backend.get_input_names.return_value = ["Virtual MIDI"]
        backend.open_input.return_value.poll.side_effect = [
            SimpleNamespace(type="note_on", note=45, velocity=80),
            SimpleNamespace(type="note_on", note=36, velocity=0),
            SimpleNamespace(type="control_change", control=7, value=64),
            SimpleNamespace(type="sysex", data=(0x7f, 0x7f, 1, 1, 0b01100001, 2, 3, 4)),
            None,
        ]
        queue = CommandQueue()
        midi = MidiInput(queue, backend)
        self.assertEqual(midi.devices(), ["Virtual MIDI"])
        midi.start("Virtual MIDI")
        midi.poll(3)
        self.assertEqual(list(queue.drain()), [("cue", {"bank": 3, "slot": 9}), ("master", {"value": 50})])
        self.assertEqual(str(midi.timecode), "01:02:03:04 · 30 fps")
        midi.stop()
        backend.open_input.return_value.close.assert_called_once_with()

    def test_quarter_frames_require_complete_order(self):
        midi = MidiInput(CommandQueue())
        for index, value in enumerate((4, 0, 3, 0, 2, 0, 1, 2)):
            midi.accept(SimpleNamespace(type="quarter_frame", frame_type=index, frame_value=value), 1)
        self.assertEqual(str(midi.timecode), "01:02:03:04 · 25 fps")
        midi.accept(SimpleNamespace(type="quarter_frame", frame_type=5, frame_value=9), 1)
        self.assertEqual(str(midi.timecode), "01:02:03:04 · 25 fps")
