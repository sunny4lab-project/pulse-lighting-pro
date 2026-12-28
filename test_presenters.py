"""The link to presentation programs against pretended ones on this computer. Their answers have the form of the official description
(ProPresenter) or of the published source (OpenLP, FreeShow). And signals of any other program."""
import http.server
import json
import threading
import time
import unittest

import auto_lights
import presenter_link as pp

WORDS = "These are the words of a slide that nobody may keep"
SONGS = {"First Song": [("Verse 1", 2), ("Chorus", 3), ("Verse 1", 1)], "Welcome": [("", 1)]}


class Pretended:
    """Speaks like ProPresenter 7."""

    def __init__(self):
        self.song, self.index, self.asked, self.mode = "First Song", 0, [], "good"
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self):
                outer.asked.append((self.command, self.path))
                body = outer.body(self.path)
                if outer.mode == "slow":
                    time.sleep(.5)
                self.send_response(200 if body is not None else 204)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if body is not None:
                    self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())
            do_GET = do_POST = do_PUT = do_DELETE = answer

            def log_message(self, *_):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()

    def body(self, path):
        if self.mode in ("OpenLP", "FreeShow"):
            return getattr(self, self.mode.lower())(path)
        if self.mode == "garbage":
            return b"<html>something else</html>"
        if self.mode == "other":
            return {"hello": 1}
        if path == "/version":
            return {"name": "Pretended", "platform": "mac", "os_version": "15", "host_description": "ProPresenter 7.16", "api_version": "v1"}
        if self.song is None:
            return None if path == pp.ACTIVE else {"presentation_index": None}
        ident = {"uuid": "id-" + self.song, "name": self.song, "index": 2}
        if path == pp.INDEX:
            return {"presentation_index": {"index": self.index, "presentation_id": ident}}
        if path == pp.ACTIVE:
            return {"presentation": {"id": ident, "groups": [{"name": name, "color": {}, "slides": [{"enabled": True, "notes": WORDS, "text": WORDS, "label": ""}] * count} for name, count in SONGS[self.song]],
                                     "has_timeline": False, "destination": "presentation"}}
        return None

    def openlp(self, path):
        if path == pp.LP_SYSTEM:
            return {"websocket_port": 4317, "login_required": True, "api_version": 2, "api_revision": 7}
        if path != pp.LP_LIVE:
            return None
        if self.song is None:
            return {}
        tag = ("V1", "C1", "B2", "X", 4)[self.index]
        return {"title": self.song, "name": "songs", "type": 1, "footer": [WORDS], "slides": [{"tag": tag, "title": self.song, "selected": False, "text": WORDS, "html": WORDS}], "id": "1"}

    def freeshow(self, path):
        from urllib.parse import parse_qs, urlsplit
        asked = parse_qs(urlsplit(path).query)
        action = asked["action"][0]
        if action == "get_output":
            data = {"slide": {"id": "a1b2c3", "layout": "x", "index": self.index, "line": 0} if self.song else None, "background": None}
        elif action == "get_output_group_name":
            data = ("Verse", "Chorus")[self.index]
        elif action == "get_show" and json.loads(asked["data"][0]) == {"id": "a1b2c3"}:
            data = {"name": self.song, "category": "song", "slides": {"s": {"group": "Verse", "items": [{"lines": [WORDS]}]}}}
        else:
            raise AssertionError(path)
        return {"action": action, "data": data}

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Link(unittest.TestCase):
    def setUp(self):
        self.other = Pretended()
        self.addCleanup(self.other.close)
        self.link = pp.SlideLink()
        self.addCleanup(self.link.stop)
        for name, value in (("EVERY", .02), ("AGAIN", .1), ("PATIENCE", .3)):
            old = getattr(pp, name)
            setattr(pp, name, value)
            self.addCleanup(setattr, pp, name, old)

    def until(self, what, seconds=5):
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end, (self.link.state, self.link.problem))
            time.sleep(.01)

    def test_the_song_and_its_part(self):
        self.link.start("localhost", self.other.port)
        self.until(lambda: self.link.now)
        self.assertEqual((self.link.now, self.link.version, self.link.state), (("First Song", "Verse 1", 0), "ProPresenter 7.16", "First Song · Verse 1"))
        for index, part in ((1, "Verse 1"), (2, "Chorus"), (4, "Chorus"), (5, "Verse 1"), (9, "")):
            self.other.index = index
            self.until(lambda: self.link.now and self.link.now[2] == index)
            self.assertEqual(self.link.now[1], part)
        self.other.song, self.other.index = "Welcome", 0
        self.until(lambda: self.link.now and self.link.now[0] == "Welcome")
        self.other.song = None
        self.until(lambda: self.link.now is None)
        self.assertEqual(self.link.state, "Connected, no slide is on")

    def test_it_only_reads_and_keeps_no_words(self):
        self.link.start("127.0.0.1", self.other.port)
        self.until(lambda: self.link.now)
        for index in range(6):
            self.other.index = index
            time.sleep(.05)
        self.assertEqual({method for method, _path in self.other.asked}, {"GET"})
        self.assertEqual({path for _method, path in self.other.asked}, {pp.VERSION, pp.INDEX, pp.ACTIVE})
        self.assertEqual(self.other.asked.count(("GET", pp.ACTIVE)), 1)                                      # the big answer once for each song
        self.assertNotIn("nobody may keep", repr(vars(self.link)))
        self.assertNotIn("nobody may keep", repr(pp.groups_of(self.other.body(pp.ACTIVE))))

    def test_what_goes_wrong_is_said_and_tried_again(self):
        for mode, words in (("garbage", ""), ("other", "not ProPresenter"), ("slow", "")):
            with self.subTest(mode=mode):
                self.other.mode = mode
                self.link.start("127.0.0.1", self.other.port)
                self.until(lambda: self.link.problem)
                self.assertIn(words, self.link.problem)
                self.assertEqual((self.link.now, self.link.state), (None, "No answer, trying again"))
                self.other.mode = "good"
                self.until(lambda: self.link.now)
                self.assertEqual(self.link.problem, "")
        began = time.monotonic()
        self.link.stop()
        self.assertLess(time.monotonic() - began, .1)
        time.sleep(.4)
        count = len(self.other.asked)
        time.sleep(.2)
        self.assertEqual((len(self.other.asked), self.link.now, self.link.state), (count, None, "Not connected"))

    def test_openlp(self):
        self.other.mode = "OpenLP"
        self.link.start("127.0.0.1", self.other.port, "OpenLP")
        self.until(lambda: self.link.now)
        for index, part in enumerate(("Verse 1", "Chorus 1", "Bridge 2", "X", "")):
            self.other.index = index
            self.until(lambda: self.link.now and self.link.now[1] == part)
            self.assertEqual(self.link.now[0], "First Song")
        self.other.song = None
        self.until(lambda: self.link.now is None)
        self.assertEqual({path for _m, path in self.other.asked}, {pp.LP_SYSTEM, pp.LP_LIVE})
        self.assertEqual({m for m, _path in self.other.asked}, {"GET"})
        self.assertNotIn("nobody may keep", repr(vars(self.link)))

    def test_freeshow_is_only_asked_never_told(self):
        self.other.mode = "FreeShow"
        self.link.start("127.0.0.1", self.other.port, "FreeShow")
        self.until(lambda: self.link.now)
        self.assertEqual(self.link.now, ("First Song", "Verse", 0))
        self.other.index = 1
        self.until(lambda: self.link.now and self.link.now[1] == "Chorus")
        self.other.song = None
        self.until(lambda: self.link.now is None)
        self.assertTrue(all("action=get_" in path for _m, path in self.other.asked))
        self.assertEqual(sum("get_show" in path for _m, path in self.other.asked), 1)
        self.assertNotIn("nobody may keep", repr(vars(self.link)))

    def test_the_wrong_program_and_a_password_are_said(self):
        self.other.mode = "OpenLP"
        self.link.start("127.0.0.1", self.other.port, "ProPresenter 7")
        self.until(lambda: self.link.problem)
        self.assertIn("not ProPresenter", self.link.problem)
        with self.assertRaises(ValueError):
            self.link.start("127.0.0.1", self.other.port, "PowerPoint")
        reader = pp.OpenLP(lambda path: {"api_version": "v1"})
        self.assertRaises(OSError, reader.begin)
        reader = pp.FreeShow(lambda path: {"action": "get_output", "data": {"slide": {"id": "a/b?x", "index": 0}}})
        self.assertIsNone(reader.now())                                                                      # an id that is none never gets into an address

    def test_only_a_computer_in_this_building(self):
        for host, port in (("", 1), ("a b", 1), ("http://x", 1), ("localhost", "x"), ("localhost", 0), ("localhost", 70000), ("x/y", 1)):
            with self.subTest(host=host, port=port), self.assertRaises(ValueError):
                pp.check_place(host, port)
        with self.assertRaisesRegex(ValueError, "on the internet"):
            pp._address("8.8.8.8")
        self.assertEqual(pp._address("192.168.1.20"), "192.168.1.20")

    def test_strange_answers(self):
        for answer in (None, 5, {}, {"presentation": None}, {"presentation": {"groups": None}}, {"presentation": {"groups": [3, {"slides": 4}, {"name": 7, "slides": []}]}}):
            self.assertIn(pp.groups_of(answer), ([], [("", 0)]))
        self.assertEqual(pp._name("A\n\x00B" + "x" * 500)[:3], "ABx")


