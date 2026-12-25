"""Guided commissioning of one fixture, then of a group, on a reviewed installation (no Tk).

A plan is built only from what the installation review allows: the attributes Installation Output
may transmit for that fixture and their reviewed ranges, and the reviewed safe frame. Every value a
step applies sits inside those ranges, so the same steps rehearse in the Visualizer (output
disarmed) and run on the real fixture once an engineer has armed Installation Output and pressed
Enable levels. Pulse never arms, never releases blackout on an armed output, and never drives a
slot the review did not allow: service channels (reset, lamp) and undocumented channels (effects
without a chart) are listed as held at their safe value, never driven.

Each recorded result says whether it was observed on physical output or in simulation; only the
operator decides Pass or Fail. Works for any manufacturer, static or moving: the steps follow the
fixture's own channel functions.
"""
from dataclasses import dataclass, field
import json
import time

PASS, FAIL, SKIP = "Pass", "Fail", "Not tested"
RESULTS = (PASS, FAIL, SKIP)
PHYSICAL, SIMULATED = "Physical output (armed, levels enabled)", "Simulated (output disarmed)"
COLOURS = ("Red", "Green", "Blue", "White", "Amber", "UV", "Cyan", "Magenta", "Yellow", "Lime")
MOVES = ("Pan", "Tilt")


@dataclass(frozen=True)
class Step:
    id: str
    category: str
    title: str
    expected: str
    values: dict = field(default_factory=dict)   # fixture -> {attribute: 8-bit programmer level}
    blackout: bool = False                        # the step is the emergency blackout itself
    held: str = ""                                # why nothing is driven (held at safe value)


def _scale(bounds, fraction):
    low, high = bounds
    return int(round(low + (high - low) * fraction))


def _level(fixture, attribute, value16):
    """Programmer levels for a reviewed value; pan/tilt ranges are 16-bit when a fine channel exists."""
    if attribute in MOVES and attribute + "Fine" in fixture.channels:
        return {attribute: value16 >> 8, attribute + "Fine": value16 & 255}
    return {attribute: max(0, min(255, value16))}


def safe_levels(fixture, entry, allowed):
    """The reviewed safe value of every transmitted attribute, as programmer levels."""
    levels = {}
    for attribute in allowed:
        offset = fixture.channels.get(attribute)
        if not offset:
            continue
        levels[attribute] = entry.safe_slots[offset - 1]
        fine = fixture.channels.get(attribute + "Fine")
        if attribute in MOVES and fine:
            levels[attribute + "Fine"] = entry.safe_slots[fine - 1]
    return levels


def light(fixture, allowed, fraction=.5):
    """Levels that make the fixture visibly emit: dimmer at `fraction` of its reviewed range with
    white (or every colour component) at the top of its reviewed range."""
    levels = {"Dimmer": _scale(allowed["Dimmer"], fraction)}
    if "White" in allowed:
        levels["White"] = allowed["White"][1]
    else:
        for colour in COLOURS:
            if colour in allowed:
                levels[colour] = allowed[colour][1]
    return levels


def held_channels(fixture, allowed, protected=()):
    """[(slot, channel, reason)] for every slot the plan never drives."""
    names = {offset: name for name, offset in fixture.channels.items() if offset}
    driven = {fixture.channels[a] for a in allowed if a in fixture.channels}
    driven |= {fixture.channels[a + "Fine"] for a in MOVES if a in allowed and a + "Fine" in fixture.channels}
    rows = []
    for slot in range(1, fixture.footprint + 1):
        if slot in driven:
            continue
        name = names.get(slot, f"Slot {slot}")
        if slot in set(protected):
            reason = "Protected service channel: held at its safe value, never driven"
        else:
            reason = "Not reviewed for control (no documented range): held at its safe value"
        rows.append((slot, name, reason))
    return rows


