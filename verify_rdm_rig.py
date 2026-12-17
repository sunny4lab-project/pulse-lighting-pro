"""Rehearse the eight-fixture RDM acceptance rig in the real console (simulated hardware).

Modelled on the physical discovery of 2026-12-08 (eight RDM fixtures, 19 channels,
universe 8 on an ENTTEC DMX USB Pro). Nothing here is specific to that manufacturer:
the fixtures come in through the generic RDM import, and the 19-channel layout below
is a TEST layout, not any manufacturer's chart. The real chart must come from the
fixture's manual and be confirmed in the app before physical output.

Checks: RDM import with automatic profile matching and group creation; the channel
mapping gate; one shared output review for identical fixtures; individual and group
control of intensity, colour and movement; movement, colour and intensity effects;
scene store and recall; blackout; and the DMX bytes written to a mocked USB widget.
"""
import os
import sys
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace
from unittest import mock

os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pulse-rig-")   # never touch real preferences

from enterprise_console import EnterpriseConsole                       # noqa: E402
from hardware_drivers import EnttecUsbProDriver                         # noqa: E402
from installation_output import Installation, InstallationOutput       # noqa: E402
from output_transport import UsbOutput                                  # noqa: E402
from profile_library import profile_for_rdm, save_profile, user_directory  # noqa: E402
from rdm_import import mapping_problems                                 # noqa: E402

UNIVERSE = 8
ADDRESSES = (1, 20, 39, 58, 77, 96, 115, 134)
TEST_LAYOUT = {"manufacturer": "Rig test", "model": "Moving wash 19", "footprint": 19,
               "documentation": "Generic test layout for rehearsal only",
               "channels": {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "MovementSpeed": 5, "Dimmer": 6,
                            "Strobe": 7, "Red": 8, "Green": 9, "Blue": 10, "White": 11, "Zoom": 12,
                            "Color macro": 13, "Auto program": 14, "Program speed": 15, "Sound": 16,
                            "Reset": 17, "Aux 18": 18, "Aux 19": 19}}
TRANSMITTED = ("Dimmer", "Pan", "Tilt", "Red", "Green", "Blue", "White", "Zoom", "Strobe", "MovementSpeed")
PROFILE = TEST_LAYOUT


def operator_profile(path):
    """The 19-channel profile from an operator's file (Lightkey, OFL, GDTF, QLC+ or Pulse JSON),
    preferring one the file patches at the rig's addresses. Used for a local rehearsal only."""
    from fixture_formats import read_profile_file
    items, _skipped = read_profile_file(path)
    fitting = [item for item in items if item["profile"]["footprint"] == 19]
    require(fitting, f"{path} has no 19-channel profile")
    fitting.sort(key=lambda item: [use["address"] for use in item["meta"].get("patched", [])] != list(ADDRESSES))
    return fitting[0]["profile"]


def transmitted():
    return tuple(name for name in TRANSMITTED if name in PROFILE["channels"])


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def responders():
    rows = []
    for index, address in enumerate(ADDRESSES):
        uid = 0x0F0F00000100 + index            # test manufacturer 0F0F, no real fixture
        rows.append({"uid": f"{uid >> 32:04X}:{uid & 0xFFFFFFFF:08X}", "manufacturer": "Rig test",
                     "model": "Moving wash", "address": address, "footprint": 19, "personality": "1/2",
                     "software": "1.0", "uid_value": uid, "manufacturer_id": uid >> 32, "model_id": 0x0042,
                     "personality_index": 1, "personality_count": 2})
    return rows


class FakeManager:
    def __init__(self):
        self.device = SimpleNamespace(key="case:TEST0001", title="USB DMX interface", port="/dev/test-usb",
                                      rdm_responders=tuple(responders()))

    def snapshot(self):
        return 1, [self.device], {UNIVERSE: SimpleNamespace(key=self.device.key)}, None

    def routes(self):
        return {str(UNIVERSE): {"protocol": "ENTTEC", "port": "/dev/test-usb", "case_serial": "00000001",
                                "firmware": "2.4"}}, {}


def review_answers(calls):
    def answer(title, prompt, initialvalue="", parent=None, **_):
        calls.append(title)
        if title in ("Fixture manufacturer", "Fixture model", "Reviewed channel chart"):
            return initialvalue or "Rig test"
        if title == "Physical attributes":
            return ",".join(transmitted())
        if title == "Reviewed channel range":
            attribute = prompt.split("·")[1].split("\n")[0].strip()
            return {"Pan": "0,65535", "Tilt": "4096,61439", "Strobe": "0,200"}.get(attribute, "0,255")
        raise AssertionError(f"Unexpected review question {title!r}")
    return answer


def slot(frames, name, app, attribute):
    fixture = app.patch.fixtures[name]
    return frames[fixture.universe][fixture.address + fixture.channels[attribute] - 2]


