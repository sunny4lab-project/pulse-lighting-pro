import math
import socket
from select import select
import struct
from time import monotonic
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from audio_analysis import AudioAnalysis
from integration_core import CommandQueue
from integration_profiles import IntegrationProfiles
from ltc_input import LTCDecoder
from midi_input import MidiInput
from osc_input import OscInput


class IntegrationCompletionTests(unittest.TestCase):
    def test_midi_timecode_reverse_rejects_cross_gap_frames(self):
        midi = MidiInput(CommandQueue())
        midi.port = SimpleNamespace(closed=False)
        now = monotonic()
        nibbles = (4, 0, 3, 0, 2, 0, 1, 2)
        for part in reversed(range(8)):
            midi.accept(SimpleNamespace(type="quarter_frame", frame_type=part, frame_value=nibbles[part]), 1, now)
        self.assertEqual(str(midi.fresh_timecode()), "01:02:03:04 · 25 fps")
        midi.timecode_updated = now-1
        for part in range(8):
            midi.accept(SimpleNamespace(type="quarter_frame", frame_type=part, frame_value=nibbles[part]), 1,
                        now-1 if part < 4 else now)
        self.assertIsNone(midi.fresh_timecode())

    def test_ltc_multiblock_pcm_and_sequential_lock(self):
        samples = []
        level = .5
        for frame in range(4):
            data = [0] * 64
            for bit in range(4):
                data[bit] = frame >> bit & 1
            for bit in data + list(map(int, "0011111111111101")):
                samples.extend([level] * 10)
                if bit:
                    level *= -1
                samples.extend([level] * 10)
                level *= -1
        samples.append(level)
        decoder = LTCDecoder(48000, "30")
        results = [decoder.feed(samples[i:i+173]) for i in range(0,len(samples),173)]
        self.assertEqual([code.frame for code in results if code], [1, 2, 3])

    def test_continuous_midi_osc_and_profile_roundtrip(self):
        queue = CommandQueue()
        profile = IntegrationProfiles(queue)
        profile.learning = "MIDI"
        midi = MidiInput(queue)
        midi.event_receiver = profile.dispatch
        cc = SimpleNamespace(type="control_change", channel=0, control=10, value=64)
        midi.accept(cc, 1)
        self.assertEqual(profile.learned, ("MIDI", "cc:1:10"))
        self.assertEqual(list(queue.drain()), [])
        profile.bind("MIDI", "cc:1:10", "master", {"value": 0}, (0,0,127,100,0))
        with self.assertRaisesRegex(ValueError, "already mapped"):
            profile.bind("MIDI", "cc:1:10", "master", {"value": 0})
        midi.accept(cc, 1)
        self.assertEqual(list(queue.drain()), [("master", {"value": 50})])
        profile.bind("OSC", "/fader", "fader", {"bank": 1,"slot": 0,"value": 0}, (1,0,1,0,100))
        profile.bind("OSC", "/blackout", "blackout", {})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            profile.save(path)
            profile.allow_blackout = True
            profile.load(path)
        profile.dispatch("OSC", "/blackout")
        profile.dispatch("OSC", "/fader", (math.nan,))
        self.assertEqual(list(queue.drain()), [])
        osc = OscInput(queue)
        osc.event_receiver = profile.dispatch
        port = osc.start(0)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                sender.sendto(b"/fader\0\0,if\0" + struct.pack(">if", 31, .75), ("127.0.0.1", port))
            ready, _, _ = select([osc.socket], [], [], 2)
            self.assertTrue(ready, "Loopback OSC packet did not reach the listener")
            osc.poll()
        finally:
            osc.stop()
        self.assertEqual(list(queue.drain()), [("fader", {"bank": 1,"slot": 0,"value": 75})])

    def test_audio_analysis_responds_to_signal_and_sensitivity(self):
        audio = AudioAnalysis(48000)
        tone = [.08 * math.sin(math.tau * 60 * i / 48000) for i in range(1024)]
        first = audio.feed(tone, 0, 4)
        self.assertTrue(first["kick"])
        self.assertTrue(first["onset"])
        self.assertGreater(first["bass"], first["bands"][2])
        self.assertFalse(AudioAnalysis(48000).feed(tone, 0, .25)["onset"])
        self.assertTrue(audio.feed([0] * 1024, .5)["silent"])
