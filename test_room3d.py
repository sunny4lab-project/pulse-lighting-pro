"""The 3D room's line to the show: what it shows, what it may ask, and who may reach it (Phase 8). No output."""
import http.client
import json
import math
import os
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace

import room3d
from effect_layers import EffectEngine
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from show_project import load_front, load_show, save_show

HEAD = {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "Dimmer": 5, "Red": 6, "Green": 7, "Blue": 8, "White": 9, "Zoom": 10}


class Loop:
    """after() without Tk: jobs run when the test says so, in the test's thread."""
    def __init__(self):
        self.jobs = []

    def after(self, _ms, job):
        self.jobs.append(job)
        return job

    def after_cancel(self, job):
        self.jobs = [j for j in self.jobs if j is not job]

    def run(self):
        jobs, self.jobs = self.jobs, []
        for job in jobs:
            job()


def make():
    patch = EnterprisePatch()
    for i in range(4):
        patch.add(Fixture(f"H{i + 1}", 1, 1 + i * 10, 10, dict(HEAD), "Heads" if i < 2 else "Floor"))
    patch.add(Fixture("Front", 1, 100, 1, {"Dimmer": 1}, "Key"))
    patch.blackout = False
    chosen = []
    app = SimpleNamespace(
        r=Loop(), patch=patch, cues={}, faders={}, flashes=set(), group_masters={}, master=SimpleNamespace(get=lambda: 100), effects=EffectEngine(), effect_start=time.monotonic(),
        stage_dims=(14.0, 15.0, 6.0), room_front=(9.0, .9), stage_calibrations={}, stage_targets={"Pulpit": (.5, .75, 2.5)}, movement_limits={}, chosen=chosen, turned={}, allowed=True,
        positions={f"H{i + 1}": (.2 + .2 * i, .1 if i < 2 else .62) for i in range(4)}, mounts={f"H{i + 1}": (5.0, 0.0, "Ceiling") if i < 2 else (1.5, 0.0, "Floor") for i in range(4)},
        show_name=SimpleNamespace(get=lambda: "Test show"), programmer_selected=SimpleNamespace(get=lambda: bool(chosen)))
    app.command_allowed = lambda *_a, **_k: app.allowed
    app.set_selection = lambda names: chosen.__setitem__(slice(None), names)
    app.programmer_targets = lambda: tuple(chosen)

    def turn(values):
        app.turned.update(values)
        for name, (pan, tilt) in values.items():
            patch.levels[name].update(Pan=pan >> 8, PanFine=pan & 255, Tilt=tilt >> 8, TiltFine=tilt & 255)
    app.program_fixture_positions = turn
    return app


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.app = make()
        self.room = room3d.Room(self.app)

    def test_the_scene_in_metres_and_what_is_only_a_guess(self):
        scene = self.room.scene()
        first = scene["lights"][0]
        self.assertEqual((first["p"], first["k"], first["known"]), ([2.8, 1.5, 5.0], "head", True))
        self.assertEqual([l["k"] for l in scene["lights"]], ["head", "head", "beam", "beam", "spot"])
        self.assertFalse(scene["lights"][4]["known"])
        self.assertEqual(scene["targets"], {"Pulpit": [7.0, 11.25, 2.5]})
        self.assertEqual((scene["room"]["edge"], scene["room"]["platform"]), (9.0, .9))

    def test_brightness_colour_and_blackout(self):
        self.app.patch.levels["H1"].update(Dimmer=255, Red=0, Green=0, Blue=128, White=0)
        row = self.room.state()["l"][0]
        self.assertAlmostEqual(row[0], .502, places=2)
        self.assertEqual(row[1:4], [0, 0, 1])
        self.app.patch.blackout = True
        state = self.room.state()
        self.assertTrue(state["dark"])
        self.assertEqual({r[0] for r in state["l"]}, {0})

    def test_the_middle_points_down_from_the_ceiling_and_up_from_the_floor(self):
        rows = self.room.state()["l"]
        self.assertLess(rows[0][6], -.99)
        self.assertGreater(rows[2][6], .99)

    def test_select_add_take_away_and_group(self):
        do, chosen = self.room.do, self.app.chosen
        do({"do": "select", "names": ["H2"]})
        do({"do": "select", "names": ["H1"], "add": True})
        self.assertEqual(chosen, ["H2", "H1"])
        do({"do": "select", "names": ["H2"], "add": True})
        self.assertEqual(chosen, ["H1"])
        do({"do": "group", "group": "Floor"})
        self.assertEqual(chosen, ["H3", "H4"])
        self.assertEqual(self.room.state()["s"], [2, 3])
        do({"do": "select", "names": ["nobody", 7, None]})
        self.assertEqual(chosen, [])

    def test_aim_lands_where_one_clicked(self):
        for name in ("H1", "H3"):
            for at in ([7.0, 11.0, 2.4], [7.0, 7.4, 1.5], [1.0, 14.0, 4.0]):
                self.app.chosen[:] = [name]
                words = self.room.do({"do": "aim", "at": at})
                self.assertIn("1 head turned", words)
                self.assertIn("Estimated", words)
                i = list(self.app.patch.fixtures).index(name)
                (x, y, z), way = self.room.place(name, i, 5)[0], self.room.state()["l"][i][4:7]
                want = [a - b for a, b in zip(at, (x, y, z))]
                far = math.hypot(*want)
                self.assertGreater(sum(a * b / far for a, b in zip(way, want)), .9995, (name, at))

    def test_aim_needs_heads_permission_and_a_real_place(self):
        self.assertIn("Select one", self.room.do({"do": "aim", "at": [1, 1, 1]}))
        self.app.chosen[:] = ["Front"]
        self.assertIn("Select one", self.room.do({"do": "aim", "at": [1, 1, 1]}))
        self.app.chosen[:] = ["H1"]
        for bad in (None, [1, 2], [1, 2, "3"], [1, 2, float("nan")], [1, 2, True]):
            self.assertIn("Click a place", self.room.do({"do": "aim", "at": bad}))
        self.app.allowed = False
        self.assertIn("Sign in", self.room.do({"do": "aim", "at": [1, 1, 1]}))
        self.assertEqual(self.app.turned, {})

    def test_nothing_else_can_be_asked(self):
        before = json.dumps(self.app.patch.levels)
        for ask in ("x", None, [], {}, {"do": "blackout"}, {"do": "output"}, {"do": "cue", "bank": 1}, {"do": "level", "names": ["H1"], "value": 255}):
            self.assertEqual(self.room.do(ask), "")
        self.assertEqual(json.dumps(self.app.patch.levels), before)
        self.assertFalse(self.app.patch.blackout)

    def test_warm_and_cool_white(self):
        channels = {"Emitter Warm white 1": 1, "Emitter Cool white 1": 2}
        warm, share = room3d.colour_of({"Emitter Warm white 1": 255, "Emitter Cool white 1": 0}, channels)
        self.assertEqual((warm[0], share), (1.0, 1.0))
        self.assertLess(warm[2], .6)
        self.assertEqual(room3d.colour_of({"Red": 0}, {"Red": 1}), ((0.0, 0.0, 0.0), 0.0))

    def test_the_show_keeps_where_the_stage_begins(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "room.json")
            save_show(path, self.app.patch, {}, self.app.positions, stage_dimensions=self.app.stage_dims, mounts=self.app.mounts, room_front=(9.0, .9))
            self.assertEqual(load_front(path), (9.0, .9))
            load_show(path)
            save_show(path, self.app.patch, {})
            self.assertEqual(load_front(path), (0.0, 0.0))
            with self.assertRaises(ValueError):
                save_show(path, self.app.patch, {}, room_front=(99, 1))


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.app = make()
        self.server = room3d.open_room(self.app, show=False)
        self.addCleanup(self.server.close)

    def ask(self, method, path, body=None, headers=None, run=False):
        result = []

        def call():
            line = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=4)
            line.request(method, path, body, headers or {})
            answer = line.getresponse()
            result.append((answer.status, answer.read(), dict(answer.getheaders())))
            line.close()
        thread = threading.Thread(target=call)
        thread.start()
        while run and thread.is_alive():
            self.app.r.run()
            time.sleep(.005)
        thread.join(6)
        return result[0]

    def test_the_page_is_whole_and_local(self):
        key = f"/{self.server.key}/"
        for name, words in (("", b"Pulse 3D room"), ("room.js", b"EventSource"), ("three.min.js", b"Three.js")):
            status, body, headers = self.ask("GET", key + name)
            self.assertEqual(status, 200)
            self.assertIn(words, body)
            self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.server.server.server_address[0], "127.0.0.1")

    def test_strangers_are_refused(self):
        key, post = f"/{self.server.key}/", {"Content-Type": "application/json"}
        wanted = json.dumps({"do": "select", "names": ["H1"]})
        self.assertEqual(self.ask("GET", "/")[0], 404)
        self.assertEqual(self.ask("GET", "/wrong/")[0], 404)
        self.assertEqual(self.ask("GET", key + "../room3d.py")[0], 404)
        self.assertEqual(self.ask("GET", key, headers={"Host": "evil.example"})[0], 404)
        self.assertEqual(self.ask("POST", key + "ask", wanted, {**post, "Origin": "https://evil.example"})[0], 404)
        self.assertEqual(self.ask("POST", "/wrong/ask", wanted, post)[0], 404)
        self.assertEqual(self.ask("POST", key + "ask", wanted, {"Content-Type": "text/plain"})[0], 400)
        self.assertEqual(self.ask("POST", key + "ask", "{", post)[0], 400)
        self.assertEqual(self.ask("POST", key + "ask", b"1" * (room3d.LARGEST_ASK + 1), post)[0], 400)
        self.app.r.run()
        self.assertEqual(self.app.chosen, [])

    def test_a_request_is_done_in_the_consoles_thread(self):
        seen = []
        self.app.set_selection = lambda names: seen.append((names, threading.current_thread()))
        status, body, _h = self.ask("POST", f"/{self.server.key}/ask", json.dumps({"do": "select", "names": ["H1"]}), {"Content-Type": "application/json"}, run=True)
        self.assertEqual((status, json.loads(body)), (200, {"say": ""}))
        self.assertEqual(seen, [(["H1"], threading.current_thread())])

    def test_states_arrive_and_nothing_is_worked_out_while_nobody_looks(self):
        for _ in range(5):
            self.app.r.run()
        self.assertEqual(self.server.number, 0)
        line = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=4)
        line.request("GET", f"/{self.server.key}/live")
        end = time.monotonic() + 3
        while not self.server.viewers and time.monotonic() < end:
            time.sleep(.01)
        for _ in range(4):
            self.app.r.run()
            time.sleep(.02)
        text = line.getresponse().read1(200000).decode()
        self.assertIn("event: scene", text)
        self.assertIn('"dark":false', text)
        line.close()
        self.server.close()
        self.assertEqual(self.app.r.jobs, [])


if __name__ == "__main__":
    unittest.main()
