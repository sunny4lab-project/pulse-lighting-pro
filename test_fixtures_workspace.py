"""Fixtures workspace (Figma 48:906): rename, profile-aware controls and position presets.

The console tests drive a real EnterpriseConsole on the shared patch (simulated; no output)."""
import math
import json
import os
import time
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

try:
    import tkinter as tk
    import ui_kit
    from tkinter import ttk
except ImportError:  # pragma: no cover
    tk = None

from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from programmer import ProgrammerHistory
import position_presets
from position_presets import AimError, aim
from virtual_beams import aim_angles

SPOT = {"Dimmer": 1, "Pan": 2, "PanFine": 3, "Tilt": 4, "TiltFine": 5, "Red": 6, "Green": 7, "Blue": 8,
        "Zoom": 9, "Focus": 10, "Gobo": 11, "Prism": 12, "Frost": 13, "Iris": 14, "Shutter": 15}
PAR = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}


def direction(pan, tilt, yaw, calibration):
    levels = {"Pan": pan >> 8, "PanFine": pan & 255, "Tilt": tilt >> 8, "TiltFine": tilt & 255}
    heading, pitch = aim_angles(levels, None, yaw, calibration)
    return (math.sin(heading) * math.cos(pitch), math.cos(heading) * math.cos(pitch), math.sin(pitch))


def unit(vector):
    length = math.hypot(*vector)
    return tuple(v / length for v in vector)


class AimTests(unittest.TestCase):
    """The preset aim is the exact inverse of the Visualizer geometry."""

    def check(self, origin, yaw, calibration, target, **kwargs):
        pan, tilt = aim(origin, yaw, calibration, target, **kwargs)
        got = direction(pan, tilt, yaw, calibration)
        want = unit(tuple(t - o for t, o in zip(target, origin)))
        self.assertLess(max(abs(a - b) for a, b in zip(got, want)), 2e-3, (pan, tilt, got, want))
        return pan, tilt

    def test_orientations_and_calibrations(self):
        target = (6.0, 4.0, 0.0)
        for origin in ((2.0, 1.0, 4.5), (10.0, 7.0, 4.5), (6.0, 0.5, 0.3)):
            for yaw in (0, 90, 180, 270):
                for calibration in ((-270, 270, -135, 135), (-180, 180, -90, 90), (0, 540, 135, -135)):
                    with self.subTest(origin=origin, yaw=yaw, calibration=calibration):
                        self.check(origin, yaw, calibration, target)

    def test_limits_choose_the_other_solution_or_refuse(self):
        calibration, origin, target = (-270, 270, -135, 135), (2.0, 1.0, 4.5), (3.0, 2.0, 0.0)
        free = aim(origin, 0, calibration, target)
        # A steep aim is reachable two ways (heading + 180°, tilt mirrored); forbid one, the other is used.
        other_side = {"Pan": (0, free[0] - 2000) if free[0] > 32767 else (free[0] + 2000, 65535),
                      "Tilt": (0, 65535)}
        bounded = self.check(origin, 0, calibration, target, limits=other_side)
        self.assertNotEqual(bounded, free)
        with self.assertRaisesRegex(AimError, "movement limits"):
            aim(origin, 0, calibration, target, limits={"Pan": (0, 10), "Tilt": (0, 10)})

    def test_unreachable_target(self):
        with self.assertRaisesRegex(AimError, "calibration"):
            aim((6, 4, 4.5), 0, (-10, 10, 0, 10), (6, 4, 0))        # straight down, tilt only goes up


class RenameTests(unittest.TestCase):
    """fixture_rename on a console-shaped object (no Tk)."""

    def make(self):
        patch = EnterprisePatch()
        patch.add(Fixture("Spot 1", 1, 1, 15, dict(SPOT), "Key"))
        patch.add(Fixture("Spot 2", 1, 16, 15, dict(SPOT), "Key"))
        patch.add(Fixture("Par", 1, 31, 4, dict(PAR), "Front"))
        patch.levels["Spot 1"]["Dimmer"] = 200
        patch.rdm_fixtures = {"Spot 1": {"uid": 1, "manufacturer_id": 1, "model_id": 1, "personality": 1,
                                         "profile": {}, "confirmed": None}}
        patch.simulation_only = False
        patch.dynamic_cues = {(1, 2): {"kind": "curve", "targets": {"Spot 1": [.1, .2], "Spot 2": [.3, .4]}}}
        history = ProgrammerHistory()
        history.record(({"Spot 1": {"Dimmer": 1}}, {}), ({"Spot 1": {"Dimmer": 2}}, {}))
        app = SimpleNamespace(
            patch=patch, cues={(1, 0): {"Spot 1": {"Dimmer": 255}, "Par": {"Dimmer": 9}}},
            palettes={"Color": {"Amber": {"Spot 1": {"Red": 255}}}}, positions={"Spot 1": (.2, .3)},
            mounts={"Spot 1": (4.0, 90.0, "Truss")}, stage_calibrations={"Spot 1": (-270, 270, -135, 135)},
            stage_optics={}, movement_limits={"Spot 1": {"Tilt": (100, 60000)}},
            reviewed_ranges={"Spot 1": {"Tilt": [8192, 57343]}}, group_selection={"Spot 1", "Par"},
            inspected_fixture="Spot 1", history=history, transition=None, stage_markers={"Spot 1": 3},
            physical_session_active=lambda: False)
        return app

    def test_every_reference_follows_the_new_name(self):
        from fixture_rename import rename_fixture
        app = self.make()
        order = list(app.patch.fixtures)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "installation.json"
            import installation_store
            installation_store.remember({"fixtures": [{"entry": {"name": "Spot 1"}}, {"entry": {"name": "Par"}}],
                                         "routes": {}}, path)
            self.assertEqual(rename_fixture(app, "Spot 1", "  Key  Left  ", installation_path=path), "Key Left")
            stored = installation_store.load_remembered(path)
        self.assertEqual([f["entry"]["name"] for f in stored["fixtures"]], ["Key Left", "Par"])
        self.assertEqual(list(app.patch.fixtures), ["Key Left", *order[1:]])         # show order kept
        self.assertEqual(app.patch.fixtures["Key Left"].name, "Key Left")
        self.assertEqual(app.patch.levels["Key Left"]["Dimmer"], 200)
        self.assertIn("Key Left", app.patch.rdm_fixtures)
        self.assertEqual(list(app.patch.dynamic_cues[1, 2]["targets"]), ["Key Left", "Spot 2"])
        self.assertEqual(app.cues[1, 0], {"Key Left": {"Dimmer": 255}, "Par": {"Dimmer": 9}})
        self.assertEqual(app.palettes["Color"]["Amber"], {"Key Left": {"Red": 255}})
        for attribute in ("positions", "mounts", "stage_calibrations", "movement_limits", "reviewed_ranges"):
            self.assertEqual(list(getattr(app, attribute)), ["Key Left"], attribute)
        self.assertEqual(app.group_selection, {"Key Left", "Par"})
        self.assertEqual(app.inspected_fixture, "Key Left")
        self.assertEqual(app.history.undo_stack[0][0], {"Key Left": {"Dimmer": 1}})
        self.assertEqual(app.stage_markers, {})

    def test_duplicates_and_blocked_states_change_nothing(self):
        from fixture_rename import rename_fixture
        for new, message in (("spot 2", "already called Spot 2"), ("", "1–60"), ("x" * 61, "1–60")):
            app = self.make()
            with self.subTest(new=new), self.assertRaisesRegex(ValueError, message):
                rename_fixture(app, "Spot 1", new, installation_path=False)
            self.assertIn("Spot 1", app.patch.fixtures)
        for setup, message in ((lambda a: setattr(a, "physical_session_active", lambda: True), "Disarm"),
                               (lambda a: setattr(a.patch, "blackout", False), "BLACKOUT"),
                               (lambda a: setattr(a, "transition", object()), "fade")):
            app = self.make()
            setup(app)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                rename_fixture(app, "Spot 1", "Other", installation_path=False)
            self.assertIn("Spot 1", app.patch.fixtures)
            self.assertIn("Spot 1", app.cues[1, 0])

    def test_failure_to_store_the_review_leaves_the_show_unchanged(self):
        from fixture_rename import rename_fixture
        app = self.make()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "installation.json"
            import installation_store
            installation_store.remember({"fixtures": [{"entry": {"name": "Spot 1"}}], "routes": {}}, path)
            with mock.patch("installation_store.remember", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    rename_fixture(app, "Spot 1", "Key Left", installation_path=path)
        self.assertEqual(list(app.patch.fixtures), ["Spot 1", "Spot 2", "Par"])
        self.assertIn("Spot 1", app.cues[1, 0])
        self.assertIn("Spot 1", app.positions)


class TargetStorageTests(unittest.TestCase):
    def test_targets_round_trip_and_damaged_targets_do_not_block_opening(self):
        from show_project import load_show, save_show
        patch = EnterprisePatch()
        patch.add(Fixture("Spot 1", 1, 1, 15, dict(SPOT), "Key"))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "show.json")
            save_show(path, patch, {}, stage_targets={"Pulpit": (.5, .2, 1.2)})
            self.assertEqual(load_show(path, include_stage_targets=True)[-1], {"Pulpit": (.5, .2, 1.2)})
            self.assertEqual(len(load_show(path)), 2)                           # older callers unchanged
            import json
            data = json.loads(Path(path).read_text())
            data["stage"]["targets"] = {"Pulpit": [3, 0, 0]}
            Path(path).write_text(json.dumps(data))
            self.assertEqual(load_show(path, include_stage_targets=True)[-1], {})
        with self.assertRaises(ValueError):
            position_presets.validate_targets({"Pulpit": (.5, .5, 99)}, (12, 8, 5))


