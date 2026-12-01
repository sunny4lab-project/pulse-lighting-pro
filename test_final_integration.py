import json
import tempfile
import unittest
import wave
from pathlib import Path
from threading import Event
from types import SimpleNamespace

from enterprise_pool import EnterprisePatch
from fixture_intelligence import compare_rdm_profile, parse_profile, validate_profile
from integration_core import CommandQueue
from midi_input import MidiInput
from obs_input import ObsInput
from osc_input import decode_command
from show_project import load_show, save_show
from wave_reference import WaveReference


class IntegrationTests(unittest.TestCase):
    def test_obs_reconnects_after_an_identified_connection_drops(self):
        connected=Event()
        attempts=[]
        def connector(*args,**kwargs):
            hello=iter(({"op":0,"d":{"rpcVersion":1}},{"op":2}))
            attempts.append(1)
            if len(attempts)==2:
                connected.set()
            def recv():
                message=next(hello,None)
                return "" if message is None else json.dumps(message)
            return SimpleNamespace(recv=recv,
                                   send=lambda _:None,close=lambda **_:None)
        adapter=ObsInput(connector,reconnect=True)
        adapter.start(4455,"")
        try:
            self.assertTrue(connected.wait(3))
            self.assertGreaterEqual(len(attempts),2)
            self.assertIsNone(adapter.consume()[1])
        finally:
            adapter.stop()
    def test_profile_and_rdm_compatibility(self):
        profile={"model":"Example","footprint":8,"channels":{"Dimmer":1,"Pan":2,"PanFine":3},
                 "rdm":{"manufacturer_id":42,"model_id":2,"personality":1}}
        self.assertEqual(validate_profile(profile),{"manufacturer":"Unknown",**profile})
        device={**profile["rdm"],"footprint":8,"address":505}
        self.assertIn("identity agrees",compare_rdm_profile(profile,device))
        self.assertIn("Mismatch: RDM model id",compare_rdm_profile(profile,{**device,"model_id":7}))
        self.assertIn("does not fit",compare_rdm_profile(profile,{**device,"address":506}))
        for change in ({"footprint":True},{"footprint":8.2},{"model":" "},{"channels":{"Dimmer":1,"PanFine":3}},
                       {"channels":{"Dimmer":1,"DIMMER":2}},{"rdm":{"personality":1}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_profile({**profile,**change})
        with self.assertRaisesRegex(ValueError,"Duplicate fixture profile field"):
            parse_profile('{"model":"Example","footprint":8,"channels":{"Dimmer":1,"Dimmer":5}}')

    def test_vendor_routes_persist_and_cannot_refer_to_missing_cues(self):
        queue=CommandQueue()
        packet=b"/pulse/atem/program/4\0"
        packet+=b"\0"*(-len(packet)%4)+b",\0\0\0"
        action,args=decode_command(packet)
        queue.submit(action,**args)
        self.assertEqual(list(queue.drain()),[("vendor",{"source":"atem","event":"program/4"})])
        with self.assertRaises(ValueError):
            queue.submit("vendor",source="remote",event="arm")
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"show.json"
            routes={("atem","program/4"):(3,1),("obs","Opening"):(3,1)}
            with self.assertRaises(ValueError):
                save_show(file,EnterprisePatch(),{},integration_routes=routes)
            save_show(file,EnterprisePatch(),{(3,1):{}},integration_routes=routes)
            self.assertEqual(load_show(file,include_integration_routes=True)[-1],routes)

    def test_configured_midi_channel_and_bank_in_same_batch(self):
        queue=CommandQueue()
        midi=MidiInput(queue)
        midi.channel=2
        messages=iter([SimpleNamespace(type="note_on",channel=1,velocity=90,note=36),
                       SimpleNamespace(type="program_change",channel=2,program=6),
                       SimpleNamespace(type="control_change",channel=2,control=25,value=127),
                       SimpleNamespace(type="note_on",channel=2,velocity=90,note=36)])
        midi.port=SimpleNamespace(poll=lambda:next(messages,None))
        midi.poll(1)
        self.assertEqual(list(queue.drain()),[("bank",{"value":7}),
                         ("fader",{"bank":7,"slot":5,"value":100}),("cue",{"bank":7,"slot":0})])

    def test_pulse_studio_style_24_bit_export_uses_selected_channel(self):
        clock=[10.0]
        source=WaveReference(lambda:clock[0])
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"pulse-studio.wav"
            with wave.open(str(file),"wb") as output:
                output.setparams((2,3,48000,0,"NONE","not compressed"))
                output.writeframes((b"\0\0\0"+(1<<22).to_bytes(3,"little"))*4800)
            source.start(file,2)
            self.assertIsNone(source.poll())
            clock[0]=10.2
            result=source.poll()
            self.assertAlmostEqual(result["energy"],.175)
            self.assertTrue(source.finished)
            self.assertIsNone(source.poll())
            source.stop()
            self.assertIsNone(source.stream)
