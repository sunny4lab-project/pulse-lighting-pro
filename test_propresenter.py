"""The ProPresenter link against a pretended ProPresenter on this computer. Its answers have the form of the official description."""
import http.server
import json
import threading
import time
import unittest

import auto_lights
import propresenter_link as pp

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

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Link(unittest.TestCase):
    def setUp(self):
        self.other = Pretended()
        self.addCleanup(self.other.close)
        self.link = pp.ProPresenterLink()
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
        self.assertEqual((auto.offer, auto.origin), (((1, 1), "ProPresenter: First Song · CHORUS"), "slides"))
        auto.dismiss()
        auto.slides("First Song", "Chorus", False, (1, 1))
        self.assertIsNone(auto.offer)
        auto.slides("Second Song", "Verse", True, (1, 1))
        self.assertEqual(auto.offer[0], (1, 2))
        for wrong in ({"words": "", "of": "Song", "scene": (1, 1)}, {"words": "A", "of": "Slide", "scene": (1, 1)}, {"words": "A", "of": "Song"}):
            with self.assertRaises(ValueError):
                auto_lights.check({"links": [wrong]}, {(1, 1): {}}, set())


class OscPart(unittest.TestCase):
    def test_another_program_names_the_part_of_the_service(self):
        from osc_input import decode_command
        text = lambda s: s.encode() + b"\0" * (4 - len(s) % 4)
        self.assertEqual(decode_command(text("/pulse/part/3") + text(",")), ("part", {"number": 3}))
        self.assertEqual(decode_command(text("/pulse/part/next") + text(",")), ("part", {"number": 0}))
        for wrong in ("/pulse/part/x", "/pulse/part/", "/pulse/part/3/4"):
            with self.assertRaises(ValueError):
                decode_command(text(wrong) + text(","))
        from integration_core import validate_command
        with self.assertRaises(ValueError):
            validate_command("part", {"number": 100})


if __name__ == "__main__":
    unittest.main()