def verify():
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda _kind, error, _trace: errors.append(error)
    app = EnterpriseConsole(root)
    app.command_allowed = lambda command, **_: True      # a signed-in Administrator
    app.operators.session = ("rig-admin", "Administrator", time.monotonic())
    manager = FakeManager()
    app.hardware = manager
    root.update()

    # 1. RDM import with automatic profile matching and group creation ----------------
    save_profile(profile_for_rdm(PROFILE, manager.device.rdm_responders[0]), user_directory())
    from rdm_import_workspace import open_mapping_review, open_rdm_import
    window = open_rdm_import(app, manager)
    root.update()
    rows = window.rdm_import_state["rows"]
    require(len(rows) == 8 and all(row.ready and row.match == "RDM identity" for row in rows),
            "Every discovered fixture should match the saved profile automatically")
    require(window.universe_var.get() == str(UNIVERSE), "Universe should come from the interface assignment")
    window.group_var.set("Wash")
    window.table.selection_set(window.table.get_children())
    with mock.patch("rdm_import_workspace.messagebox.askyesno", side_effect=[True, False]):
        window.buttons["Import selected into patch"].invoke()
    window.destroy()
    names = app.patch.group("Wash")
    require(len(names) == 8, "Bulk import should create the Wash group with eight fixtures")
    require([app.patch.fixtures[n].address for n in sorted(names, key=lambda n: app.patch.fixtures[n].address)]
            == list(ADDRESSES), "Fixtures should sit at their discovered addresses")
    require("Wash" in app.groups.cget("values"), "The new group should be offered to the programmer")
    print(f"Imported 8 RDM fixtures into group Wash on universe {UNIVERSE}, profile matched automatically")

    # 2. Channel mapping gate ---------------------------------------------------------
    try:
        Installation(app.patch, {"fixtures": [], "routes": {}})
        raise AssertionError("Physical output must be refused before the mapping is confirmed")
    except ValueError as exc:
        require("Confirm the channel mapping" in str(exc), f"Unexpected refusal: {exc}")
    review = open_mapping_review(app)
    root.update()
    review.table.selection_set(review.table.get_children())
    with mock.patch("rdm_import_workspace.messagebox.askyesno", return_value=True):
        review.buttons["Confirm mapping for selected…"].invoke()
    review.destroy()
    require(mapping_problems(app.patch) == [], "All eight mappings should be confirmed")
    print("Physical output refused until the channel mapping was confirmed; confirmed by rig-admin")

    # 3. One output review for eight identical fixtures --------------------------------
    from installation_configuration import configure_installation
    calls = []
    from safe_frame import scripted_review
    safe = [0] * 19
    for axis in ("Pan", "Tilt"):            # pan and tilt centred, everything else from the chart
        safe[PROFILE["channels"][axis] - 1] = 128
    with mock.patch("installation_configuration.simpledialog.askstring", side_effect=review_answers(calls)), \
            mock.patch("installation_configuration.review_safe_frame", scripted_review(safe, calls)), \
            mock.patch("installation_configuration.messagebox.askyesno", return_value=True):
        config = configure_installation(root, app.patch, manager)
    require(len(config["fixtures"]) == 8, "Every fixture needs a reviewed entry")
    plan = Installation(app.patch, config)
    print(f"Output review for 8 identical fixtures took {len(calls)} answers (one fixture's review, shared)")

    # Imported fixtures start at zero; tilt 0 is outside this review, so output refuses it.
    try:
        plan.snapshot(app)
        raise AssertionError("A programmer value outside the reviewed range must be refused")
    except ValueError as exc:
        require("outside the reviewed range" in str(exc), f"Unexpected refusal: {exc}")
    app.target.set("Wash")                                  # home the group inside the review
    app.program_attributes({"Pan": 32768, "Tilt": 32768})     # programmer positions are 16-bit
    print("Unhomed tilt (0) refused by the review; group homed to the centre of pan and tilt")

    # 4. Individual control ------------------------------------------------------------
    app.set_black(False)
    first, third = sorted(names, key=lambda n: app.patch.fixtures[n].address)[0], \
        sorted(names, key=lambda n: app.patch.fixtures[n].address)[2]
    app.choose_programmer_fixture(third)
    app.program_attributes({"Dimmer": 255, "Blue": 200})
    frames = plan.plan.encode(plan.snapshot(app))
    require(slot(frames, third, app, "Dimmer") == 255 and slot(frames, third, app, "Blue") == 200,
            "Individual control did not reach the third fixture")
    require(all(slot(frames, n, app, "Dimmer") == 0 for n in names if n != third),
            "Individual control leaked to other fixtures")
    print(f"Individual: {third} dimmer 255 at slot {app.patch.fixtures[third].address + 5}, others 0")

    # 5. Group control: intensity, colour, movement -----------------------------------
    app.programmer_selected.set(False)
    app.group_selection = None
    app.target.set("Wash")
    app.program_attributes({"Dimmer": 180, "Red": 255, "Green": 40, "Zoom": 90,
                            **({"White": 10} if "White" in PROFILE["channels"] else {})})
    app.program_attributes({"Pan": 40000, "Tilt": 30000})
    snap = plan.snapshot(app)
    frames = plan.plan.encode(snap)
    require(all(slot(frames, n, app, "Dimmer") == 180 and slot(frames, n, app, "Red") == 255
                and slot(frames, n, app, "Zoom") == 90 for n in names), "Group intensity/colour missed a fixture")
    pans = {snap[n]["Pan"] for n in names}
    require(pans == {40000}, "Group movement should move all eight together")
    service = [channel for channel in PROFILE["channels"]
               if channel not in transmitted() and channel not in ("PanFine", "TiltFine", "DimmerFine")]
    require(service and all(slot(frames, n, app, channel) == 0 for n in names for channel in service),
            "Service channels must stay at their safe values")
    print("Group: intensity, colour, zoom and pan/tilt reached all eight; service channels held at safe values")

    # 6. Effects: movement, colour, intensity ------------------------------------------
    def sample(seconds):
        # Quick effects are Effects Engine layers: they fade in over a second of real time.
        end, result = time.monotonic() + seconds, None
        while time.monotonic() < end:
            result = plan.snapshot(app)
            time.sleep(.02)
        return result

    app.pattern.set("Circle")
    moved = sample(1.3)
    require(any(moved[n]["Pan"] != snap[n]["Pan"] for n in names), "Movement effect did not move the fixtures")
    require(all(4096 <= moved[n]["Tilt"] <= 61439 for n in names), "Movement left the reviewed tilt range")
    app.pattern.set("Static")
    app.preview_effect_name = "Rainbow"
    colours = sample(1.3)
    require(len({(colours[n]["Red"], colours[n]["Green"], colours[n]["Blue"]) for n in names}) > 1,
            "Colour effect should spread across the eight fixtures")
    app.preview_effect_name = "Pulse"
    dimmers = set()
    sample(1.1)
    for _ in range(4):
        dimmers.add(sample(.3)[first]["Dimmer"])
    require(len(dimmers) > 1, "Intensity effect did not change the dimmer")
    app.preview_effect_name = None
    print("Effects: circle movement, rainbow colour and pulse intensity resolved for all eight")

    # 7. Scenes: store and recall ------------------------------------------------------
    app.bank.set(1)
    app.store(0)
    app.program_attributes({"Red": 0, "Blue": 255})
    app.fade_seconds.set(0)
    app.fade_out_seconds.set(0)
    app.go_cue((1, 0))
    app.advance_transition()
    kept = plan.snapshot(app)
    require(all(kept[n]["Blue"] == 255 for n in names if n != third),
            "GO must keep the operator's programmer overrides until Release")
    require(app.release_overrides() > 0, "Release found no overrides")
    app.advance_transition()
    recalled = plan.snapshot(app)
    require(all(recalled[n]["Red"] == 255 and recalled[n]["Blue"] == 0 for n in names if n != third),
            "Release did not restore the stored look")
    print("Scene: stored in executor 1.0; GO kept the programmer override, Release restored all eight")

    # 8. Blackout, and the bytes on a (mocked) USB widget ------------------------------
    written = []

    class Port:
        def write(self, data):
            written.append(bytes(data))
            return len(data)

        def close(self):
            pass

    port = Port()
    with mock.patch.object(EnttecUsbProDriver, "open", classmethod(lambda cls, route, u: (UsbOutput(port, u), port))):
        output = InstallationOutput(plan)
    try:
        output.arm(confirm_simulated=True)
        output.release_blackout(confirm_simulated=True)
        live = plan.snapshot(app)
        output.submit(live)
        expected = bytes(plan.plan.encode(live)[UNIVERSE][:153])
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and not any(w[5:5 + 153] == expected for w in written):
            time.sleep(.02)
        require(any(w[5:5 + 153] == expected for w in written), "USB widget never carried the rig frame")
        app.patch.blackout = True
        dark = plan.snapshot(app)
        require(all(dark[n]["Dimmer"] == 0 for n in names), "Blackout must zero every dimmer")
    finally:
        output.close()
    print("USB widget carried the universe-8 frame for all eight; blackout zeroed every dimmer")
    require(not errors, f"Tk callback errors: {errors}")
    root.destroy()


if __name__ == "__main__":
    # Optional: --profile FILE rehearses with the operator's own chart (e.g. a Lightkey project).
    if "--profile" in sys.argv:
        PROFILE = operator_profile(sys.argv[sys.argv.index("--profile") + 1])
        print(f"Using {PROFILE['manufacturer']} {PROFILE['model']} from the operator's file")
    verify()
    print("RDM acceptance rig rehearsal passed (simulated hardware, "
          + ("operator's channel chart)" if PROFILE is not TEST_LAYOUT else "test channel layout)"))
    sys.exit(0)