@unittest.skipIf(tk is None, "Tk not available")
class ConsoleTests(unittest.TestCase):
    """Real EnterpriseConsole, Fixtures workspace: patch edits, controls and presets."""

    PROBE = (
        "import faulthandler, os, sys, tkinter as tk\n"
        "faulthandler.dump_traceback_later(60, exit=True)\n"
        "sys.path.insert(0, os.getcwd())\n"
        "root = tk.Tk(); root.withdraw()\n"
        "from enterprise_console import EnterpriseConsole\n"
        "app = EnterpriseConsole(root); root.update(); app.quit()\n"
        "print('console started')\n")

    @classmethod
    def setUpClass(cls):
        if sys.platform == "darwin" and os.environ.get("CI"):
            # macOS CI runners stalled for six hours here. Run a bounded diagnostic in a child
            # process (output to a file, so a lingering grandchild cannot hold a pipe open), print
            # what it reports, and leave these console tests to the Linux and Windows runs.
            import subprocess
            import time
            with tempfile.TemporaryDirectory() as folder:
                log = os.path.join(folder, "probe.log")
                with open(log, "w") as handle:
                    child = subprocess.Popen([sys.executable, "-X", "faulthandler", "-c", cls.PROBE],
                                             stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                             cwd=os.path.dirname(os.path.abspath(__file__)),
                                             env=dict(os.environ, XDG_CONFIG_HOME=folder))
                    deadline = time.monotonic() + 75
                    while child.poll() is None and time.monotonic() < deadline:
                        time.sleep(.5)
                    if child.poll() is None:
                        child.kill()
                with open(log, errors="replace") as handle:
                    detail = handle.read()[-4000:]
            print(f"macOS console probe (exit {child.returncode}):\n{detail}", file=sys.stderr)
            raise unittest.SkipTest("Console tests run on Linux and Windows; macOS runners stall (probe above)")
        cls.config = tempfile.TemporaryDirectory()
        cls.environment = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cls.config.name,
                                                       "LOCALAPPDATA": cls.config.name})
        cls.environment.start()
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            cls.environment.stop()
            raise unittest.SkipTest(f"No display: {exc}")
        cls.root.withdraw()
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.app.quit()
        except Exception:
            pass
        try:
            cls.root.destroy()
        except tk.TclError:
            pass
        cls.environment.stop()
        cls.config.cleanup()

    def setUp(self):
        app = self.app
        app.patch = EnterprisePatch()
        for name, universe, address, channels, group in (
                ("Spot 1", 1, 1, SPOT, "Key"), ("Spot 2", 1, 16, SPOT, "Key"), ("Par", 1, 31, PAR, "Front")):
            app.patch.add(Fixture(name, universe, address, len(channels), dict(channels), group))
        app.cues, app.palettes, app.positions, app.mounts = {}, {}, {}, {}
        app.stage_calibrations, app.stage_optics, app.stage_targets, app.stage_layers = {}, {}, {}, {}
        app.movement_limits, app.reviewed_ranges = {}, None
        app.history = ProgrammerHistory()
        app.transition = None
        app.patch.blackout = True
        app.refresh_table()
        app.select_workspace("Fixtures", "Fixtures")
        self.root.update()
        self.ui = next(widget.fixture_console for widget in self.walk(self.root) if hasattr(widget, "fixture_console"))
        self.select("Spot 1")

    def walk(self, widget):
        yield widget
        for child in widget.winfo_children():
            yield from self.walk(child)

    def select(self, *names):
        self.app.selection_order = list(names)
        self.app.group_selection = set(names)
        self.app.programmer_selected.set(bool(names))
        self.app.refresh_table()
        self.root.update()

    # -- step 1: rename --------------------------------------------------------------------------
    def test_rename_survives_save_reopen_and_cue_recall(self):
        app, ui = self.app, self.ui
        app.patch.levels["Spot 1"]["Dimmer"] = 180
        app.store(0)
        app.palettes = {"Color": {"Amber": {"Spot 1": {"Red": 255}}}}
        app.positions["Spot 1"] = (.25, .4)
        app.mounts["Spot 1"] = (4.5, 30.0, "Truss")
        app.stage_calibrations["Spot 1"] = (-270.0, 270.0, -135.0, 135.0)
        ui["fields"]["Name"].set("Key Light L1")
        ui["fields"]["Address"].set("40")
        with mock.patch("fixture_console.messagebox.showerror") as error:
            ui["apply"].invoke()
        error.assert_not_called()
        self.assertNotIn("Spot 1", app.patch.fixtures)
        self.assertEqual(app.patch.fixtures["Key Light L1"].address, 40)
        self.assertEqual(app.programmer_targets(), ("Key Light L1",))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "renamed.json")
            app.write_project(path)
            app.patch.levels["Key Light L1"]["Dimmer"] = 0
            with mock.patch("enterprise_console.messagebox.askyesno", return_value=True):
                app.restore_project(path, recovery=False)
        self.assertEqual(app.patch.fixtures["Key Light L1"].address, 40)
        self.assertEqual(app.positions["Key Light L1"], (.25, .4))
        self.assertEqual(app.mounts["Key Light L1"], (4.5, 30.0, "Truss"))
        self.assertEqual(app.stage_calibrations["Key Light L1"], (-270.0, 270.0, -135.0, 135.0))
        self.assertEqual(app.palettes["Color"]["Amber"], {"Key Light L1": {"Red": 255}})
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.go(0)
        app.advance_transition()
        self.assertEqual(app.patch.levels["Key Light L1"]["Dimmer"], 180)

    def test_rename_rejects_duplicates_and_needs_blackout_and_disarmed_output(self):
        app, ui = self.app, self.ui
        ui["fields"]["Name"].set("spot 2")
        with mock.patch("fixture_console.messagebox.showerror") as error:
            ui["apply"].invoke()
        self.assertIn("already called Spot 2", error.call_args[0][1])
        self.assertIn("Spot 1", app.patch.fixtures)
        ui["fields"]["Name"].set("New")
        app.patch.blackout = False
        with mock.patch("fixture_console.messagebox.showerror") as error:
            ui["apply"].invoke()
        self.assertIn("BLACKOUT", error.call_args[0][1])
        self.assertIn("Spot 1", app.patch.fixtures)
        app.patch.blackout = True
        app.installation_active = True
        try:
            with mock.patch("enterprise_console.messagebox.showerror") as locked:
                ui["apply"].invoke()
            locked.assert_called()                                   # command_allowed("patch") refuses
            self.assertIn("Spot 1", app.patch.fixtures)
        finally:
            app.installation_active = False
        self.assertTrue(app.patch.blackout)

    # -- step 2: controls --------------------------------------------------------------------------
    def test_controls_follow_the_selection_and_write_the_shared_patch(self):
        app, controls = self.app, self.ui["controls"]
        self.assertFalse(controls.cards["Beam"].enabled)            # no fixture patches "Beam"
        self.assertTrue(controls.cards["Gobo"].enabled and controls.cards["Pan"].enabled)
        fader = controls.fader
        fader.event_generate("<Button-1>", x=20, y=8)
        fader.event_generate("<ButtonRelease-1>", x=20, y=8)
        self.assertEqual(app.patch.levels["Spot 1"]["Dimmer"], 255)
        self.assertEqual(app.patch.levels["Spot 2"]["Dimmer"], 0)
        pad = controls.pad
        pad.event_generate("<Button-1>", x=8, y=pad.winfo_height() - 8)
        pad.event_generate("<ButtonRelease-1>", x=8, y=pad.winfo_height() - 8)
        self.assertEqual((app.patch.levels["Spot 1"]["Pan"], app.patch.levels["Spot 1"]["Tilt"]), (0, 0))
        half = controls.wheel_size // 2
        controls.wheel.event_generate("<Button-1>", x=half + half - 2, y=half)    # hue 0 at full saturation
        self.assertEqual([app.patch.levels["Spot 1"][c] for c in ("Red", "Green", "Blue")][0], 255)
        self.assertLess(app.patch.levels["Spot 1"]["Blue"], 40)
        zoom = controls.cards["Zoom"]
        zoom.variable.set(200)
        zoom.commit()
        self.assertEqual(app.patch.levels["Spot 1"]["Zoom"], 200)

        self.select("Spot 1", "Spot 2", "Par")                        # mixed selection
        self.assertTrue(controls.cards["Pan"].enabled)
        controls.cards["Focus"].variable.set(100)
        controls.cards["Focus"].commit()
        self.assertEqual([app.patch.levels[n].get("Focus") for n in ("Spot 1", "Spot 2", "Par")], [100, 100, None])
        controls.fader_pending = 128
        controls.fader_commit()
        self.assertEqual({app.patch.levels[n]["Dimmer"] for n in ("Spot 1", "Spot 2", "Par")}, {128})

        self.select("Par")                                            # colour only
        for attribute in ("Pan", "Gobo", "Zoom", "Prism", "Shutter"):
            self.assertFalse(controls.cards[attribute].enabled, attribute)
        self.assertTrue(controls.cards["Red"].enabled and controls.cards["Dimmer"].enabled)
        controls.program(controls.rgb("#3d6ef0"))
        self.assertEqual(app.patch.levels["Par"]["Blue"], 0xf0)

    def test_documented_gobo_slots_become_buttons(self):
        app, controls = self.app, self.ui["controls"]
        app.stage_optics["Spot 1"] = {"Gobo": [[0, 9, 0], [10, 19, 1], [20, 29, 2]]}
        self.select("Spot 1")
        slots = [w for w in controls.gobo_slots.winfo_children() if hasattr(w, "range")]
        self.assertEqual(len(slots), 3)
        slots[2].invoke()
        self.assertEqual(app.patch.levels["Spot 1"]["Gobo"], 20)

    # -- frame items: IDs, paging, export, stage layer, macros, advanced, test/identify/reset -----
    def test_inventory_ids_paging_and_export(self):
        app, ui = self.app, self.ui
        table = ui["table"]
        self.assertEqual([table.item(i, "text") for i in table.get_children()][:3], ["MH-001", "MH-002", "WASH-001"])
        ui["paging"]["size"] = 2
        ui["turn"](0)
        self.assertEqual(len(table.get_children()), 2)
        ui["turn"](1)
        self.assertEqual(table.get_children(), ("Par",))
        ui["turn"](-1)
        with tempfile.TemporaryDirectory() as folder:
            path = ui["export"](os.path.join(folder, "inventory.csv"))
            import csv
            with open(path, encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
        self.assertEqual(rows[0][:3], ["Fixture ID", "Name", "Type / model"])
        self.assertEqual([row[1] for row in rows[1:]], ["Spot 1", "Spot 2", "Par"])     # every page
        self.assertEqual(rows[1][7], "Main stage")

    def test_stage_layer_is_saved_and_follows_a_rename(self):
        app, ui = self.app, self.ui
        ui["fields"]["Layer"].set("Choir loft")
        ui["fields"]["Name"].set("Key L")
        with mock.patch("fixture_console.messagebox.showerror") as error:
            ui["apply"].invoke()
        error.assert_not_called()
        self.assertEqual(app.stage_layers, {"Key L": "Choir loft"})
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "layers.json")
            app.write_project(path)
            app.stage_layers = {}
            with mock.patch("enterprise_console.messagebox.askyesno", return_value=True):
                app.restore_project(path, recovery=False)
        self.assertEqual(app.stage_layers, {"Key L": "Choir loft"})

    def test_macros_and_held_channels(self):
        app, controls = self.app, self.ui["controls"]
        controls.show_tab("Macros")
        held = [controls.held.item(i, "text") for i in controls.held.get_children()]
        self.assertEqual(held, ["Frost", "Iris"])            # reviewed-capable attributes are not listed
        self.select("Par")
        self.assertEqual(str(controls.macro_buttons["Home position"].cget("state")), "disabled")
        controls.macro_buttons["Open white"].invoke()
        self.assertEqual([app.patch.levels["Par"][c] for c in ("Dimmer", "Red", "Green", "Blue")], [255] * 4)
        controls.show_tab("Control")

    def test_advanced_sets_mounting_and_calibration_for_the_selection(self):
        app, controls = self.app, self.ui["controls"]
        app.stage_dims = (12.0, 8.0, 5.0)
        self.select("Spot 1", "Par")
        controls.show_tab("Advanced")
        for key, value in (("height", "4.5"), ("yaw", "90"), ("kind", "Truss"), ("pan_start", "-270"),
                           ("pan_end", "270"), ("tilt_start", "-135"), ("tilt_end", "135")):
            controls.advanced[key].set(value)
        controls.advanced_apply.invoke()
        self.assertEqual(app.mounts["Spot 1"], (4.5, 90.0, "Truss"))
        self.assertEqual(app.mounts["Par"], (4.5, 90.0, "Truss"))
        self.assertEqual(app.stage_calibrations, {"Spot 1": (-270.0, 270.0, -135.0, 135.0)})
        controls.advanced["height"].set("99")
        controls.advanced_apply.invoke()
        self.assertIn("Invalid mounting", controls.advanced_status.cget("text"))
        controls.show_tab("Control")

    def test_test_identify_restore_levels_and_reset_is_undoable(self):
        app, ui = self.app, self.ui
        app.patch.levels["Spot 1"].update(Dimmer=40, Red=10, Pan=100)
        ui["flash"]([{"Dimmer": 255, "Red": 255}, {"Dimmer": 0}], 1)
        self.assertEqual(app.patch.levels["Spot 1"]["Red"], 255)
        for _ in range(50):
            self.root.update()
            if ui["flashing"]["job"] is None:
                break
            __import__("time").sleep(.01)
        self.assertEqual((app.patch.levels["Spot 1"]["Dimmer"], app.patch.levels["Spot 1"]["Red"]), (40, 10))
        self.assertEqual(app.patch.levels["Spot 1"]["Pan"], 100)                    # never moves
        ui["reset"]()
        self.assertEqual(app.patch.levels["Spot 1"]["Dimmer"], 0)
        self.assertEqual((app.patch.levels["Spot 1"]["Pan"], app.patch.levels["Spot 1"]["PanFine"]), (128, 0))
        app.restore_programmer(app.history.undo(app.programmer_state()))       # the Programmer's Undo
        self.assertEqual(app.patch.levels["Spot 1"]["Dimmer"], 40)

    # -- step 3: presets ---------------------------------------------------------------------------
    def set_up_stage(self):
        app = self.app
        app.stage_dims = (12.0, 8.0, 5.0)
        app.positions.update({"Spot 1": (.2, .1), "Spot 2": (.8, .1), "Par": (.5, .1)})
        app.mounts.update({"Spot 1": (4.5, 0.0, "Truss"), "Spot 2": (4.5, 180.0, "Truss")})      # facing opposite
        app.stage_calibrations.update({"Spot 1": (-270.0, 270.0, -135.0, 135.0),
                                       "Spot 2": (0.0, 540.0, 120.0, -120.0)})                 # other limits
        app.stage_targets.update({"Center": (.5, .5, 0.0), "Stage Left": (.25, .5, 0.0),
                                  "Stage Right": (.75, .5, 0.0), "Pulpit": (.5, .3, 1.2)})

    def aimed_at(self, name, target):
        app = self.app
        levels = app.patch.levels[name]
        pan, tilt = levels["Pan"] * 256 + levels["PanFine"], levels["Tilt"] * 256 + levels["TiltFine"]
        W, D, _ = app.stage_dims
        x, y = app.positions[name]
        height, yaw, _ = app.mounts[name]
        got = direction(pan, tilt, yaw, app.stage_calibrations[name])
        want = unit((target[0] * W - x * W, target[1] * D - y * D, target[2] - height))
        return max(abs(a - b) for a, b in zip(got, want)) < 3e-3

    def test_presets_aim_fixtures_with_different_orientations_and_limits(self):
        app, ui = self.app, self.ui
        self.set_up_stage()
        self.select("Spot 1", "Spot 2", "Par")
        self.assertEqual(ui["tiles"]["Pulpit"].state[0], "ready")
        self.assertEqual(ui["tiles"]["Band"].state, ("setup", "Needs the Band target"))
        ui["recall"]("Pulpit")
        self.assertTrue(self.aimed_at("Spot 1", app.stage_targets["Pulpit"]))
        self.assertTrue(self.aimed_at("Spot 2", app.stage_targets["Pulpit"]))
        self.assertIn("Par has no pan/tilt", ui["preset_status"].cget("text"))
        app.history.undo_stack.clear()
        ui["recall"]("Fan Out")
        left, right = app.stage_targets["Stage Left"], app.stage_targets["Stage Right"]
        self.assertTrue(self.aimed_at("Spot 1", left) and self.aimed_at("Spot 2", right))
        ui["recall"]("Cross Left")
        center = app.stage_targets["Center"]
        self.assertTrue(self.aimed_at("Spot 1", center) and self.aimed_at("Spot 2", left))
        self.assertEqual(len(app.history.undo_stack), 2)                # each recall is one undo step

    def test_two_differently_mounted_fixtures_hit_the_target_inside_their_limits(self):
        app, ui = self.app, self.ui
        self.set_up_stage()
        target = app.stage_targets["Pulpit"]
        free = position_presets.plan(app, "Pulpit", ["Spot 2"])[0]["Spot 2"]
        # Limit Spot 2 to the half of its pan range that does not hold its nearest solution.
        app.movement_limits["Spot 2"] = {"Pan": (0, free[0] - 1000) if free[0] > 32767 else (free[0] + 1000, 65535)}
        self.select("Spot 1", "Spot 2")
        ui["tiles"]["Pulpit"].invoke()
        for name in ("Spot 1", "Spot 2"):
            levels = app.patch.levels[name]
            pan, tilt = levels["Pan"] * 256 + levels["PanFine"], levels["Tilt"] * 256 + levels["TiltFine"]
            limits = position_presets.limits_for(app, name)
            self.assertTrue(limits["Pan"][0] <= pan <= limits["Pan"][1], name)
            self.assertTrue(limits["Tilt"][0] <= tilt <= limits["Tilt"][1], name)
            self.assertTrue(self.aimed_at(name, target), name)
        self.assertNotEqual(app.mounts["Spot 1"][1], app.mounts["Spot 2"][1])

    def test_presets_without_setup_are_disabled(self):
        app, ui = self.app, self.ui
        self.set_up_stage()
        self.select("Spot 1")
        before = dict(app.patch.levels["Spot 1"])
        tile = ui["tiles"]["Audience"]
        self.assertEqual(tile.state[0], "setup")
        self.assertEqual(tile.cget("cursor"), "arrow")
        tile.invoke()
        self.assertEqual(app.patch.levels["Spot 1"], before)
        self.assertIn("Audience is disabled: Needs the Audience target", ui["preset_status"].cget("text"))
        self.select("Par")
        self.assertTrue(all(t.state[0] == "setup" for t in ui["tiles"].values()))   # no pan/tilt selected

    # -- step 3: generated DMX over the loopback Art-Net route ---------------------------------
    def test_control_edits_reach_reviewed_dmx_slots_over_loopback(self):
        import socket
        from installation_output import Installation, InstallationOutput
        app, controls = self.app, self.ui["controls"]
        app.patch.simulation_only = False
        records = []
        for name, fixture in app.patch.fixtures.items():
            transmit = [a for a in ("Dimmer", "Pan", "Tilt", "Red", "Green", "Blue", "Zoom") if a in fixture.channels]
            records.append({"entry": {"name": name, "universe": 1, "address": fixture.address, "group": fixture.group,
                                      "profile": {"model": "Test head", "manufacturer": "Bench fixture",
                                                  "footprint": fixture.footprint, "channels": dict(fixture.channels)},
                                      "safe_slots": [0] * fixture.footprint,
                                      "movement_limits": {a: [0, 65535] for a in ("Pan", "Tilt") if a in transmit},
                                      "channel_limits": {"Shutter": [0, 255]} if "Shutter" in fixture.channels
                                      else {}},
                            "chart": "test chart",
                            "ranges": {a: [0, 65535] if a in ("Pan", "Tilt") else [0, 255] for a in transmit}})
        plan = Installation(app.patch, {"fixtures": records, "routes": {"1": {"protocol": "Art-Net",
                                                                              "host": "127.0.0.1"}}})
        # Single fixture, then a mixed selection, all through the Fixtures controls.
        self.select("Spot 1")
        controls.program({"Pan": 40000, "Tilt": 20000, "Gobo": 77})
        controls.cards["Zoom"].variable.set(90)
        controls.cards["Zoom"].commit()
        self.select("Spot 1", "Spot 2", "Par")
        controls.fader_pending = 200
        controls.fader_commit()
        controls.program(controls.rgb("#f05561"))
        app.patch.blackout = False
        import mock_ports
        mock_ports.hold(self)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            receiver.bind(("127.0.0.1", 6454))
            receiver.settimeout(1)
            output = InstallationOutput(plan)
            output.arm(confirm_simulated=True)
            try:
                output.release_blackout(confirm_simulated=True)
                output.submit(plan.snapshot(app))
                expected = {1: 200, 2: 40000 >> 8, 3: 40000 & 255, 4: 20000 >> 8, 5: 20000 & 255,
                            6: 0xf0, 7: 0x55, 8: 0x61, 9: 90, 11: 0,           # Gobo is not reviewed: safe 0
                            16: 200, 21: 0xf0, 31: 200, 32: 0xf0, 33: 0x55, 34: 0x61}
                for _ in range(12):
                    frame = receiver.recv(1024)[-512:]
                    if all(frame[slot - 1] == value for slot, value in expected.items()):
                        break
                else:
                    self.fail(f"Loopback frame did not carry the programmed values: {list(frame[:34])}")
            finally:
                output.close()
                app.patch.blackout = True
                app.patch.simulation_only = False

    def test_presets_respect_limits_and_report_missing_setup(self):
        app, ui = self.app, self.ui
        self.set_up_stage()
        del app.stage_calibrations["Spot 2"]
        app.reviewed_ranges = {"Spot 1": {"Pan": [0, 100], "Tilt": [0, 100]}}
        before = dict(app.patch.levels["Spot 1"])
        self.select("Spot 1", "Spot 2")
        ui["recall"]("Center")
        text = ui["preset_status"].cget("text")
        self.assertIn("Spot 1 would leave its movement limits", text)
        self.assertIn("Spot 2 needs pan/tilt calibration", text)
        self.assertEqual(app.patch.levels["Spot 1"], before)
        app.reviewed_ranges = None
        app.stage_targets.pop("Band", None)
        ui["recall"]("Band")
        self.assertIn("Set the Band stage target first", ui["preset_status"].cget("text"))

    def test_add_target_dialog_stores_metres_as_plan_fractions(self):
        app, ui = self.app, self.ui
        app.stage_dims = (12.0, 8.0, 5.0)
        with mock.patch("fixture_console.simpledialog.askstring", side_effect=["Band", "6, 6, 1.5"]):
            ui["edit_target"]()
        self.assertEqual(app.stage_targets["Band"], (.5, .75, 1.5))
        with mock.patch("fixture_console.simpledialog.askstring", side_effect=["Band", ""]):
            ui["edit_target"]()
        self.assertNotIn("Band", app.stage_targets)


    def test_profile_library_browses_imports_lightkey_and_saves(self):
        """Fixtures > Profile library: no RDM fixture needed; a Lightkey project imports and can be kept."""
        from test_lightkey_import import rig_archive
        folder = Path(self.config.name)
        project = folder / "rig.lightkeyproj"
        project.write_bytes(rig_archive().dump())
        self.ui["library_button"].invoke()
        dialog = self.app.profile_library_dialog
        try:
            self.root.update()
            self.assertEqual(dialog.title(), "Fixture profile library")
            self.assertNotIn("Use for all identical fixtures", dialog.buttons)
            with mock.patch("profile_dialogs.filedialog.askopenfilename", return_value=str(project)):
                dialog.buttons["Import file (OFL · GDTF · QLC+ · Lightkey)…"].invoke()
            self.assertIn("Imported", dialog.status.cget("text"))
            first = dialog.state["shown"][dialog.tree.get_children()[0]]
            self.assertEqual(first.origin, "file")        # imported modes are listed first
            imported = dialog.state["shown"][dialog.tree.selection()[0]]
            self.assertEqual(imported.origin, "file")
            saved = folder / "profiles"
            with mock.patch("profile_library.user_directory", return_value=saved):
                dialog.buttons["Save to your profiles"].invoke()
            self.assertIn("Saved", dialog.status.cget("text"))
            self.assertEqual(len(list(saved.glob("*.json"))), 1)
        finally:
            dialog.destroy()

    def test_short_window_tightens_spacing_and_keeps_every_control(self):
        set_compact, controls = self.ui["set_compact"], self.ui["controls"]
        try:
            set_compact(True)
            self.assertTrue(self.ui["density"]["compact"])
            self.assertTrue(controls.compact)
            self.assertEqual(int(self.ui["apply"].grid_info()["columnspan"]), 1)
            self.assertTrue(all(card.winfo_manager() for card in controls.cards.values()))
            set_compact(False)          # no update: the window's own height fitting may re-tighten
            self.assertFalse(controls.compact)
            self.assertEqual(int(self.ui["apply"].grid_info()["columnspan"]), 2)
        finally:
            set_compact(False)

    def test_escape_is_an_emergency_blackout_in_every_window(self):
        self.app.patch.blackout = False
        stopped = []
        self.app.installation_stop = lambda: stopped.append(True)
        try:
            dialog = tk.Toplevel(self.root)
            dialog.focus_force()
            self.root.update()
            dialog.event_generate("<Escape>")
            self.root.update()
            self.assertTrue(self.app.patch.blackout)
            self.assertEqual(stopped, [True])
        finally:
            self.app.installation_stop = None
            dialog.destroy()

    def _escape_from(self, widget):
        """Deliver Esc the way a key press arrives: to whichever widget has keyboard focus."""
        self.app.patch.blackout = False
        self.root.deiconify()
        self.root.update()
        widget.focus_force()
        self.root.update()
        target = self.root.tk.call("focus") or str(widget)
        self.root.tk.call("event", "generate", target, "<Escape>")
        self.root.update()
        return target

    def test_escape_blackout_reaches_every_focus_state(self):
        root = self.root
        self._escape_from(root)
        self.assertTrue(self.app.patch.blackout, "main window")
        tables = [w for w in self._walk(root) if isinstance(w, ttk.Treeview)]
        self.assertTrue(tables)
        self._escape_from(tables[0])                  # widget with its own Esc binding (clear selection)
        self.assertTrue(self.app.patch.blackout, "table with its own Escape binding")
        modal = tk.Toplevel(root)
        entry = ttk.Entry(modal)
        entry.pack()
        entry.insert(0, "Manual p. 7")
        modal.update()
        modal.grab_set()                              # a modal Pulse dialog
        try:
            self._escape_from(entry)
            self.assertTrue(self.app.patch.blackout, "entry in a modal dialog")
            self.assertEqual(entry.get(), "Manual p. 7")
            box = ttk.Combobox(modal, values=("a", "b"), state="readonly")
            box.pack()
            modal.update()
            box.tk.call("ttk::combobox::Post", str(box))
            root.update()
            popdown = str(root.tk.call("ttk::combobox::PopdownWindow", str(box))) + ".f.l"
            self.app.patch.blackout = False
            root.tk.call("focus", "-force", popdown)
            root.update()
            root.tk.call("event", "generate", root.tk.call("focus"), "<Escape>")   # list has focus
            root.update()
            self.assertTrue(self.app.patch.blackout, "open combobox list")
        finally:
            modal.grab_release()
            modal.destroy()

    def test_idle_pages_do_not_reconfigure_widgets(self):
        # On macOS each configure() repaints the window; unchanged readouts kept the Fixtures page
        # at ~21 % CPU on the Mac Mini. An idle page must not re-apply values.
        import time as clock
        app = self.app
        for caption in ("Fixtures", "Show Control", "Timeline", "Effects Engine"):
            app.select_workspace(caption)
            end = clock.monotonic() + 1.0
            while clock.monotonic() < end:
                self.root.update()
            calls = []
            original = tk.Misc._configure
            with mock.patch.object(tk.Misc, "_configure",
                                   lambda widget, cmd, cnf, kw: (calls.append(str(widget)), original(widget, cmd, cnf, kw))[1]):
                end = clock.monotonic() + 1.5
                while clock.monotonic() < end:
                    self.root.update()
            # A one-off (the renderer status 1.5 s after start, a settling resize) is allowed.
            self.assertLessEqual(len(calls), 3, f"{caption} re-configured {len(calls)} widgets while idle: {chr(10).join(calls)}")

    # -- selection tools, cloning, highlight, undo shortcuts ------------------------------------
    def test_selection_tools_keep_order_and_drive_programming(self):
        app = self.app
        app.select_with("All")
        self.assertEqual(app.programmer_targets(), ("Spot 1", "Spot 2", "Par"))
        app.select_with("Reverse")
        self.assertEqual(app.programmer_targets(), ("Par", "Spot 2", "Spot 1"))
        app.select_with("Odd")                                  # odd of the current (reversed) order
        self.assertEqual(app.programmer_targets(), ("Par", "Spot 1"))
        app.program_attributes({"Dimmer": 77})
        self.assertEqual([app.patch.levels[n]["Dimmer"] for n in ("Spot 1", "Spot 2", "Par")], [77, 0, 77])
        app.select_with("Invert")
        self.assertEqual(app.programmer_targets(), ("Spot 2",))
        app.choose_programmer_fixture("Par", toggle=True)       # picked second: stays second
        self.assertEqual(app.programmer_targets(), ("Spot 2", "Par"))
        app.select_with("None")
        self.assertFalse(app.programmer_selected.get())

    def test_clone_copy_values_and_highlight(self):
        app = self.app
        self.select("Spot 1")
        app.program_attributes({"Red": 210, "Dimmer": 40})
        app.clone_selected()
        self.assertIn("Spot 3", app.patch.fixtures)
        clone = app.patch.fixtures["Spot 3"]
        self.assertEqual((clone.address, clone.group, app.patch.levels["Spot 3"]["Red"]), (35, "Key", 210))
        self.assertEqual(app.programmer_targets(), ("Spot 3",))     # the clone is selected
        self.select("Spot 1", "Spot 2", "Par")
        app.copy_from_first()
        self.assertEqual(app.patch.levels["Spot 2"]["Red"], 210)
        self.assertEqual(app.patch.levels["Par"]["Red"], 210)
        app.undo_programming()                                      # one undo restores both
        self.assertEqual((app.patch.levels["Spot 2"]["Red"], app.patch.levels["Par"]["Red"]), (0, 0))
        app.redo_programming()
        self.assertEqual(app.patch.levels["Par"]["Red"], 210)
        from lighting_state import resolve_app
        app.patch.blackout = False
        self.select("Par")
        app.toggle_highlight()
        state = resolve_app(app, {"Par": 0, "Spot 1": 0}, 0, names=["Par", "Spot 1"])
        self.assertEqual(state["Par"][1], 255)
        self.assertEqual(state["Par"][0]["Green"], 255)
        self.assertEqual(state["Spot 1"][1], 0)
        self.assertEqual(app.patch.levels["Par"]["Green"], 0)       # never written to the programmer
        app.toggle_highlight()
        self.assertEqual(resolve_app(app, {"Par": 0}, 0, names=["Par"])["Par"][1], 0)
        app.patch.blackout = True
        app.highlight = ()

    def test_effect_layers_from_the_effects_page_undo_and_persist(self):
        app, page = self.app, self.app.effects_workspace
        page.choose("Pulse")
        self.select("Par", "Spot 1")
        pulse = page.apply()
        page.choose("Color Chase")
        self.select("Spot 2", "Spot 1")
        chase = page.apply()
        self.assertEqual([layer.shape for layer in app.effects.layers], ["Pulse", "Color Chase"])
        self.assertEqual(app.effects.get(chase.id).targets, ("Spot 2", "Spot 1"))     # picking order
        self.root.update()
        self.assertEqual(set(page.cards), {pulse.id, chase.id})
        page.select_layer(pulse.id)
        page.vars["rate"].set(2.0)
        page.changed("rate")
        self.assertEqual(app.effects.get(pulse.id).rate, 2.0)
        app.undo_programming()
        self.assertEqual(app.effects.get(pulse.id).rate, .5)                           # undone
        app.redo_programming()
        self.assertEqual(app.effects.get(pulse.id).rate, 2.0)
        page.layer_action(chase.id, "bypass")
        self.assertTrue(app.effects.get(chase.id).bypass)
        page.layer_action(chase.id, "pause")
        self.assertEqual(app.effects.get(chase.id).state, "paused")
        folder = tempfile.mkdtemp(dir=self.config.name)
        path = os.path.join(folder, "layers.json")
        app.write_project(path)
        page.layer_action(pulse.id, "remove")
        self.assertIsNone(app.effects.get(pulse.id))
        self.assertTrue(app.restore_project(path, recovery=False, confirm=False) is not False)
        self.assertEqual([(l.id, l.shape, l.rate, l.state, l.bypass, l.targets) for l in app.effects.layers],
                         [(pulse.id, "Pulse", 2.0, "running", False, ("Par", "Spot 1")),
                          (chase.id, "Color Chase", app.effects.get(chase.id).rate, "paused", True, ("Spot 2", "Spot 1"))])
        with open(path, encoding="utf-8") as source:
            data = json.load(source)
        data.pop("effects")                                     # a show saved before effect layers
        with open(path, "w", encoding="utf-8") as out:
            json.dump(data, out)
        app.restore_project(path, recovery=False, confirm=False)
        self.assertEqual(app.effects.layers, [])

    # -- Show Control milestone ------------------------------------------------------------------
    def go_now(self, key):
        app = self.app
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.go_cue(key)
        app.advance_transition()

    def test_cues_record_and_recall_effect_layers_and_keep_the_quick_effect(self):
        app = self.app
        app.effects.load([])
        self.select("Spot 1", "Spot 2")
        app.effects.add("Circle", ["Spot 2", "Spot 1"], rate=.3)
        app.bank.set(5)
        app.store(0)
        app.effects.load([])
        app.effects.add("Pulse", ["Par"])
        app.store(1)
        self.assertEqual([(l["shape"], l["targets"]) for l in app.cue_effects[(5, 0)]], [("Circle", ["Spot 2", "Spot 1"])])
        app.pattern.set("Sweep")                                       # quick effect = engine layer
        quick = [l for l in app.effects.layers if l.source == "programmer"]
        self.assertEqual([l.shape for l in quick], ["Sweep"])
        app.store(2)
        self.assertFalse(any(l["source"] == "programmer" for l in app.cue_effects[(5, 2)]))   # not recorded
        self.go_now((5, 0))
        shapes = {l.shape: l for l in app.effects.layers if not l.ending}
        self.assertEqual(set(shapes), {"Circle", "Sweep"})            # quick effect survives GO
        self.assertEqual(shapes["Circle"].targets, ("Spot 2", "Spot 1"))
        self.assertTrue(any(l.ending and l.shape == "Pulse" for l in app.effects.layers))
        app.pattern.set("Static")
        self.assertFalse([l for l in app.effects.layers if l.source == "programmer" and not l.ending])
        app.effects.load([])
        for slot in range(3):
            app.cues.pop((5, slot), None)

    def test_per_cue_timing_overrides_release_and_follow(self):
        app = self.app
        app.effects.load([])
        self.select("Spot 1", "Spot 2", "Par")
        app.bank.set(6)
        app.program_attributes({"Dimmer": 200})
        app.store(0)
        app.program_attributes({"Dimmer": 50})
        app.store(1)
        app.set_cue_timing((6, 1), fade_in=2.0, fade_out=0.0, delay=0.0, follow=0.0)
        with self.assertRaises(ValueError):
            app.set_cue_timing((6, 1), fade_in=-1)
        self.assertEqual(app.cue_timing[(6, 1)]["fade_in"], 2.0)       # rejected edit kept the old
        self.go_now((6, 0))
        self.assertEqual(app.patch.levels["Par"]["Dimmer"], 200)
        self.select("Par")
        app.program_attributes({"Red": 99})                            # a hand-set override
        app.go_cue((6, 1))
        self.assertEqual(app.transition[1:3], (2.0, 0.0))              # this cue's own fade times
        app.transition = (time.monotonic() - 5, *app.transition[1:])   # let the fade finish
        app.advance_transition()
        self.assertEqual(app.patch.levels["Par"]["Dimmer"], 50)
        self.assertEqual(app.patch.levels["Par"]["Red"], 99)           # kept through GO
        self.assertEqual(app.release_overrides(), 1)
        app.transition = (time.monotonic() - 5, *app.transition[1:])
        app.advance_transition()
        self.assertEqual(app.patch.levels["Par"]["Red"], 0)            # back to the cue
        self.assertEqual(app.release_overrides(), 0)
        # follow 0 s: the next cue fires on its own once (6, 1) completes
        self.assertIsNotNone(app.follow_at)
        app.follow_at = (time.monotonic() - 1, app.follow_at[1])
        app.advance_transition()
        self.assertEqual(app.active_cue, (6, 1))       # last cue of stack 6: follow does not leave it
        app.program_attributes({"Dimmer": 75})
        app.store(2)                                    # now (6, 1) has a next cue in its stack
        app.go_cue((6, 1))
        app.transition = (time.monotonic() - 5, *app.transition[1:])
        app.advance_transition()
        app.follow_at = (time.monotonic() - 1, app.follow_at[1])
        app.advance_transition()
        self.assertEqual(app.active_cue, (6, 2))
        app.cues.pop((6, 2), None)
        for slot in range(2):
            app.cues.pop((6, slot), None)
            app.cue_timing.pop((6, slot), None)

    def test_show_control_page_stacks_inspector_update_and_release(self):
        app = self.app
        page = app.show_control
        app.effects.load([])
        self.select("Spot 1")
        app.bank.set(7)
        for slot in range(2):
            app.program_attributes({"Dimmer": 100 + slot})
            app.store(slot)
        app.select_workspace("Show Control")
        self.root.update()
        page.stack_var.set(next(c for c in page.stack_choices() if c.startswith("Stack 7 ")))
        page.choose_stack()
        self.assertEqual(app.cue_order(), [(7, 0), (7, 1)])
        self.assertEqual(len(page.table.get_children()), 2)
        page.table.selection_set("2")
        page.load_inspector()
        page.timing_vars["fade_in"].set("1.5"); page.timing_vars["delay"].set("0.5")
        self.assertTrue(page.apply_timing())
        self.assertEqual(app.cue_timing[(7, 1)]["delay"], .5)
        self.assertEqual(str(page.table.item("2")["values"][1]), "1.5")
        page.timing_vars["fade_in"].set("soon")
        self.assertFalse(page.apply_timing())
        app.effects.add("Rainbow", ["Spot 1"])
        self.assertTrue(page.update_selected())
        self.assertEqual(len(app.cue_effects[(7, 1)]), 1)
        self.assertEqual(app.cue_timing[(7, 1)]["fade_in"], 1.5)       # update keeps timing
        app.program_attributes({"Red": 7})
        page.refresh()
        self.assertIn("1 hand-set", page.override_line.cget("text"))
        page.release()
        self.assertIn("Released", page.override_line.cget("text"))
        app.playback_stack = 0
        app.effects.load([])
        for slot in range(2):
            app.cues.pop((7, slot), None)
            app.cue_effects.pop((7, slot), None)
            app.cue_timing.pop((7, slot), None)

    def test_rename_with_effect_history_and_cue_effects(self):
        app = self.app
        app.effects.load([])
        self.select("Spot 1")
        app.effects.add("Pulse", ["Spot 1"])
        app.program_attributes({"Dimmer": 10})                         # history holds layer data
        app.bank.set(8)
        app.store(0)
        from fixture_rename import rename_fixture
        rename_fixture(app, "Spot 1", "Spot A", installation_path=False)
        self.assertEqual(app.effects.layers[0].targets, ("Spot A",))
        self.assertEqual(app.cue_effects[(8, 0)][0]["targets"], ["Spot A"])
        rename_fixture(app, "Spot A", "Spot 1", installation_path=False)
        app.cues.pop((8, 0), None)
        app.effects.load([])

    # -- Timeline milestone ----------------------------------------------------------------------
    def timeline_rig(self):
        app = self.app
        app.effects.load([])
        self.select("Spot 1", "Spot 2", "Par")
        app.bank.set(9)
        for slot, (level, shape) in enumerate(((100, "Circle"), (150, "Color Chase"), (200, None))):
            app.effects.load([])
            app.program_attributes({"Dimmer": level})
            if shape:
                app.effects.add(shape, ["Spot 1", "Spot 2"])
            app.store(slot)
        app.cue_stack[:] = [(9, 0, 0.0), (9, 1, 10.0), (9, 2, 10.0)]
        app.timeline_refresh()
        app.select_workspace("Timeline")
        self.root.update()
        page = app.timeline_workspace
        page.set_zoom(1.0)
        page.refresh()
        self.root.update()
        return app, page

    def timeline_cleanup(self):
        app = self.app
        app.cue_stack[:] = []
        app.timeline_loop, app.timeline_snap = False, 1.0
        for slot in range(3):
            for store in (app.cues, app.cue_effects, app.cue_timing):
                store.pop((9, slot), None)
        app.effects.load([])
        app.timeline_refresh()

    def drag(self, page, tag, dx, inside=None):
        c = page.canvas
        x0, y0, x1, y1 = c.bbox(c.find_withtag(tag)[0])
        x, y = (x0 + 4, (y0 + y1) / 2) if inside is None else inside(x0, y0, x1, y1)
        event = lambda px: SimpleNamespace(x=px - c.canvasx(0), y=y - c.canvasy(0))
        page.press(event(x))
        page.motion(event(x + dx / 2))
        page.motion(event(x + dx))
        page.release(event(x + dx))

    def test_timeline_drag_snap_resize_and_undo(self):
        app, page = self.timeline_rig()
        try:
            from timeline_model import starts
            self.assertTrue(page.canvas.find_withtag("fx0:" + str(app.cue_effects[(9, 0)][0]["id"])))
            app.timeline_snap = 5.0
            self.drag(page, "cue1", 7.2 * page.pps)                    # 10 s + 7.2 s, snapped to 15
            self.assertEqual(starts(app.cue_stack), [0, 15, 20])
            self.drag(page, "cue1", 9 * page.pps)                      # past cue 3: reorders
            self.assertEqual([e[:2] for e in app.cue_stack], [(9, 0), (9, 2), (9, 1)])
            app.undo_programming()
            self.assertEqual(starts(app.cue_stack), [0, 15, 20])
            app.undo_programming()
            self.assertEqual(app.cue_stack, [(9, 0, 0.0), (9, 1, 10.0), (9, 2, 10.0)])
            app.redo_programming()
            self.assertEqual(starts(app.cue_stack), [0, 15, 20])
            page.refresh(); self.root.update()
            page.select(0)
            self.drag(page, "fade0", 2.0 * page.pps, inside=lambda x0, y0, x1, y1: ((x0 + x1) / 2, (y0 + y1) / 2))
            self.assertEqual(app.cue_timing[(9, 0)]["fade_in"], round(app.fade_seconds.get() + 2.0, 1))
            app.undo_programming()
            self.assertIsNone(app.cue_timing.get((9, 0), {}).get("fade_in"))
        finally:
            self.timeline_cleanup()

    def test_timeline_inspector_effect_tracks_and_rerecord(self):
        app, page = self.timeline_rig()
        try:
            layer_id = app.cue_effects[(9, 1)][0]["id"]
            page.select(1, layer=layer_id)
            self.assertEqual(page.layer_ids, [layer_id])
            page.layer_rate.set("1.5"); page.layer_depth.set("80")
            self.assertTrue(page.apply_layer())
            self.assertEqual((app.cue_effects[(9, 1)][0]["rate"], app.cue_effects[(9, 1)][0]["depth"]), (1.5, 80.0))
            page.layer_rate.set("99")
            self.assertFalse(page.apply_layer())                        # rate 0-10: refused, unchanged
            self.assertEqual(app.cue_effects[(9, 1)][0]["rate"], 1.5)
            self.assertTrue(page.remove_layer())
            self.assertEqual(app.cue_effects[(9, 1)], [])
            app.undo_programming()
            self.assertEqual(app.cue_effects[(9, 1)][0]["rate"], 1.5)
            page.select(2)
            for name, value in (("fade_in", "3"), ("fade_out", "0.5"), ("delay", "1"), ("follow", "4"), ("wait", "12")):
                page.fields[name].set(value)
            self.assertTrue(page.update_cue())
            self.assertEqual(app.cue_timing[(9, 2)], {"fade_in": 3.0, "fade_out": .5, "delay": 1.0, "follow": 4.0})
            self.assertEqual(app.cue_stack[2], (9, 2, 12.0))
            page.fields["fade_in"].set("-1")
            with mock.patch("timeline_workspace.messagebox.showerror"):
                self.assertFalse(page.update_cue())
            app.effects.add("Pulse", ["Par"])
            page.select(2)
            self.assertTrue(page.rerecord())
            self.assertEqual([l["shape"] for l in app.cue_effects[(9, 2)]], ["Pulse"])
            app.undo_programming()                                      # undo the recording
            self.assertEqual(app.cue_effects[(9, 2)], [])
            self.assertTrue(app.delete_cue((9, 2)))
            self.assertNotIn((9, 2), app.cues)
            self.assertEqual([e[:2] for e in app.cue_stack], [(9, 0), (9, 1)])
            app.undo_programming()
            self.assertIn((9, 2), app.cues)
            self.assertEqual(len(app.cue_stack), 3)
        finally:
            self.timeline_cleanup()

    def test_timeline_and_bank_stacks_are_independent(self):
        app, page = self.timeline_rig()
        try:
            app.bank.set(10)
            for slot in range(2):
                app.program_attributes({"Dimmer": 30 + slot})
                app.store(slot)
            app.active_cue = None
            app.stack_positions.pop(10, None)
            app.playback_stack = 10
            app.go_next_cue()
            self.assertEqual(app.active_cue, (10, 0))
            app.timeline_jump(1)                                        # the Timeline fires (9, 1)
            self.assertEqual(app.active_cue, (9, 1))
            self.assertEqual(app.stack_position(10), (10, 0))            # stack 10 did not move
            app.go_next_cue()                                           # GO on stack 10 continues there
            self.assertEqual(app.active_cue, (10, 1))
            self.assertEqual(app.timeline_status()["index"], 2)          # and did not move the Timeline
            app.playback_stack = "timeline"
            self.assertEqual(app.next_cue_key(), (9, 2))
            app.playback_stack = 0
            for slot in range(2):
                app.cues.pop((10, slot), None)
                app.cue_effects.pop((10, slot), None)
        finally:
            app.playback_stack = 0
            self.timeline_cleanup()

    def test_timeline_loop_snap_persist_and_override_during_playback(self):
        app, page = self.timeline_rig()
        try:
            page.loop_var.set(True)
            page.set_loop()
            page.snap_var.set("Snap 0.5 s")
            page.set_snap()
            self.assertEqual((app.timeline_loop, app.timeline_snap), (True, .5))
            folder = tempfile.mkdtemp(dir=self.config.name)
            path = os.path.join(folder, "timeline.json")
            app.write_project(path)
            app.timeline_loop, app.timeline_snap = False, 1.0
            app.restore_project(path, recovery=False, confirm=False)
            self.assertEqual((app.timeline_loop, app.timeline_snap), (True, .5))
            self.assertEqual([e[:2] for e in app.cue_stack], [(9, 0), (9, 1), (9, 2)])
            # overrides survive Timeline GO; Release returns them
            app.fade_seconds.set(0); app.fade_out_seconds.set(0)
            app.timeline_jump(0)
            app.advance_transition()
            self.select("Par")
            app.program_attributes({"Red": 77})
            app.timeline_jump(1)
            app.advance_transition()
            self.assertEqual(app.patch.levels["Par"]["Red"], 77)
            self.assertEqual(app.patch.levels["Par"]["Dimmer"], 150)
            self.assertEqual(app.release_overrides(), 1)
            app.advance_transition()
            self.assertEqual(app.patch.levels["Par"]["Red"], 0)
            # loop: after the last cue the sequence starts again (real time, short waits)
            app.cue_stack[:] = [(9, 0, 0.0), (9, 1, .15), (9, 2, .15)]
            for slot in range(3):
                app.cue_timing.pop((9, slot), None)
            app.timeline_refresh()
            app.timeline_play()
            fired, end = [], time.monotonic() + 1.6
            while time.monotonic() < end:
                app.advance_timeline()
                app.advance_transition()
                if not fired or fired[-1] != app.active_cue:
                    fired.append(app.active_cue)
                time.sleep(.01)
            self.assertGreaterEqual(fired.count((9, 0)), 2, fired)       # wrapped back to the first cue
            self.assertTrue(app.timeline_status()["running"])
        finally:
            app.stop_playback()
            self.timeline_cleanup()

    # -- Hardware and Diagnostics milestone ------------------------------------------------------
    def test_hardware_page_monitor_diagnostics_and_advanced(self):
        app = self.app
        app.select_workspace("Network Center", "Hardware")
        self.root.update()
        monitor = app.dmx_monitor
        monitor.update(force=True)
        self.root.update()
        self.assertTrue(monitor.stats.cget("text").startswith("PREVIEW"))
        self.assertEqual(monitor.current_universe(), 1)
        self.assertEqual((monitor.labels[30].fixture, monitor.labels[30].attribute), ("Par", "Dimmer"))
        self.assertIsNone(monitor.labels[40])
        app.set_black(False)
        app.patch.levels["Par"]["Dimmer"] = 255
        monitor.update(force=True)
        self.assertEqual(monitor.values[30], 255)
        self.assertEqual(monitor.cell_text(31), "255")
        monitor.percent.set(True)
        monitor.update(force=True)
        self.assertEqual(monitor.cell_text(31), "100")
        monitor.percent.set(False)
        monitor.page = 0
        monitor.layout()
        _width, gap, cell_w, cell_h = monitor.geometry()
        # Figma 80:1036: 12 channels a row, 48 a page; channel 31 is row 3, column 7.
        monitor.click(SimpleNamespace(x=6.5 * (cell_w + gap), y=2.5 * (cell_h + gap)))
        self.assertEqual(monitor.selected, 31)
        self.assertEqual(monitor.slot_name.cget("text"), "Par · Dimmer")
        monitor.turn(1)
        self.assertEqual(monitor.page_label.cget("text"), "49–96 of 512")
        monitor.turn(-2)
        self.assertEqual(monitor.page_label.cget("text"), "481–512 of 512")
        monitor.turn(1)
        self.assertIn("Would send: 255", monitor.slot_facts.cget("text"))
        self.assertIn("Not checked", monitor.confirm.cget("text"))
        app.set_black(True)
        # The inspector opens on Overview; Advanced (the full interface inspector, RDM, network and
        # engineering tools) opens on request.
        hardware_page = monitor.frame.master
        advanced = next(w for w in self.walk(hardware_page) if isinstance(w, ttk.Button)
                        and w.cget("text") == "Advanced" and w.cget("style").endswith("Step.TButton"))
        overview = next(w for w in self.walk(hardware_page) if isinstance(w, ttk.Button)
                        and w.cget("text") == "Overview" and w.cget("style").endswith("Step.TButton"))
        inspector = next(w for w in self.walk(self.root) if isinstance(w, ui_kit.Panel)
                         and w.title.cget("text") == "Interface inspector")
        self.assertFalse(inspector.winfo_ismapped())
        advanced.invoke()
        self.root.update()
        self.assertTrue(inspector.winfo_ismapped())
        overview.invoke()
        self.root.update()
        self.assertFalse(inspector.winfo_ismapped())

    def test_output_reconnects_in_blackout_after_a_route_fault(self):
        """Art-Net loopback to this machine only: the output stops on a fault, waits for its route and
        reopens with blackout held, so nothing lights up until the operator releases Blackout."""
        import socket
        import threading
        app = self.app
        import mock_ports
        mock_ports.hold(self)
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            receiver.bind(("127.0.0.1", 6454))
        except OSError as exc:
            self.skipTest(f"Art-Net loopback port busy: {exc}")
        self.addCleanup(receiver.close)
        receiver.settimeout(.05)

        class Hardware:
            lock, assignments, devices, connections = threading.RLock(), {}, {}, {}
            plugged = True

            def routes(self):
                return (({"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}, {}) if self.plugged
                        else ({}, {1: "Assigned interface is not plugged in"}))

            def tick(self):
                pass

            def scan(self):
                pass

            def release_for_output(self, ports):
                pass

            def refresh_routes(self, routes):
                return routes

        hardware, saved = Hardware(), app.hardware
        app.hardware = hardware
        live = app.live_output
        allowed = app.command_allowed
        app.command_allowed = lambda *a, **k: True
        self.addCleanup(setattr, app, "hardware", saved)
        self.addCleanup(setattr, app, "command_allowed", allowed)
        self.addCleanup(live.stop)

        def last_frame(seconds=.4):
            end, data = time.monotonic() + seconds, None
            while time.monotonic() < end:
                self.root.update()
                try:
                    data = receiver.recvfrom(600)[0]
                except (socket.timeout, TimeoutError):
                    pass
            return data

        app.patch.levels["Par"]["Dimmer"] = 255
        app.set_black(False)
        self.assertTrue(live.start(), live.message)
        self.assertEqual(last_frame()[18 + 30], 255)
        hardware.plugged = False
        live.session.fault = "Write failed: device removed"
        last_frame(1.4)
        self.assertEqual((live.running, live.waiting, app.patch.blackout), (False, True, True))
        self.assertIn("reconnecting, blackout held", live.message)
        # Manual and remote commands during the fault cannot release blackout.
        app.set_black(False)                 # the Blackout button / Esc release
        self.assertTrue(app.patch.blackout)
        app.toggle_blackout()                # the top-bar toggle: still on (toggling on is a no-op)
        self.assertTrue(app.patch.blackout)
        app.set_black(False)
        app.go_next_cue()                    # GO and a quick look do not release it either
        import service_template
        service_template.apply_look(app, service_template.DEFAULT_LOOKS[0])
        self.root.update()
        self.assertTrue(app.patch.blackout)
        self.assertIn("Blackout stays on", live.message)
        hardware.plugged = True
        frame = last_frame(1.6)
        self.assertEqual((live.running, live.waiting, app.patch.blackout), (True, False, True))
        self.assertIn("BLACKOUT held", live.message)
        self.assertEqual(frame[18 + 30], 0)
        self.assertIsNone(app.installation_fault)
        app.set_black(False)
        self.assertEqual(last_frame()[18 + 30], 255)
        live.stop()
        self.assertFalse(live.waiting)

    # -- Stage 1 redesign: design system, navigation, trusted workstation ---------------------------
    def test_theme_and_scale_changes_do_not_interrupt_output(self):
        """Art-Net loopback to this machine only."""
        import socket
        import threading
        import design_system as ds
        app = self.app
        import mock_ports
        mock_ports.hold(self)
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            receiver.bind(("127.0.0.1", 6454))
        except OSError as exc:
            self.skipTest(f"Art-Net loopback port busy: {exc}")
        self.addCleanup(receiver.close)
        receiver.settimeout(.02)

        class Hardware:
            lock, assignments, devices, connections = threading.RLock(), {}, {}, {}

            def routes(self):
                return {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}, {}

            def tick(self):
                pass

            def scan(self):
                pass

            def release_for_output(self, ports):
                pass

            def refresh_routes(self, routes):
                return routes
        saved, allowed = app.hardware, app.command_allowed
        app.hardware, app.command_allowed = Hardware(), (lambda *a, **k: True)
        self.addCleanup(setattr, app, "hardware", saved)
        self.addCleanup(setattr, app, "command_allowed", allowed)
        self.addCleanup(app.live_output.stop)
        self.addCleanup(ds.SYSTEM.set_scale, 100)
        self.addCleanup(ds.SYSTEM.set_theme, "Midnight")
        app.patch.levels["Par"]["Dimmer"] = 255
        app.set_black(False)
        self.assertTrue(app.live_output.start(), app.live_output.message)
        arrivals, stop = [], threading.Event()

        def receive():                         # a thread, so a busy Tk thread cannot hide gaps
            while not stop.is_set():
                try:
                    data = receiver.recvfrom(600)[0]
                    arrivals.append((time.monotonic(), data[18 + 30]))
                except (socket.timeout, TimeoutError, OSError):
                    pass
        listener = threading.Thread(target=receive, daemon=True)
        listener.start()
        self.addCleanup(lambda: (stop.set(), listener.join(1)))

        loop_gaps = [0.0]

        def pump(seconds):
            end, last = time.monotonic() + seconds, time.monotonic()
            while time.monotonic() < end:
                self.root.update()
                now = time.monotonic()
                loop_gaps[0] = max(loop_gaps[0], now - last)
                last = now
                time.sleep(.005)
        pump(.3)
        timings = []
        for theme, scale in (("Graphite", 125), ("Performance", 150), ("Studio Light", 200),
                             ("High Contrast", 175), ("Midnight", 100)):
            timings.append(ds.SYSTEM.set_theme(theme) + ds.SYSTEM.set_scale(scale))
            pump(.15)
        self.assertTrue(app.live_output.running)
        gaps = [b[0] - a[0] for a, b in zip(arrivals, arrivals[1:])]
        lit = [index for index, (_t, value) in enumerate(arrivals) if value == 255]
        self.assertTrue(lit, arrivals[:5])
        values = [value for _t, value in arrivals[lit[0]:]]
        self.assertTrue(all(value == 255 for value in values),
                        (values.count(0), timings, round(loop_gaps[0], 2), app.live_output.message))
        self.assertLess(max(gaps), .5, gaps)          # the worker kept sending through every change
        self.assertLess(max(timings), 60000, timings)       # inside the redraw allowance

    def test_navigation_modes_sidebar_and_persistent_controls(self):
        app = self.app
        # Figma 80:1485: Setup opens on the Connections step, without the sidebar; Fixture patch,
        # DMX monitor and Advanced have their own pages (87:1807, 87:1904, 87:2143) under the header.
        app.select_mode("Setup")
        self.root.update()
        self.assertEqual((app.current_mode(), app.current_workspace()), ("Setup", "Guided Setup"))
        self.assertEqual(app.mode_buttons["Setup"].cget("style"), "Active.Mode.TButton")
        self.assertFalse(app.sidebar.winfo_manager())
        app.select_setup_step("Fixture patch")
        self.assertEqual((app.current_mode(), app.current_workspace()), ("Setup", "Setup fixture patch"))
        self.assertEqual(app.setup_step_buttons["Fixture patch"].cget("style"), "Active.Step.TButton")
        for step, page in (("DMX monitor", "Setup DMX monitor"), ("Advanced", "Setup advanced")):
            app.select_setup_step(step)
            self.assertEqual((app.current_mode(), app.current_workspace()), ("Setup", page))
            self.assertFalse(app.sidebar.winfo_manager())
        app.select_setup_step("Connections")
        # Figma 80:1358: Live is the Performance Deck, no sidebar.
        app.select_mode("Live")
        self.assertEqual((app.current_mode(), app.current_workspace()), ("Live", "Live"))
        self.assertFalse(app.sidebar.winfo_manager())
        # Figma 80:1036: Program has the Workspaces sidebar; it reopens the last Program page.
        app.nav_buttons["Effects"].invoke()
        app.select_mode("Live")
        app.select_mode("Program")
        self.assertEqual(app.current_workspace(), "Effects")
        app.nav_buttons["Programmer"].invoke()
        self.assertEqual(app.current_workspace(), "Programmer")
        self.assertTrue(app.sidebar.winfo_manager())
        self.assertEqual(app.nav_buttons["Programmer"].cget("style"), "Active.Nav.TButton")
        self.assertEqual(set(app.nav_buttons) - {"Integrations"},
                         {"Dashboard", "Live", "Executors", "Automation", "Show Control", "Timeline", "Programmer",
                          "Fixtures", "Scenes", "Effects", "Visualizer", "Patch", "Hardware", "Shows", "Settings"})
        app.nav_buttons["Live"].invoke()
        self.assertEqual(app.current_mode(), "Live")
        app.select_mode("Program")
        app.sidebar_requested.set(True)
        self.root.update()
        self.assertTrue(app.sidebar_collapsed())
        self.assertEqual(app.nav_buttons["Programmer"].cget("text"), "")        # icon only
        self.assertTrue(app.nav_buttons["Programmer"].cget("image"))
        self.assertTrue(app.output_button.winfo_manager() and app.blackout_button.winfo_manager())
        self.assertTrue(app.operator_preferences.get("sidebar_collapsed"))
        app.sidebar_requested.set(False)
        self.root.update()
        self.assertFalse(app.operator_preferences.get("sidebar_collapsed"))
        wanted = "" if app.sidebar_collapsed() else "Programmer"     # narrow windows stay collapsed
        self.assertEqual(app.nav_buttons["Programmer"].cget("text"), wanted)

    def test_locked_console_keeps_the_show_running(self):
        from local_operators import LocalOperators
        from secret_store import SecretStore
        app = self.app
        folder = tempfile.mkdtemp(dir=self.config.name)
        saved = app.operators
        app.operators = LocalOperators(os.path.join(folder, "operators.sqlite3"),
                                       secrets_store=SecretStore(os.path.join(folder, "secrets"), platform="linux"))
        self.addCleanup(setattr, app, "operators", saved)
        app.operators.add("admin", "administrator-pass", "Administrator")
        self.assertTrue(app.operators.login("admin", "administrator-pass"))
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.bank.set(11)
        self.select("Par")
        for slot, level in ((0, 40), (1, 200)):
            app.program_attributes({"Dimmer": level})
            app.store(slot)
        self.addCleanup(lambda: [app.cues.pop((11, s), None) for s in (0, 1)])
        app.set_cue_timing((11, 0), fade_in=0, fade_out=0, delay=0, follow=.05)
        app.set_black(False)
        app.go_cue((11, 0))
        app.lock_console()
        self.assertFalse(app.operators.signed_in)
        self.assertIn("Locked", app.session_text())
        end = time.monotonic() + .6
        while time.monotonic() < end and app.active_cue != (11, 1):
            app.advance_transition()
            self.root.update()
            time.sleep(.01)
        self.assertEqual(app.active_cue, (11, 1))                 # follow kept running while locked
        with mock.patch.object(app, "sign_in") as sign_in:
            app.go_cue((11, 0))                                   # a manual GO needs a sign-in
            self.assertEqual(app.active_cue, (11, 1))
            app.set_black(True)                                   # Blackout always works
            self.assertTrue(app.patch.blackout)
            app.set_black(False)                                  # releasing it asks for a sign-in
            self.assertTrue(app.patch.blackout)
            sign_in.assert_called_once()

    def test_keyboard_shortcuts_leave_text_fields_alone(self):
        app = self.app
        entry = ttk.Entry(self.root)
        self.assertIsNone(app.select_all_fixtures(SimpleNamespace(widget=entry)))
        self.assertEqual(app.select_all_fixtures(SimpleNamespace(widget=self.root)), "break")
        self.assertEqual(len(app.programmer_targets()), len(app.patch.fixtures))
        entry.destroy()

    def test_cues_can_be_recorded_while_output_is_live_but_the_patch_stays_locked(self):
        app = self.app
        app.installation_active = True
        try:
            app.bank.set(3)
            app.store(4)
            self.assertIn((3, 4), app.cues)
            with mock.patch("enterprise_console.messagebox.showerror"):
                self.assertFalse(app.command_allowed("patch"))
        finally:
            app.installation_active = False
            app.cues.pop((3, 4), None)

    def test_output_without_sign_in_opens_the_sign_in_window_and_retries(self):
        app = self.app
        from local_operators import LocalOperators
        folder = tempfile.mkdtemp(dir=self.config.name)
        saved = app.operators
        app.operators = LocalOperators(os.path.join(folder, "operators.sqlite3"))
        try:
            app.operators.add("engineer", "engineer-password", "Administrator")
            app.operators.lock()
            app.toggle_output()
            self.root.update()
            window = app.sign_in_window
            self.assertTrue(window.winfo_exists())
            self.assertIn("Sign in", app.live_output.message)
            entries = [w for w in window.winfo_children()[0].winfo_children() if isinstance(w, ttk.Entry)]
            entries[0].insert(0, "engineer"); entries[1].insert(0, "engineer-password")
            started = []
            app.live_output.start = lambda: started.append(True) or False
            frame = window.winfo_children()[0]
            buttons = [w for child in frame.winfo_children() for w in child.winfo_children()
                       if isinstance(w, ttk.Button) and w.cget("text") == "Sign in"]
            buttons[0].invoke()
            self.root.update()
            self.assertTrue(app.operators.signed_in)
            self.assertFalse(window.winfo_exists())
            self.assertEqual(started, [True])          # Output was retried after signing in
        finally:
            app.live_output.__dict__.pop("start", None)
            app.operators = saved

    def test_escape_blackout_survives_a_failing_disarm(self):
        def broken():
            raise RuntimeError("interface write failed")
        self.app.installation_stop = broken
        try:
            self._escape_from(self.root)
            self.assertTrue(self.app.patch.blackout)
            self.assertIn("interface write failed", self.app.installation_fault)
            self.assertEqual(self.app.output_caption(), "COMMUNICATION FAULT")
            self.assertTrue(self.app.cue_advance_paused())
        finally:
            self.app.installation_stop = None
            self.app.installation_fault = None

    @staticmethod
    def _walk(widget):
        yield widget
        for child in widget.winfo_children():
            yield from ConsoleTests._walk(child)

    def test_inspector_tag_shows_the_fixture_id(self):
        self.root.update()
        self.assertEqual(self.ui["inspector_tag"].cget("text"), "MH-001")

if __name__ == "__main__":
    unittest.main()