class Proposals(unittest.TestCase):
    def setUp(self):
        cues = {(1, n): {} for n in range(6)}
        self.auto = auto_lights.Automation(auto_lights.check({"order": [{"name": "Welcome", "scene": (1, 0)}, {"name": "First Song"}, {"name": "Sermon", "scene": (1, 5)}],
                                                              "links": [{"words": "Chorus", "of": "Part", "scene": (1, 1)}, {"words": "Second song", "of": "Song", "scene": (1, 2)},
                                                                        {"words": "Gone", "of": "Song", "scene": (9, 9)}]}, cues, set()))

    def test_songs_and_parts_propose_what_a_person_linked(self):
        auto = self.auto
        self.assertEqual(len(auto.settings["links"]), 2)
        auto.slides("First Song", "Chorus", True, None)
        self.assertIsNone(auto.offer)                                                                        # Off
        auto.choose("Suggest")
        auto.slides("welcome", "", True, None)
        self.assertEqual((auto.at, auto.offer[0], auto.origin), (0, (1, 0), "order"))
        auto.slides("Welcome", "Chorus", False, (1, 0))
        self.assertEqual(auto.offer[0], (1, 0))                                                              # a part with its own scene keeps it
        auto.slides("First Song", "Verse 1", True, (1, 0))
        self.assertEqual((auto.at, auto.offer), (1, None))
        auto.slides("First Song", "CHORUS", False, (1, 0))
        self.assertEqual((auto.offer, auto.origin), (((1, 1), "The slides: First Song · CHORUS"), "slides"))
        auto.dismiss()
        auto.slides("First Song", "Chorus", False, (1, 1))
        self.assertIsNone(auto.offer)
        auto.slides("Second Song", "Verse", True, (1, 1))
        self.assertEqual(auto.offer[0], (1, 2))
        for wrong in ({"words": "", "of": "Song", "scene": (1, 1)}, {"words": "A", "of": "Slide", "scene": (1, 1)}, {"words": "A", "of": "Song"}):
            with self.assertRaises(ValueError):
                auto_lights.check({"links": [wrong]}, {(1, 1): {}}, set())


    def test_a_signal_is_somebodys_own_timing(self):
        cues = {(1, n): {} for n in range(4)}
        auto = auto_lights.Automation(auto_lights.check({"order": [{"name": "A"}, {"name": "B", "scene": (1, 3)}], "links": [
            {"words": "MIDI note:1:60", "of": "Signal", "scene": (1, 1)}, {"words": "OSC /go/two", "of": "Signal", "scene": (1, 2)}, {"words": "MIDI pc:1:5", "of": "Signal", "scene": "next"}]}, cues, set()))
        self.assertTrue(auto.signal("MIDI note:1:60", None))                                                 # Off: it belongs here, but nothing happens
        self.assertIsNone(auto.offer)
        self.assertFalse(auto.signal("MIDI note:1:61", None))
        auto.choose("Automatic")
        auto.signal("MIDI note:1:60", None)
        self.assertEqual(auto.due(0, fading=True), (1, 1))
        auto.took((1, 1), 0, True)
        auto.signal("OSC /go/two", (1, 1))
        self.assertIsNone(auto.due(.5))                                                                      # a stream of signals is no strobe
        self.assertEqual(auto.due(1.1), (1, 2))
        self.assertIsNone(auto.due(1.1, blackout=True))
        auto.touched(1.2)
        auto.signal("MIDI note:1:60", (1, 2))
        self.assertIsNone(auto.due(2.5))                                                                     # a person at the console comes first
        auto.give_back()
        auto.signal("MIDI pc:1:5", None)
        auto.signal("MIDI pc:1:5", None)
        self.assertEqual((auto.at, auto.offer[0]), (1, (1, 3)))
        auto.signal("MIDI pc:1:5", None)
        self.assertEqual(auto.at, 1)