def fixture_plan(fixture, entry, allowed, protected=()):
    """The ordered steps for commissioning one fixture alone."""
    name = fixture.name
    if "Dimmer" not in allowed:
        raise ValueError(f"{name}: this light has no dimmer channel of its own; test it from Fixtures instead" if not fixture.channels.get("Dimmer")
                         else f"{name}: the review does not allow the dimmer; reconfigure the installation")
    base = safe_levels(fixture, entry, allowed)

    def at(**extra):
        return {name: {**base, **extra}}

    steps = [Step("S1", "Safe frame", "Dark at the safe frame",
                  "Fixture dark, not moving; every slot at its reviewed safe value.", at())]
    for index, fraction in enumerate((.25, .5, 1.0), start=2):
        steps.append(Step(f"I{index - 1}", "Intensity", f"Intensity {int(fraction * 100)} %",
                          f"Output rises to about {int(fraction * 100)} % without flicker.",
                          at(**light(fixture, allowed, fraction))))
    number = 0
    for colour in COLOURS:
        if colour in allowed:
            number += 1
            steps.append(Step(f"C{number}", "Colour", f"{colour} only",
                              f"Only the {colour.lower()} emitters light, at about half intensity.",
                              at(Dimmer=_scale(allowed["Dimmer"], .5), **{colour: allowed[colour][1]})))
    for attribute in MOVES:
        if attribute in allowed:
            for label, fraction in (("a quarter", .25), ("three quarters", .75)):
                value = _scale(allowed[attribute], fraction)
                steps.append(Step(f"M{attribute[0]}{int(fraction * 100)}", "Movement",
                                  f"{attribute} to {label} of its reviewed range",
                                  f"{attribute} moves smoothly and stops; no jitter or end-stop knock.",
                                  at(**light(fixture, allowed, .5), **_level(fixture, attribute, value))))
    for attribute, title in (("Zoom", "Zoom"), ("Focus", "Focus"), ("Iris", "Iris")):
        if attribute in allowed:
            for edge, label in ((0, "low"), (1, "high")):
                steps.append(Step(f"B{attribute[0]}{edge}", "Beam", f"{title} at the {label} end",
                                  f"{title} changes visibly and stays stable.",
                                  at(**light(fixture, allowed, .5), **{attribute: allowed[attribute][edge]})))
    for attribute in ("Shutter", "Strobe", "ColorWheel", "Gobo", "Prism"):
        if attribute in allowed:
            low, high = allowed[attribute]
            steps.append(Step(f"X{attribute[:2]}", "Beam", f"{attribute} across its reviewed range",
                              f"Compare with the fixture chart: {low}–{high} behaves as documented.",
                              at(**light(fixture, allowed, .5), **{attribute: _scale((low, high), .5)})))
    held = held_channels(fixture, allowed, protected)
    effects = [row for row in held if row[2].startswith("Not reviewed")]
    service = [row for row in held if row[2].startswith("Protected")]
    if effects:
        steps.append(Step("E1", "Effects", "Built-in effects and other undocumented channels",
                          "Not driven: no documented range. Add the manufacturer chart to test them.",
                          held="; ".join(f"slot {slot} {channel}" for slot, channel, _r in effects)))
    if service:
        steps.append(Step("P1", "Service channels", "Reset, lamp and other service channels",
                          "Not driven: protected at the reviewed safe value. The fixture must not reset.",
                          held="; ".join(f"slot {slot} {channel}" for slot, channel, _r in service)))
    steps.append(Step("K1", "Blackout", "Emergency blackout from full",
                      "Output goes dark immediately when Blackout is pressed.",
                      at(**light(fixture, allowed, 1.0)), blackout=True))
    steps.append(Step("S2", "Safe frame", "Return to the safe frame",
                      "Fixture dark and parked at its safe frame.", at()))
    return steps


