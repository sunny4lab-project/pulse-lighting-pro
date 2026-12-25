"""Adding lights by hand to a show that can drive lights. Simulated only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import add_lights
from patch_engine import Fixture, Patch
from profile_library import collect_profile

RGB = {"manufacturer": "Maker", "model": "Bar 3", "footprint": 3, "channels": {"Red": 1, "Green": 2, "Blue": 3, "Dimmer": 0}, "documentation": "test"}
HEAD = {"Dimmer": 1, "Pan": 2, "Tilt": 3, "Red": 4, "Green": 5, "Blue": 6}


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.patch = Patch()
        self.patch.add(Fixture("Head 1", 1, 134, 19, {"Dimmer": 1}, "Heads"))

    def plan(self, count=1, universe=1, address=153, name="Bar", group="Bars"):
        return add_lights.plan(self.patch, RGB, name, count, universe, address, group)

    def test_one_after_another(self):
        made = self.plan(3)
        self.assertEqual([(f.name, f.address) for f in made], [("Bar 1", 153), ("Bar 2", 156), ("Bar 3", 159)])
        self.assertEqual(len(self.patch.fixtures), 1)

    def test_a_shared_channel_names_the_light_that_is_there(self):
        for address in (132, 140, 152):
            with self.assertRaisesRegex(ValueError, "Head 1 is already there"):
                self.plan(address=address)
        with self.assertRaisesRegex(ValueError, "Head 1"):
            self.plan(count=4, address=125)

    def test_a_full_line_goes_on_at_the_next_universe(self):
        self.assertEqual([(f.universe, f.address) for f in self.plan(3, address=508)], [(1, 508), (2, 1), (2, 4)])
        with self.assertRaises(ValueError):
            self.plan(address=511)

    def test_nonsense(self):
        for values in ({"count": 0}, {"count": 129}, {"universe": 0}, {"universe": 257}, {"address": 0}, {"name": " "}, {"group": ""}):
            with self.assertRaises(ValueError):
                self.plan(**values)

    def test_a_corrected_profile_wins(self):
        mine = {**RGB, "channels": {"Green": 1, "Red": 2, "Blue": 3, "Dimmer": 0}}
        self.assertIs(add_lights.corrected(RGB, [mine]), mine)
        self.assertIsNone(add_lights.corrected(RGB, [mine, RGB]))
        self.assertIsNone(add_lights.corrected(RGB, []))

    def test_typed_from_the_manual(self):
        self.assertEqual(collect_profile("M", "Bar", "3ch", "manual p. 4", ["Red", "Green", "Blue"])["channels"], RGB["channels"])
        with self.assertRaisesRegex(ValueError, "Dimmer"):
            collect_profile("M", "Fog", "1ch", "manual", ["Fog"])


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        cls.addClassCleanup(cls.root.destroy)
        cls.root.withdraw()
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="pulse-add-"))
        patcher = mock.patch("profile_library.user_directory", return_value=self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)
        patch = self.app.patch
        patch.fixtures.clear()
        patch.levels.clear()
        patch.simulation_only = False
        for i in range(2):
            patch.add(Fixture(f"Head {i + 1}", 1, 1 + 6 * i, 6, dict(HEAD), "Heads"))
        patch.levels["Head 1"].update(Dimmer=77, Pan=30)

    def test_the_window_from_the_library_to_the_output(self):
        window = self.app.patch_workspace.add_lights()
        self.addCleanup(window.window.destroy)
        file = self.folder / "bar.json"
        file.write_text(json.dumps(RGB))
        window.read(str(file))
        self.assertEqual(window.entry().profile["channels"], RGB["channels"])
        self.assertEqual(window.fields["address"].get(), "13")
        self.assertIn("no dimmer channel", window.status.cget("text"))
        window.fields["address"].set("5")
        self.assertIn("Head 1 is already there", window.status.cget("text"))
        window.add()
        self.assertEqual(len(self.app.patch.fixtures), 2)
        window.fields["address"].set("13")
        window.fields["count"].set("2")
        window.add()
        patch = self.app.patch
        self.assertEqual([f.address for f in patch.fixtures.values()], [1, 7, 13, 16])
        self.assertFalse(patch.simulation_only)
        self.assertTrue(patch.blackout)
        self.assertEqual((patch.levels["Head 1"]["Dimmer"], patch.levels["Head 1"]["Pan"]), (77, 30))
        from installation_output import Installation
        from quick_output import auto_config
        output = Installation(patch, auto_config(patch, {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}))
        self.app.set_black(False)
        self.app.program_attributes({"Dimmer": 128, "Red": 200}, names=["Bar 3 1"])
        frame = output.plan.encode(output.snapshot(self.app))[1]
        self.assertEqual(list(frame[12:18]), [100, 0, 0, 0, 0, 0])
        self.app.set_black(True)
        self.assertFalse(any(output.plan.encode(output.snapshot(self.app))[1][12:18]))

    def test_the_library_can_be_searched_and_typed_profiles_used(self):
        window = add_lights.open_add_lights(self.app)
        self.addCleanup(window.window.destroy)
        window.query.set("chauvet intimidator spot 260")
        self.assertTrue(window.shown)
        with mock.patch("tkinter.simpledialog.askinteger", return_value=3):
            window.manual()
        for variable, function in zip(window.editor.functions, ("Red", "Green", "Blue")):
            variable.set(function)
        for key, words in (("manufacturer", "M"), ("model", "Typed bar"), ("reference", "manual p. 4")):
            window.editor.values[key].set(words)
        window.editor.save_button.invoke()
        self.assertEqual(window.entry().profile["model"], "Typed bar")

    def test_refused_while_output_runs_and_in_a_simulation(self):
        made = add_lights.plan(self.app.patch, RGB, "Bar", 1, 1, 100, "Bars")
        with mock.patch.object(type(self.app.live_output), "running", new_callable=mock.PropertyMock, return_value=True):
            with self.assertRaisesRegex(ValueError, "Output off"):
                add_lights.add(self.app, RGB, made)
        self.app.patch.simulation_only = True
        with self.assertRaisesRegex(ValueError, "simulation"):
            add_lights.add(self.app, RGB, made)
        self.assertEqual(len(self.app.patch.fixtures), 2)
        self.assertFalse(list(self.folder.glob("*.json")))


if __name__ == "__main__":
    unittest.main()
