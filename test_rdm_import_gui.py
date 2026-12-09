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
    def __init__(self, responders, universe=8):
        self.device = SimpleNamespace(key="case:02309643", title="ENTTEC DMX USB Pro",
                                      port="/dev/cu.usbserial-EN489643", rdm_responders=tuple(responders))
        self.assignments = {universe: SimpleNamespace(key=self.device.key)}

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