class MusicProgram(unittest.TestCase):
    """MIDI clock with start, stop and song position, as any music program sends it."""

    def setUp(self):
        from music_deck import MusicDeck
        from sync_clock import SyncClock
        import types
        self.now = 50.0
        self.sync = SyncClock(clock=lambda: self.now)
        self.sync.source = "MIDI Clock"
        self.deck = MusicDeck(types.SimpleNamespace(sync=self.sync, audio=None, cues={}), clock=lambda: self.now)

    def clocks(self, count, bpm=120):
        for _ in range(count):
            self.sync.midi_tick(self.now)
            self.now += 60 / bpm / 24
        self.now -= 60 / bpm / 24

    def test_the_first_clock_after_start_is_beat_one(self):
        self.clocks(17)                                                                                      # some send clocks before they play
        self.now += .3
        self.sync.midi_transport("start")
        self.now += .01
        begun = self.now
        self.clocks(24 * 6 + 1, 100)
        beat, where = self.deck.beat(self.now)
        self.assertEqual(where, "MIDI clock")
        number, share = beat.at(self.now + .001)
        self.assertEqual(number, 6)
        self.assertLess(share, .02)
        self.assertAlmostEqual(self.now - begun, 6 * .6, delta=.001)

    def test_stop_ends_the_beat_and_continue_keeps_the_place(self):
        self.sync.midi_transport("start")
        self.clocks(24 * 5 + 1)
        self.sync.midi_transport("stop")
        self.assertEqual(self.deck.beat(self.now), (None, ""))
        self.clocks(48)                                                                                      # clocks that go on while it stands
        self.assertEqual(self.deck.beat(self.now), (None, ""))
        self.sync.midi_transport("songpos", 4 * 33)                                                          # sixteenths: beat 33, the ninth bar
        self.now += 3
        self.sync.midi_transport("continue")
        self.clocks(24 + 1)
        beat, _where = self.deck.beat(self.now)
        self.assertEqual(beat.at(self.now + .001)[0], 34)

    def test_a_program_without_start_is_followed_as_before(self):
        self.clocks(49)
        self.assertEqual(self.deck.beat(self.now)[0].at(self.now + .001)[0], 2)

    def test_the_input_passes_everything_on(self):
        import types
        from midi_input import MidiInput
        from integration_core import CommandQueue
        midi, heard, moved = MidiInput(CommandQueue()), [], []
        midi.event_receiver = lambda source, trigger, values: heard.append(trigger) or True
        midi.transport_receiver = lambda *a: moved.append(a)
        for kind, more in (("note_on", {"note": 60, "velocity": 90}), ("note_on", {"note": 60, "velocity": 0}), ("control_change", {"control": 3, "value": 9}), ("program_change", {"program": 5})):
            midi.accept(types.SimpleNamespace(type=kind, channel=1, **more), 1)
        for kind in ("start", "stop", "continue"):
            midi.accept(types.SimpleNamespace(type=kind), 1)
        midi.accept(types.SimpleNamespace(type="songpos", pos=12), 1)
        self.assertEqual(heard, ["note:2:60", "cc:2:3", "pc:2:5"])
        self.assertEqual(moved, [("start", 0), ("stop", 0), ("continue", 0), ("songpos", 12)])


