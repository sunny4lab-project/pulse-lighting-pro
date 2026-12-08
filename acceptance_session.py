"""Supervised hardware acceptance session (no Tk).

Guides the checklist in docs/release/HARDWARE_ACCEPTANCE_CHECKLIST.md for any
interface or network node that Hardware Manager has identified. The session never
arms or sends output. While it is open, Installation Output refuses to arm until a
supervisor has recorded authorisation for the armed steps (section C). Detection
evidence is captured from Hardware Manager; every Pass/Fail is the operator's.
"""
from dataclasses import dataclass, field
import json
import time

PASS, FAIL, NA = "Pass", "Fail", "N/A"
RESULTS = (PASS, FAIL, NA)


@dataclass(frozen=True)
class Step:
    id: str
    section: str
    title: str
    expected: str


STEPS = (
    Step("A1", "A", "Detect the interface", "Listed within seconds with port, manufacturer, model and protocol family."),
    Step("A2", "A", "Confirm identity", "Case serial and firmware match the label or vendor tool (widget interfaces); "
                                        "USB serial shown (raw FTDI); node IP and name (network)."),
    Step("A3", "A", "Driver selection", "The expected driver is selected automatically; unsupported devices say so."),
    Step("A4", "A", "Connect and disconnect", "Connected with a heartbeat (widget) or port open (raw FTDI); "
                                              "Disconnect returns to Not connected."),
    Step("A5", "A", "Unplug and replug", "Unplugged is shown; after replugging the assignment follows the interface."),
    Step("A6", "A", "Network node (Art-Net / sACN only)", "Node listed with its output universes, or added by IP."),
    Step("B1", "B", "Patch the documented fixture", "Footprint at the real address and mode, no conflicts."),
    Step("B2", "B", "Assign the universe", "Universe routing shows Ready for the fixture's universe."),
    Step("B3", "B", "RDM discovery (supported interfaces and fixtures only)",
         "UID, model, address and footprint match the fixture menu; unsupported interfaces offer no discovery."),
    Step("B4", "B", "Configure Installation Output", "Routes come from Hardware Manager; safe values and ranges "
                                                     "entered from the fixture manual."),
    Step("B5", "B", "Live preflight", "Show Control preflight passes except where expected."),
    Step("C1", "C", "Arm from blackout", "Armed; fixture stays dark; Hardware shows In use by output with a write rate."),
    Step("C2", "C", "Dimmer", "Fixture intensity follows the programmer."),
    Step("C3", "C", "Shutter and strobe", "Open, close and strobe as the fixture chart says."),
    Step("C4", "C", "Pan and tilt", "Moves to the expected positions; fine channels are smooth."),
    Step("C5", "C", "Colour", "Wheel or RGB/CMY colours match the programmer."),
    Step("C6", "C", "Gobo and prism (where fitted)", "Correct slots and rotation."),
    Step("C7", "C", "Cue playback", "Three or more cues with fades reproduce correctly."),
    Step("C8", "C", "Emergency blackout", "Immediate blackout of the fixture."),
    Step("C9", "C", "Signal loss", "Output fault shown, GO paused, physical-output-unknown banner; fixture follows "
                                   "its own DMX-loss setting."),
    Step("C10", "C", "Recovery and explicit re-arm", "Output stays disarmed after reconnecting; re-arm from blackout "
                                                     "is required."),
    Step("C11", "C", "Disarm", "Output stops and Hardware gets the port back."),
)
STEP_BY_ID = {step.id: step for step in STEPS}


@dataclass
class Record:
    result: str
    observed: str
    operator: str
    recorded: str
    evidence: dict = field(default_factory=dict)