def group_plan(fixtures, entries, allowed):
    """Steps for a group, after each fixture passed alone: address check one by one, then together."""
    names = [fixture.name for fixture in fixtures]
    if not names:
        raise ValueError("Select at least one fixture")
    base = {f.name: safe_levels(f, entries[f.name], allowed[f.name]) for f in fixtures}
    steps = [Step("G0", "Safe frame", "Group dark at the safe frame", "Every fixture dark and still.",
                  {n: dict(base[n]) for n in names})]
    for index, fixture in enumerate(fixtures, start=1):
        values = {n: dict(base[n]) for n in names}
        values[fixture.name].update(light(fixture, allowed[fixture.name], .5))
        steps.append(Step(f"A{index}", "Address check", f"{fixture.name} only",
                          f"Only {fixture.name} lights (universe {fixture.universe}, address {fixture.address}).",
                          values))
    together = {n: {**base[n], **light(f, allowed[n], .5)} for n, f in zip(names, fixtures)}
    steps.append(Step("GI", "Group intensity", "All at 50 %", "Every fixture lights evenly; none missing.",
                      together))
    for colour in ("Red", "Green", "Blue"):
        if all(colour in allowed[n] for n in names):
            steps.append(Step(f"G{colour[0]}", "Group colour", f"All {colour.lower()}",
                              f"Every fixture shows the same {colour.lower()}.",
                              {n: {**base[n], "Dimmer": _scale(allowed[n]["Dimmer"], .5),
                                   colour: allowed[n][colour][1]} for n in names}))
    for attribute in MOVES:
        if all(attribute in allowed[n] for n in names):
            steps.append(Step(f"G{attribute}", "Group movement", f"All {attribute.lower()} to a quarter",
                              f"Every fixture turns the same way, by the same amount.",
                              {n: {**together[n], **_level(f, attribute, _scale(allowed[n][attribute], .25))}
                               for n, f in zip(names, fixtures)}))
    steps.append(Step("GK", "Blackout", "Group emergency blackout", "Every fixture goes dark at once.",
                      together, blackout=True))
    steps.append(Step("GS", "Safe frame", "Group back to the safe frame", "Every fixture dark and parked.",
                      {n: dict(base[n]) for n in names}))
    return steps


class CommissioningRecord:
    """The operator's results for one plan. Results are never inferred."""

    def __init__(self, subject, steps, *, operator, clock=time.time):
        if not str(operator or "").strip():
            raise ValueError("Sign in: results are recorded under the operator's name")
        self.subject, self.steps, self.operator, self.clock = subject, list(steps), operator, clock
        self.started = self._stamp()
        self.results = {}

    def _stamp(self):
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.clock()))

    def record(self, step_id, result, mode, note=""):
        step = next((s for s in self.steps if s.id == step_id), None)
        if step is None or result not in RESULTS or mode not in (PHYSICAL, SIMULATED):
            raise ValueError("Unknown step, result or output mode")
        if step.held and result != SKIP:
            raise ValueError("Held channels are not driven, so they cannot pass or fail here")
        self.results[step_id] = {"result": result, "mode": mode, "note": " ".join(str(note).split())[:300],
                                 "time": self._stamp(), "operator": self.operator}

    def summary(self):
        done = [r for r in self.results.values()]
        physical = [r for r in done if r["mode"] == PHYSICAL]
        return {"steps": len(self.steps), "recorded": len(done),
                "failed": sum(r["result"] == FAIL for r in done),
                "physical_pass": sum(r["result"] == PASS for r in physical),
                "simulated_pass": sum(r["result"] == PASS for r in done if r["mode"] == SIMULATED)}

    def outcome(self):
        s = self.summary()
        if s["failed"]:
            return f"{s['failed']} step(s) failed"
        testable = [st for st in self.steps if not st.held]
        if all(self.results.get(st.id, {}).get("mode") == PHYSICAL and self.results[st.id]["result"] == PASS
               for st in testable):
            return "Physically accepted: every drivable step passed on armed output"
        if all(st.id in self.results for st in testable):
            return "Rehearsed only: not physical verification"
        return "Incomplete"

    def to_dict(self):
        return {"subject": self.subject, "operator": self.operator, "started": self.started,
                "outcome": self.outcome(), "summary": self.summary(),
                "steps": [{"id": s.id, "category": s.category, "title": s.title, "expected": s.expected,
                           "held": s.held, **self.results.get(s.id, {"result": None})} for s in self.steps]}

    def to_json(self):
        return json.dumps(self.to_dict(), indent=2)

    def to_markdown(self):
        data = self.to_dict()
        lines = [f"# Commissioning: {data['subject']}", "", f"- Operator: {data['operator']}",
                 f"- Started: {data['started']}", f"- Outcome: **{data['outcome']}**", "",
                 "| Step | Test | Expected | Result | Output | Note |", "|---|---|---|---|---|---|"]
        for s in data["steps"]:
            lines.append(f"| {s['id']} | {s['title']} | {s['expected']}{' Held: ' + s['held'] if s['held'] else ''} "
                         f"| {s['result'] or '—'} | {s.get('mode', '—')} | {s.get('note', '')} |")
        return "\n".join(lines) + "\n"
