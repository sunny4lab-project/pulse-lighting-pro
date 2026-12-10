"""Drive the RDM import and channel-mapping dialogs with a real Tk root (simulated rig)."""
import os
import unittest
from types import SimpleNamespace
from unittest import mock

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:  # pragma: no cover
    tk = None

from enterprise_pool import EnterprisePatch
from rdm_import import mapping_problems, rdm_records
from test_rdm_import import RIG, WASH
from profile_library import profile_for_rdm, save_profile


class FakeManager:
    def __init__(self, responders, universe=8, fixtures=None):
        self.device = SimpleNamespace(key="case:02309643", title="ENTTEC DMX USB Pro",
                                      port="/dev/cu.usbserial-EN489643", rdm_responders=tuple(responders),
                                      rdm_details={})
        self.assignments = {universe: SimpleNamespace(key=self.device.key)}
        self.fixtures = fixtures or {}

    def request_inspect(self, key, uid):
        """Answer from simulated responders, as the worker thread would."""
        from rdm_discovery import RdmDiscovery, SimulatedRdmBus
        from rdm_fixture_info import inspect_fixture
        bus = SimulatedRdmBus({uid: self.fixtures[uid]})
        client = RdmDiscovery(0x454E12345678, bus.exchange)
        report = dict(inspect_fixture(client, uid, client.device_info(uid)), state="done")
        self.device.rdm_details = dict(self.device.rdm_details, **{f"{uid >> 32:04X}:{uid & 0xFFFFFFFF:08X}": report})

    def snapshot(self):
        return 1, [self.device], self.assignments, None