class AcceptanceSession:
    def __init__(self, *, engineer, interface_key, interface_summary, fixture="", clock=time.time):
        if not str(engineer).strip():
            raise ValueError("Enter the supervising engineer's name")
        if not interface_key:
            raise ValueError("Choose an identified interface or network node")
        self.engineer = str(engineer).strip()
        self.interface_key = interface_key
        self.interface_summary = dict(interface_summary)
        self.fixture = str(fixture).strip()
        self.clock = clock
        self.started = self._stamp()
        self.records = {}
        self.authorization = None
        self.closed = None

    def _stamp(self):
        return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(self.clock()))

    @property
    def armed_steps_authorized(self):
        return self.authorization is not None

    def blocks_arming(self):
        """True while this open session has no supervisor authorisation for armed output."""
        return self.closed is None and not self.armed_steps_authorized

    def authorize_armed_steps(self, supervisor, operator):
        if self.closed is not None:
            raise ValueError("The session is closed")
        if not str(supervisor).strip():
            raise ValueError("Enter the supervisor authorising the armed steps")
        missing = [s.id for s in STEPS if s.section in "AB" and s.id not in self.records]
        if missing:
            raise ValueError("Record sections A and B first: " + ", ".join(missing))
        failed = [s.id for s in STEPS if s.section in "AB" and self.records[s.id].result == FAIL]
        if failed:
            raise ValueError("Resolve failed steps before armed testing: " + ", ".join(failed))
        self.authorization = {"supervisor": str(supervisor).strip(), "operator": operator, "time": self._stamp()}

    def record(self, step_id, result, observed, operator, evidence=None):
        if self.closed is not None:
            raise ValueError("The session is closed")
        step = STEP_BY_ID.get(step_id)
        if step is None:
            raise ValueError("Unknown step")
        if result not in RESULTS:
            raise ValueError("Choose Pass, Fail or N/A")
        if step.section == "C" and not self.armed_steps_authorized:
            raise PermissionError("Armed steps need the supervisor's authorisation first")
        if result in (FAIL, NA) and not str(observed).strip():
            raise ValueError("Describe what was observed")
        self.records[step_id] = Record(result, str(observed).strip(), operator, self._stamp(), dict(evidence or {}))

    def progress(self):
        done = len(self.records)
        return done, len(STEPS)

    def outcome(self):
        if any(r.result == FAIL for r in self.records.values()):
            return "Failed"
        if len(self.records) < len(STEPS):
            return "Incomplete"
        return "All steps recorded without failures"

    def close(self):
        self.closed = self._stamp()

    def to_dict(self):
        return {
            "kind": "Pulse Lighting Pro supervised hardware acceptance",
            "engineer": self.engineer, "fixture": self.fixture, "interface_key": self.interface_key,
            "interface": self.interface_summary, "started": self.started, "closed": self.closed,
            "armed_steps_authorization": self.authorization, "outcome": self.outcome(),
            "steps": [{"id": s.id, "section": s.section, "title": s.title, "expected": s.expected,
                       **({"result": r.result, "observed": r.observed, "operator": r.operator,
                           "recorded": r.recorded, "evidence": r.evidence} if (r := self.records.get(s.id))
                          else {"result": None})} for s in STEPS],
            "note": "Results are the supervising engineer's observations of physical hardware.",
        }

    def to_markdown(self):
        data = self.to_dict()
        lines = ["# Hardware acceptance record", "",
                 f"- Engineer: {data['engineer']}", f"- Fixture: {data['fixture'] or '—'}",
                 f"- Interface: {json.dumps(data['interface'], sort_keys=True)}",
                 f"- Started: {data['started']} · Closed: {data['closed'] or 'open'}",
                 f"- Armed steps authorised: " + (f"{data['armed_steps_authorization']['supervisor']} at "
                                                  f"{data['armed_steps_authorization']['time']}"
                                                  if data["armed_steps_authorization"] else "no"),
                 f"- Outcome: {data['outcome']}", "", "| Step | Title | Result | Observed |", "|---|---|---|---|"]
        for step in data["steps"]:
            observed = (step.get("observed") or "").replace("|", "/").replace("\n", " ")
            lines.append(f"| {step['id']} | {step['title']} | {step['result'] or 'not recorded'} | {observed} |")
        return "\n".join(lines) + "\n"


def interface_choices(report):
    """[(key, label, summary)] for identified interfaces and network nodes in a manager report."""
    choices = []
    for device in report.get("usb_interfaces", []):
        if device.get("identified") and device.get("present"):
            key = ("case:" + device["case_serial"]) if device.get("case_serial") else (
                "usb:" + device["usb_serial"] if device.get("usb_serial") else "port:" + device["port"])
            label = f"{device['manufacturer']} {device['model']} · {device['port']}".strip()
            choices.append((key, label, {k: device.get(k) for k in ("port", "manufacturer", "model", "family",
                                                                     "case_serial", "usb_serial", "firmware", "driver",
                                                                     "rdm")}))
    for node in report.get("network_nodes", []):
        key = f"net:{node['protocol']}:{node['host']}"
        choices.append((key, f"{node['protocol']} node {node['name'] or node['host']} · {node['host']}",
                        {k: node.get(k) for k in ("protocol", "host", "name", "output_universes", "source")}))
    return choices


def evidence_for(step_id, key, report):
    """Detection evidence Hardware Manager can supply for a step (never a result)."""
    device = next((d for d in report.get("usb_interfaces", [])
                   if key in (f"case:{d.get('case_serial')}", f"usb:{d.get('usb_serial')}", f"port:{d.get('port')}")),
                  None)
    node = next((n for n in report.get("network_nodes", []) if key == f"net:{n['protocol']}:{n['host']}"), None)
    subject = device or node or {}
    fields = {"A1": ("port", "manufacturer", "model", "family", "present", "host", "name"),
              "A2": ("case_serial", "usb_serial", "firmware", "usb_id", "identity_note", "host"),
              "A3": ("drivers", "driver", "driver_selected_automatically"),
              "A4": ("communication", "communication_detail"),
              "A5": ("present", "port", "communication"),
              "A6": ("protocol", "host", "name", "output_universes", "source"),
              "B3": ("rdm", "rdm_detail", "rdm_scan", "rdm_responders")}
    evidence = {name: subject[name] for name in fields.get(step_id, ()) if name in subject}
    if step_id == "B2":
        evidence["routes"] = {u: r for u, r in report.get("routes", {}).items()
                              if r.get("host") == (node or {}).get("host") or r.get("port") == (device or {}).get("port")}
    if step_id in ("C1", "C9", "C11") and "output_diagnostics" in report:
        evidence["output_diagnostics"] = report["output_diagnostics"]
    return evidence