class OscPart(unittest.TestCase):
    def test_another_program_names_the_part_of_the_service(self):
        from osc_input import decode_command
        text = lambda s: s.encode() + b"\0" * (4 - len(s) % 4)
        self.assertEqual(decode_command(text("/pulse/part/3") + text(",")), ("part", {"number": 3}))
        self.assertEqual(decode_command(text("/pulse/part/next") + text(",")), ("part", {"number": 0}))
        for wrong in ("/pulse/part/x", "/pulse/part/", "/pulse/part/3/4"):
            with self.assertRaises(ValueError):
                decode_command(text(wrong) + text(","))
        self.assertEqual(decode_command(text("/pulse/slide") + text(",ss") + "Größer".encode() + b"\0" * (4 - len("Größer".encode()) % 4) + text("Chorus")),
                         ("slide", {"song": "Größer", "part": "Chorus"}))
        self.assertEqual(decode_command(text("/pulse/slide") + text(",s") + text("")), ("slide", {"song": "", "part": ""}))
        for wrong in (text("/pulse/slide") + text(",ss") + text("A"), text("/pulse/slide") + text(",s") + text("A") + text("B"), text("/pulse/slide") + text(",i") + b"\0\0\0\1"):
            with self.assertRaises(ValueError):
                decode_command(wrong)
        from integration_core import validate_command
        with self.assertRaises(ValueError):
            validate_command("part", {"number": 100})


if __name__ == "__main__":
    unittest.main()