@unittest.skipIf(tk is None, "Tk not available")
class RdmImportDialogTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"No display: {exc}")
        self.root.withdraw()
        ttk.Style(self.root).configure("Hw.Treeview", rowheight=24)
        self.folder = __import__("tempfile").TemporaryDirectory()
        self.patch = EnterprisePatch()
        self.app = SimpleNamespace(r=self.root, patch=self.patch, positions={}, armed=False, bench_connected=False,
                                   command_allowed=lambda command: True, set_black=lambda value: None,
                                   refresh_table=lambda: None, patch_workspace=None,
                                   operators=SimpleNamespace(session=("admin", "Administrator", 0)))
        patcher = mock.patch("profile_library.user_directory", return_value=__import__("pathlib").Path(self.folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.root.destroy()
        self.folder.cleanup()

    def test_bulk_import_then_confirm_mapping(self):
        from rdm_import_workspace import open_mapping_review, open_rdm_import
        save_profile(profile_for_rdm(WASH, RIG[0]), self.folder.name)
        window = open_rdm_import(self.app, FakeManager(RIG))
        self.root.update()
        state = window.rdm_import_state
        self.assertEqual(len(state["rows"]), 8)
        self.assertTrue(all(row.ready for row in state["rows"]))
        window.table.selection_set(window.table.get_children())
        buttons = window.buttons
        # The universe came from the interface's Hardware Manager assignment.
        with mock.patch("rdm_import_workspace.messagebox.askyesno", side_effect=[True, False]):
            buttons["Import selected into patch"].invoke()
        self.assertEqual(len(self.patch.fixtures), 8)
        self.assertEqual({f.universe for f in self.patch.fixtures.values()}, {8})
        self.assertEqual(len(mapping_problems(self.patch)), 8)
        window.destroy()

        review = open_mapping_review(self.app)
        self.root.update()
        review.table.selection_set(review.table.get_children())
        self.root.update()
        self.assertEqual(len(review.chart.get_children()), 19)
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            review.buttons["Confirm mapping for selected…"].invoke()
        self.assertEqual(mapping_problems(self.patch), [])
        self.assertEqual({r["confirmed"]["by"] for r in rdm_records(self.patch).values()}, {"admin"})

    def test_select_all_ready_selects_everything_when_nothing_is_ready(self):
        from rdm_import_workspace import open_rdm_import
        window = open_rdm_import(self.app, FakeManager(RIG))
        self.root.update()
        window.buttons["Select all ready"].invoke()
        self.assertEqual(len(window.table.selection()), 8)            # none ready: all selected
        window.table.selection_set(())
        self.assertTrue(window.table.bind("<Control-a>"))                # ⌘A on macOS, Ctrl+A elsewhere
        self.assertEqual(window.select_all(), "break")
        self.assertEqual(len(window.table.selection()), 8)

    def test_no_profile_rows_are_not_importable(self):
        from rdm_import_workspace import open_rdm_import
        window = open_rdm_import(self.app, FakeManager(RIG))
        self.root.update()
        self.assertEqual({row.status for row in window.rdm_import_state["rows"]}, {"Needs a verified profile"})

    def test_confirmation_refused_without_hardware_permission(self):
        from rdm_import_workspace import open_mapping_review
        from rdm_import import apply_import, plan_import, review
        rows = review(self.patch, RIG, 8, [profile_for_rdm(WASH, RIG[0])])
        apply_import(self.patch, plan_import(self.patch, rows, [r.uid for r in rows], 8, "Wash"))
        self.app.command_allowed = lambda command: command != "hardware"
        review_window = open_mapping_review(self.app)
        self.root.update()
        review_window.table.selection_set(review_window.table.get_children())
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            review_window.buttons["Confirm mapping for selected…"].invoke()
        self.assertEqual(len(mapping_problems(self.patch)), 8)


def _newest_dialog(root, attribute):
    dialogs = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
    for widget in list(dialogs):
        dialogs.extend(w for w in widget.winfo_children() if isinstance(w, tk.Toplevel))
    found = [w for w in dialogs if hasattr(w, attribute)]
    return found[-1]


@unittest.skipIf(tk is None, "Tk not available")
class ProfileWorkflowTests(RdmImportDialogTests):
    """Create, choose (library suggestion), import a file and edit, from the import window."""

    def open(self, responders):
        from rdm_import_workspace import open_rdm_import
        window = open_rdm_import(self.app, FakeManager(responders))
        self.root.update()
        return window

    def test_create_custom_profile_applies_to_all_identical_fixtures(self):
        window = self.open(RIG)
        self.assertTrue(all("Create custom profile" in window.table.set(iid, "status")
                            for iid in window.table.get_children()))
        window.table.selection_set(window.table.get_children()[0])
        window.buttons["Create custom profile…"].invoke()
        editor = _newest_dialog(self.root, "save_button")
        self.assertEqual(len(editor.functions), 19)
        self.assertTrue(all(variable.get() == "" for variable in editor.functions))     # nothing guessed
        editor.save_button.invoke()
        self.assertIn("Missing: channel 1", editor.status.cget("text"))
        layout = sorted(WASH["channels"].items(), key=lambda item: item[1])
        for variable, (name, _offset) in zip(editor.functions, layout):
            variable.set(name)
        editor.values["reference"].set("LED WASH user manual, 19CH table")
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            editor.save_button.invoke()
        self.root.update()
        rows = window.rdm_import_state["rows"]
        self.assertTrue(all(row.ready for row in rows), [row.status for row in rows])
        saved = list(__import__("pathlib").Path(self.folder.name).glob("*.json"))
        self.assertEqual(len(saved), 1)
        window.destroy()
        again = self.open(RIG)                       # identical fixtures now match automatically
        self.assertTrue(all(row.ready and row.match == "RDM identity" for row in again.rdm_import_state["rows"]))

        again.table.selection_set(again.table.get_children()[0])
        again.buttons["Edit profile…"].invoke()
        editor = _newest_dialog(self.root, "save_button")
        self.assertEqual(editor.functions[0].get(), "Dimmer")
        self.assertIn("19CH table", editor.values["reference"].get())

    def test_library_suggestion_is_one_click_for_all_identical(self):
        glp = [dict(RIG[index], uid=f"676C:0000000{index}", manufacturer="GLP", model="impression Spot One",
                    footprint=24, address=1 + 24 * index, manufacturer_id=26476, model_id=0, personality_index=1)
               for index in range(3)]
        window = self.open(glp)
        first = window.table.get_children()[0]
        self.assertIn("Suggested: GLP impression Spot One", window.table.set(first, "profile"))
        window.table.selection_set(first)
        window.buttons["Choose profile…"].invoke()
        chooser = _newest_dialog(self.root, "tree")
        top = chooser.tree.get_children()[0]
        self.assertIn("RDM manufacturer", chooser.tree.set(top, "match"))
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            chooser.buttons["Use for all identical fixtures"].invoke()
        self.root.update()
        self.assertTrue(all(row.ready for row in window.rdm_import_state["rows"]))

    def test_lightkey_show_patched_at_the_discovered_addresses_ranks_first(self):
        from test_lightkey_import import rig_archive
        path = __import__("pathlib").Path(self.folder.name) / "show.lightkeyproj"
        path.write_bytes(rig_archive().dump())
        window = self.open([dict(r, model_id=1) for r in RIG])
        window.table.selection_set(window.table.get_children()[0])
        window.buttons["Choose profile…"].invoke()
        chooser = _newest_dialog(self.root, "tree")
        with mock.patch("profile_dialogs.filedialog.askopenfilename", return_value=str(path)):
            chooser.buttons["Import file (OFL · GDTF · QLC+ · Lightkey)…"].invoke()
        top = chooser.tree.get_children()[0]
        self.assertIn("patched at this address", chooser.tree.set(top, "match"))
        self.assertEqual(chooser.tree.set(top, "model"), "Wash 19")
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            chooser.buttons["Use for all identical fixtures"].invoke()
        self.root.update()
        rows = window.rdm_import_state["rows"]
        self.assertTrue(all(row.ready for row in rows))
        self.assertEqual(rows[0].profile["channels"]["Dimmer"], 7)

    def test_lightkey_import_review_and_correction_for_all_eight(self):
        """Lightkey show -> all eight imported at their RDM addresses -> review shows documented ranges
        and protected channels -> a physically found correction applies to all eight."""
        from test_lightkey_import import rig_archive
        from rdm_import_workspace import open_mapping_review
        path = __import__("pathlib").Path(self.folder.name) / "show.lightkeyproj"
        path.write_bytes(rig_archive().dump())
        rig = [dict(r, model_id=1) for r in RIG]
        window = self.open(rig)
        window.table.selection_set(window.table.get_children()[0])
        window.buttons["Choose profile…"].invoke()
        chooser = _newest_dialog(self.root, "tree")
        with mock.patch("profile_dialogs.filedialog.askopenfilename", return_value=str(path)):
            chooser.buttons["Import file (OFL · GDTF · QLC+ · Lightkey)…"].invoke()
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            chooser.buttons["Use for all identical fixtures"].invoke()
        self.root.update()
        window.buttons["Select all ready"].invoke()
        with mock.patch("rdm_import_workspace.messagebox.askyesno", side_effect=[True, False]):
            window.buttons["Import selected into patch"].invoke()
        addresses = sorted(f.address for f in self.patch.fixtures.values())
        self.assertEqual(addresses, [r["address"] for r in rig])
        window.destroy()

        review = open_mapping_review(self.app)
        self.root.update()
        first = review.table.get_children()[0]
        review.table.selection_set(first)
        self.root.update()
        rows = {review.chart.item(i, "text"): review.chart.item(i, "values") for i in review.chart.get_children()}
        self.assertEqual(len(rows), 19)
        self.assertEqual(str(rows["Pan"][2]), "Controlled")
        self.assertEqual(str(rows["Static Effect"][2]), "Held at safe value")
        self.assertEqual(str(rows["Static Effect"][3]), "0–127 Static Effect")
        self.assertIn("245–255 Reset", str(rows["Reset Zoom / Reset"][3]))
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            review.buttons["Confirm mapping for selected…"].invoke()
        self.assertEqual(len(mapping_problems(self.patch)), 7)

        # Physical finding: channels 9-11 are red, green, blue; channel 8 and white are not established.
        review.buttons["Correct channel mapping…"].invoke()
        editor = _newest_dialog(self.root, "save_button")
        for channel, function in ((8, "No function"), (9, "Red"), (10, "Green"), (11, "Blue")):
            editor.functions[channel - 1].set(function)
        editor.values["reference"].set("Lightkey profile, colours corrected by physical test")
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            editor.save_button.invoke()
        self.root.update()
        fixtures = self.patch.fixtures.values()
        self.assertEqual(sorted(f.address for f in fixtures), [r["address"] for r in rig])
        self.assertTrue(all(f.channels["Red"] == 9 and f.channels["Green"] == 10 and f.channels["Blue"] == 11
                            and "White" not in f.channels and f.channels["No function (ch 8)"] == 8
                            and f.channels["Dimmer"] == 7 for f in fixtures))
        self.assertEqual(len(mapping_problems(self.patch)), 8)            # every mapping must be confirmed again
        records = rdm_records(self.patch)
        ranges = next(iter(records.values()))["ranges"]
        self.assertEqual(ranges["13"], [[0, 127, "Static Effect"]])         # unchanged channels keep their ranges
        self.assertNotIn("9", ranges)                                        # reassigned channels do not
        review.table.selection_set(review.table.get_children())
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            review.buttons["Confirm mapping for selected…"].invoke()
        self.assertEqual(mapping_problems(self.patch), [])
        review.destroy()

        again = self.open(rig)                       # the correction is used for future imports
        self.assertTrue(all(row.match == "RDM identity" and row.profile["channels"]["Red"] == 9
                            for row in again.rdm_import_state["rows"]))

    def test_correction_refused_while_output_is_armed(self):
        from rdm_import_workspace import open_mapping_review
        from rdm_import import apply_import, plan_import, review
        rows = review(self.patch, RIG, 8, [profile_for_rdm(WASH, RIG[0])])
        apply_import(self.patch, plan_import(self.patch, rows, [r.uid for r in rows], 8, "Wash"))
        self.app.armed = True
        window = open_mapping_review(self.app)
        self.root.update()
        window.table.selection_set(window.table.get_children()[0])
        with mock.patch("rdm_import_workspace.messagebox.showerror") as error:
            window.buttons["Correct channel mapping…"].invoke()
        self.assertIn("Disarm", error.call_args[0][1])

    def test_chooser_imports_a_qlc_plus_file(self):
        from test_fixture_profiles import QXF
        path = __import__("pathlib").Path(self.folder.name) / "par.qxf"
        path.write_text(QXF, encoding="utf-8")
        pars = [dict(RIG[index], uid=f"0123:0000000{index}", manufacturer="QCo", model="Par 7", footprint=7,
                     address=1 + 7 * index, manufacturer_id=0x0123, model_id=5) for index in range(2)]
        window = self.open(pars)
        window.table.selection_set(window.table.get_children()[0])
        window.buttons["Choose profile…"].invoke()
        chooser = _newest_dialog(self.root, "tree")
        with mock.patch("profile_dialogs.filedialog.askopenfilename", return_value=str(path)):
            chooser.buttons["Import file (OFL · GDTF · QLC+ · Lightkey)…"].invoke()
        top = chooser.tree.get_children()[0]
        self.assertEqual(chooser.tree.set(top, "source"), "Imported file")
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            chooser.buttons["Use for all identical fixtures"].invoke()
        self.root.update()
        self.assertTrue(all(row.ready for row in window.rdm_import_state["rows"]))


@unittest.skipIf(tk is None, "Tk not available")
class FixtureReportTests(RdmImportDialogTests):
    def responders(self):
        from test_rdm_import import responder
        return [responder(address, uid=f"009B:0000000{index}", model_id=1) for index, address in
                enumerate((1, 20, 39))]

    def open_report(self, fixture):
        from rdm_import_workspace import open_rdm_import
        responders = self.responders()
        fixtures = {r["uid_value"]: dict(fixture, address=r["address"]) for r in responders}
        window = open_rdm_import(self.app, FakeManager(responders, fixtures=fixtures))
        self.root.update()
        window.table.selection_set(window.table.get_children()[0])
        window.buttons["Read channels from fixture (RDM)…"].invoke()
        self.root.update()
        report = _newest_dialog(self.root, "show")
        self.root.after(50)
        for _ in range(5):
            self.root.update()
        return window, report

    def test_fixture_that_describes_its_channels_becomes_a_profile_for_all(self):
        from test_rdm_fixture_info import BASE, SLOTS
        window, report = self.open_report(dict(BASE, slots=SLOTS, supported_parameters=[0x0120, 0x0121, 0x0122]))
        self.assertFalse(report.buttons["Review and save as profile…"].instate(["disabled"]))
        report.buttons["Review and save as profile…"].invoke()
        editor = _newest_dialog(self.root, "save_button")
        self.assertEqual([variable.get() for variable in editor.functions][:6],
                         ["Pan", "PanFine", "Tilt", "TiltFine", "MovementSpeed", "Dimmer"])
        self.assertIn("Read from the fixture by RDM", editor.values["reference"].get())
        with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
            editor.save_button.invoke()
        self.root.update()
        self.assertTrue(all(row.ready for row in window.rdm_import_state["rows"]))

    def test_fixture_that_only_names_its_channels_leaves_functions_to_the_operator(self):
        from test_rdm_fixture_info import BASE, JIAWEI_SUPPORTED, PRIMARY
        slots = [(PRIMARY, 0xFFFF, f"Test name {n}", 0) for n in range(1, 20)]
        window, report = self.open_report(dict(BASE, supported_parameters=JIAWEI_SUPPORTED, slots=slots,
                                               nack_unknown=True))
        self.assertTrue(report.buttons["Review and save as profile…"].instate(["disabled"]))
        button = report.buttons["Create profile from the fixture's channel names…"]
        self.assertFalse(button.instate(["disabled"]))
        button.invoke()
        editor = _newest_dialog(self.root, "save_button")
        self.assertEqual(editor.hints[:2], ["Test name 1", "Test name 2"])
        self.assertTrue(all(variable.get() == "" for variable in editor.functions))     # nothing decided for you
        self.assertIn("SLOT_DESCRIPTION", editor.values["reference"].get())

    def test_answers_without_names_keep_the_names_button_disabled(self):
        from test_rdm_fixture_info import BASE, JIAWEI_SUPPORTED, PRIMARY
        slots = [(PRIMARY, 0xFFFF, "", 0) for _ in range(19)]
        _window, report = self.open_report(dict(BASE, supported_parameters=JIAWEI_SUPPORTED, slots=slots,
                                                nack_unknown=True))
        self.assertTrue(report.buttons["Create profile from the fixture's channel names…"].instate(["disabled"]))
        self.assertIn("SLOT_DESCRIPTION [00 00]", report.raw.get("1.0", "end"))

    def test_fixture_that_does_not_describe_its_channels_reports_why(self):
        from test_rdm_fixture_info import BASE
        _window, report = self.open_report(dict(BASE, nack_unknown=True))
        self.assertTrue(report.buttons["Review and save as profile…"].instate(["disabled"]))
        self.assertEqual(report.state["report"]["parameters"]["SLOT_INFO"],
                         "Not supported: unknown parameter (NR_UNKNOWN_PID)")


@unittest.skipIf(tk is None, "Tk not available")
class HardwareImportButtonTests(unittest.TestCase):
    """Regression: the Hardware page left Import into patch… disabled after start-up."""

    def test_import_button_follows_rdm_results(self):
        import tempfile, time
        from pathlib import Path
        from hardware_workspace import build_hardware_manager
        from usb_dmx import AssignmentStore, CONNECTED, Device, HardwareManager
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"No display: {exc}")
        self.addCleanup(root.destroy)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        manager = HardwareManager(lister=lambda: [], store=AssignmentStore(Path(folder.name) / "usb.json"))
        app = SimpleNamespace(r=root, patch=EnterprisePatch(), installation_active=False, armed=False,
                              bench_connected=False, command_allowed=lambda *a, **k: True,
                              operator_accounts=lambda: None, set_black=lambda *a, **k: None)
        page = ttk.Frame(root)
        page.pack(fill="both", expand=True)
        build_hardware_manager(page, app, manager=manager)
        root.update()
        button = next(w for w in _walk(page) if isinstance(w, ttk.Button) and w.cget("text") == "Import into patch…")

        def show(device):
            with manager.lock:
                manager.devices = {device.key: device}
                manager.version += 1
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                root.update()
                time.sleep(.05)

        base = dict(port="/dev/test", manufacturer="ENTTEC", model="DMX USB Pro", family="Widget Pro protocol",
                    case_serial="02309643", firmware="2.4", drivers=("ENTTEC",), driver="ENTTEC",
                    rdm="Supported", identified=True, status=CONNECTED)
        show(Device(**base, rdm_scan="0 RDM devices found"))
        self.assertTrue(button.instate(["disabled"]))
        show(Device(**base, rdm_responders=tuple(RIG), rdm_scan="8 RDM devices found"))
        self.assertFalse(button.instate(["disabled"]), "Import into patch… must be usable after discovery")


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


if __name__ == "__main__":
    unittest.main()
