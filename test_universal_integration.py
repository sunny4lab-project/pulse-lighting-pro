import math
from pathlib import Path
import struct
import tempfile
import time
import unittest

from audio_input import AudioInput
from director_audio_routing import choose_metrics
from integration_core import CommandQueue
from integration_profiles import IntegrationProfiles
from midi_input import MidiInput
from preview_websocket import respond
from remote_control import RemoteState
from osc_input import decode_command
from sync_clock import SyncClock
from wasapi_loopback import WasapiLoopbackBackend
from audio_backend import CaptureSettings


class Stream:
    active = True

    def start(self):
        pass

    def stop(self):
        self.active = False

    def close(self):
        pass


class Backend:
    device = "Test interface"

    def describe(self, device):
        return {"name": self.device, "max_input_channels": 2, "hostapi": 1}

    def open(self, settings, callback):
        self.settings, self.callback = settings, callback
        return Stream(), settings.rate or 48000


class PCM:
    def __getitem__(self, selection):
        return [0.0 if selection[1] == 0 else .5] * 1024


class UniversalTests(unittest.TestCase):
    def test_wasapi_loopback_selects_render_endpoint_and_deinterleaves(self):
        from unittest.mock import Mock
        driver=Mock()
        api=driver.PyAudio.return_value
        endpoint={"name":"Speakers","index":4,"maxInputChannels":2,"isLoopbackDevice":True,
                  "defaultSampleRate":48000}
        api.get_loopback_device_info_generator.return_value=iter([endpoint])
        api.get_device_info_by_index.return_value=endpoint
        backend=WasapiLoopbackBackend(driver)
        device,label=backend.devices()[0]
        self.assertIn("WASAPI loopback",label)
        stream,rate=backend.open(CaptureSettings(device,(1,2)),
                                 lambda data,*_: self.assertEqual(list(data[:,1].copy()),[.5,.75]))
        args=api.open.call_args.kwargs
        self.assertEqual((args["input_device_index"],args["channels"],rate),(4,2,48000))
        self.assertEqual(args["stream_callback"](struct.pack("<ffff",0,.5,0,.75),2,None,0),
                         (None,driver.paContinue))
        stream.close()
        self.assertEqual(api.terminate.call_count,2)
    def test_websocket_protocol_uses_existing_roles_and_revocation(self):
        queue=CommandQueue()
        state=RemoteState(queue)
        token,_=state.pair(state.invite("Operator"))
        header="Bearer "+token
        self.assertEqual(respond(state,"", '{"type":"status"}')["status"],401)
        self.assertEqual(respond(state,header,'{"type":"status"}')["status"],200)
        self.assertEqual(respond(state,header,'{"type":"action","action":"blackout","args":{}}')["status"],403)
        self.assertEqual(respond(state,header,'{"type":"action","action":"master","args":{"value":80}}')["status"],202)
        self.assertEqual(list(queue.drain()),[("master",{"value":80})])
        state.revoke()
        self.assertEqual(respond(state,header,'{"type":"status"}')["status"],401)
    def test_director_routing_uses_explicit_channels_without_fallback(self):
        levels={"energy":.2,"tempo_estimate":120,"last_onset":2,
                "channels":{1:{"energy":.2,"tempo_estimate":120,"last_onset":2},
                            2:{"energy":.8,"tempo_estimate":90,"last_onset":5}}}
        self.assertEqual(choose_metrics(levels,2,1,2),(.8,120,5))
        self.assertEqual(choose_metrics(levels,3,0,3),(0,120,None))
    def test_worker_channel_meters_and_safe_manual_reconnect(self):
        # Collect Tk variables left by earlier GUI tests here, on the main thread: if the garbage
        # collector runs them in the audio worker instead, each Variable.__del__ stalls about a second
        # on Windows ("main thread is not in main loop") and the worker misses the deadline.
        import gc
        gc.collect()
        backend = Backend()
        audio = AudioInput(backend)
        try:
            audio.start(2, channels=(1, 2), rate=44100, blocksize=512)
            backend.callback(PCM(), 1024, None, None)
            # Wait for the worker's analysis itself: poll() hides reports older than 0.5 s by capture
            # time, and a slow CI runner can take longer than that for the first analysis.
            deadline = time.monotonic()+10
            while audio.last is None and time.monotonic() < deadline:
                time.sleep(.005)
            report = audio.last[1]["channels"]
            self.assertTrue(report[1]["silent"])
            self.assertAlmostEqual(report[2]["peak"], .5)
            self.assertGreater(report[2]["bands"][0], .4)
            self.assertEqual((audio.rate, backend.settings.blocksize), (44100,512))
            audio.stream.active = False
            self.assertEqual(audio.connection(), "Disconnected")
            backend.device = "Different input"
            with self.assertRaisesRegex(ValueError,"device changed"):
                audio.reconnect()
            backend.device = "Test interface"
            audio.reconnect()
            self.assertEqual(audio.connection(), "Waiting for audio")
        finally:
            audio.stop()

    def test_clock_loss_recovery_and_osc_validation(self):
        now = [0.0]
        clock = SyncClock(lambda:now[0])
        clock.configure("MIDI Clock", 120, .015)
        midi = MidiInput(CommandQueue())
        midi.clock_receiver = clock.midi_tick
        from types import SimpleNamespace
        for _ in range(12):
            now[0] += 1/48
            midi.accept(SimpleNamespace(type="clock"), 1, now[0])
        self.assertAlmostEqual(clock.tempo(),120)
        now[0] += 1
        self.assertIsNone(clock.tempo())
        for _ in range(8):
            now[0] += 1/48
            clock.midi_tick()
        self.assertAlmostEqual(clock.tempo(),120)
        clock.configure("OSC", 110, 0)
        packet = b"/pulse/tempo\0\0\0\0,f\0\0"+struct.pack(">f",123)
        action, args = decode_command(packet)
        queue = CommandQueue()
        queue.submit(action, **args)
        clock.osc(next(queue.drain())[1]["value"])
        self.assertEqual(clock.tempo(),123)
        now[0] += 4
        self.assertIsNone(clock.tempo())
        with self.assertRaises(ValueError):
            queue.submit("tempo",value=math.nan)

    def test_learn_profile_persistence_and_blackout_opt_in(self):
        queue = CommandQueue()
        mappings = IntegrationProfiles(queue)
        mappings.learning = "OSC"
        self.assertTrue(mappings.dispatch("OSC","/custom/opening"))
        self.assertEqual(mappings.learned,("OSC","/custom/opening"))
        self.assertEqual(list(queue.drain()),[])
        mappings.bind("OSC","/custom/opening","cue",{"bank":2,"slot":1})
        mappings.bind("MIDI","note:1:36","blackout",{})
        self.assertTrue(mappings.dispatch("MIDI","note:1:36"))
        self.assertEqual(list(queue.drain()),[])
        mappings.allow_blackout = True
        mappings.dispatch("MIDI","note:1:36")
        self.assertEqual(list(queue.drain()),[("blackout",{})])
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"profile.json"
            mappings.save(file)
            mappings.load(file)
            self.assertFalse(mappings.allow_blackout)
            fresh=IntegrationProfiles(queue)
            fresh.load(file)
            self.assertFalse(fresh.allow_blackout)
            fresh.dispatch("OSC","/custom/opening")
            self.assertEqual(list(queue.drain()),[("cue",{"bank":2,"slot":1})])
            file.write_text('{"version":1,"mappings":[{}]}',encoding="utf-8")
            with self.assertRaises(ValueError):
                fresh.load(file)
            self.assertEqual(fresh.routes,mappings.routes)
