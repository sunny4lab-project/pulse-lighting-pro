"""Network routing (Figma 90:2031): every way out as a line of its own, what it carries, and where the network lines go.

Reached from Hardware ("Network routing"). Looking sends nothing. A line is changed only while Output is off, by somebody who may
change hardware. USB interfaces are set up on Hardware; here they are shown beside the network lines."""
import csv
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import capacity
import design_system as ds
import network_interfaces
import network_route
import ui_kit
from network_watch import LineLog
from workbench import BAD, GOOD, WARN, Choices, Page, Table, card, field, room_for, say, side_by_side, tell
from workspace_layout import M, menu_button

CAPTION = "Network Routing"
AUTO = "Let the system choose"
LISTEN = 11.0                                                # seconds: other consoles name themselves every ten
TONES = {"good": GOOD, "warn": WARN, "bad": BAD, "off": M.muted}


def spans(universes):
    return ", ".join("–".join("U" + end for end in part.split("–")) for part in capacity.universe_spans(universes).split(", ")) if universes else "—"


class Way:
    """One line of the table: what is set, and what is sent while output is on."""

    def __init__(self, key, title, where, priority, universes, network, ready, why=""):
        self.key, self.title, self.where, self.priority, self.universes, self.network, self.ready, self.why = key, title, where, priority, tuple(universes), network, ready, why


def ways(hardware, found):
    """The lines as they are set up: USB interfaces with a universe, then network lines. ``found``: this computer's interfaces."""
    _version, devices, assignments, _error = hardware.snapshot()
    nodes, _note = hardware.network_snapshot()
    routes, problems = hardware.routes()
    held = {}
    for universe, assignment in assignments.items():
        held.setdefault(assignment.key, []).append(universe)
    devices = {d.key: d for d in devices}
    here = {one.id: one for one in found}
    usb, net = [], []
    for key in dict.fromkeys([*held, *(n.key for n in nodes)]):
        universes = sorted(held.get(key, ()))
        if not key.startswith("net:"):
            device = devices.get(key)
            usb.append(Way(key, device.title if device else "Interface not plugged in", "USB", "—", universes, False, all(str(u) in routes for u in universes), next((problems[u] for u in universes if u in problems), "")))
            continue
        try:
            route = network_route.parse(key)
        except ValueError as error:
            net.append(Way(key, key.partition(":")[2], "—", "—", universes, False, False, str(error)))
            continue
        via = route.get("via", "")
        where = here[via].words if via in here else f"{via} is away" if via else "Chosen by the system"
        net.append(Way(key, f"{route['protocol']} {route['host']}", where, str(route.get("priority", network_route.PRIORITY)) if route["protocol"] == "sACN" else "—", universes, True,
                       bool(universes) and all(str(u) in routes for u in universes), next((problems[u] for u in universes if u in problems), "")))
    first = lambda way: (way.universes[0] if way.universes else 10 ** 6, way.title)
    return sorted(usb, key=first) + sorted(net, key=first)


def change(hardware, old, protocol, host, via, priority, universes):
    """Set a network line as asked: all or nothing. ``old``: the line it replaces, or None. Returns its key."""
    route = {"protocol": protocol, "host": host, **({"via": via} if via else {}), **({"priority": priority} if protocol == "sACN" else {})}
    if host != network_route.MULTICAST:
        from network_nodes import unicast_host
        route["host"] = host = unicast_host(host)
    network_route.check(route)
    universes = [capacity.universe_number(u, protocol) for u in universes]
    key = network_route.key(protocol, host, via, priority if protocol == "sACN" else network_route.PRIORITY)
    assignments = hardware.snapshot()[2]
    taken = [u for u in universes if u in assignments and assignments[u].key not in (key, old)]
    if taken:
        raise ValueError(f"Universe {capacity.universe_spans(taken)} already goes out on another line")
    # Everything is possible: now it is done.
    hardware.add_network_node(protocol, host, via=via, priority=priority if protocol == "sACN" else network_route.PRIORITY)
    for universe, assignment in assignments.items():
        if assignment.key == old or (assignment.key == key and universe not in universes):
            hardware.unassign(universe)
    if universes:
        hardware.assign_many(key, universes)
    if old and old != key:
        forget(hardware, old)
    return key


def forget(hardware, key):
    """Take a network line away, with its universes."""
    for universe, assignment in hardware.snapshot()[2].items():
        if assignment.key == key:
            hardware.unassign(universe)
    with hardware.lock:
        hardware.network_nodes.pop(key, None)
        hardware.version += 1


class NetworkRouting:
    def __init__(self, tabs, app, listed=network_interfaces.interfaces):
        self.app, self.hardware, self.listed = app, app.hardware, listed
        self.log = app.line_log = LineLog()
        self.chosen, self.lines, self.interfaces, self.interfaces_at = None, [], [], 0.0
        self.protocol, self.loaded, self.others, self.listening, self.heard = "sACN", None, [], None, None
        page = self.page = Page(tabs, CAPTION, "System / hardware", "Network routing", "Every way out is a line of its own: one that fails does not stop the others", 680)
        add = menu_button(page.actions, "+  Add line", lambda: [("sACN…", lambda: self.new_line("sACN")), ("Art-Net…", lambda: self.new_line("Art-Net")), None,
                                                                 ("USB interface: on Hardware", lambda: app.select_workspace("Network Center", "Hardware"))], style="Primary.Compact.TButton")
        add.pack(side="right", padx=(8, 0))
        page.key("Export report", self.export)
        page.key("Discover network", self.discover)
        body = page.body
        top = ttk.Frame(body)
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.figures = ui_kit.metric_row(top, ("Lines", "Universes", "Traffic", "Errors in this session"), padx=0)
        lines, self.editor, needs, other = card(body, "Lines"), card(body, "New line"), card(body, "Needs you"), card(body, "Other consoles on the network")
        beside = (0, 0, 1), (0, 1, 1), (1, 0, 1), (1, 1, 1)
        side_by_side(body, (lines, self.editor, needs, other), [(1240, beside, (0, 380), (0, 1)), (1080, beside, (0, 330), (0, 1)),
                                                                (0, ((0, 0, 2), (1, 0, 1), (2, 0, 2), (1, 1, 1)), (0, 0), (0, 2))], row=1)

        note = room_for(ttk.Label(lines, style="Muted.TLabel", text="Losses on the network itself cannot be seen from here. A growing “queue full” count is the first sign of a slow one."), lines)
        note.pack(side="bottom", fill="x", pady=(9, 0))
        self.table = Table(lines, [("Line", 178), ("Interface", 132), ("Priority", 72), ("Universes", 98), ("State", 88), ("Frames/s", 84), ("kbit/s", 66), ("Errors", 62), ("Queue full", 92)], rows=4,
                           pick=lambda names, _more: names and self.choose(names[-1]), empty="No line yet. “+ Add line” makes one; USB interfaces are set up on Hardware.")
        self.table.pack(fill="both", expand=True)

        # The line that is chosen, or a new one
        box = self.editor
        self.kind = Choices(box, ("One receiver", "Multicast"), "Multicast", self.show_kind)
        self.host, self.via, self.universes, self.priority = tk.StringVar(box), tk.StringVar(box), tk.StringVar(box), tk.StringVar(box, str(network_route.PRIORITY))
        self.host_box = field(box, "Receiver's IP address", self.host, width=12)
        self.via_box = field(box, "Network interface", self.via, ttk.Combobox, width=12, state="readonly")
        self.via_box.box.pack(fill="x", pady=(0, 9))
        pair = self.pair = ttk.Frame(box)
        pair.pack(fill="x", pady=(0, 9))
        pair.columnconfigure(0, weight=2, uniform="pair")
        pair.columnconfigure(1, weight=1, uniform="pair")
        # Large text: halves instead of two thirds and one, so that "Source priority" is whole. By the text size, never by the width of the
        # pane: the shares change what the pane asks for, and it flipped for ever (verify_layout_settles).
        shares = lambda: pair.columnconfigure(0, weight=1 if ds.SYSTEM.scale > 1.7 else 2)
        shares()
        ui_kit.follow_scale(pair, shares)
        field(pair, "Universes", self.universes, width=8).box.grid(row=0, column=0, sticky="ew")
        self.priority_box = field(pair, "Source priority", self.priority, width=5)
        self.priority_box.box.grid(row=0, column=1, sticky="ew", padx=(10, 0))
        self.help = room_for(ttk.Label(box, style="Muted.TLabel"), box)
        self.help.pack(fill="x", pady=(0, 9))
        keys = ttk.Frame(box)
        keys.pack(fill="x")
        self.apply_key = ttk.Button(keys, text="Apply", style="Primary.Compact.TButton", command=self.apply)
        self.apply_key.pack(side="left")
        self.remove_key = ttk.Button(keys, text="Remove line", style="Compact.TButton", command=self.remove)
        self.remove_key.pack(side="left", padx=(8, 0))
        self.status = room_for(ttk.Label(box, style="Status.TLabel"), box)

        self.needs = ttk.Frame(needs)
        self.needs.pack(fill="both", expand=True)
        self.shown_events = None
        self.found = ttk.Frame(other)
        self.found.pack(fill="x")
        self.listen_key = ttk.Button(other, text="Listen", style="Compact.TButton", command=self.listen)
        self.listen_key.pack(side="bottom", fill="x", pady=(9, 0))
        self.listen_note = room_for(ttk.Label(other, style="Muted.TLabel", text="Listens for ten seconds. Nothing is sent to look for them."), other)
        self.listen_note.pack(side="bottom", fill="x")
        self.new_line("sACN")
        page.every(500, self.refresh)
        self.watch()

    # ----- the session -----
    def session(self):
        live = getattr(self.app, "live_output", None)
        return live.session if live is not None and live.running else None

    def watch(self):
        """Once a second, also while another page is shown: what happened must not be missed."""
        try:
            live = getattr(self.app, "live_output", None)
            if live is not None:
                self.log.look(self.session(), live.message if "FAULT" in str(getattr(live, "message", "")).upper() else "")
            self.page.frame.after(1000, self.watch)
        except tk.TclError:
            pass

    def refresh(self):
        now = time.monotonic()
        if now - self.interfaces_at > 3 or not self.interfaces:
            self.interfaces, self.interfaces_at = self.listed(), now
            self.via_box.configure(values=self.names())
        self.lines = ways(self.hardware, self.interfaces)
        session = self.session()
        reports = {}
        for r in session.reports() if session is not None and hasattr(session, "reports") else ():
            for universe in r["universes"]:
                reports[int(universe)] = r
        rows, seen, sending, dark, bits, packets = [], set(), 0, 0, 0, 0
        for way in self.lines:
            r = next((reports[u] for u in way.universes if u in reports), None)
            if r is not None and r["title"] not in seen:
                seen.add(r["title"])
                sending += r["state"] == "Sending"
                dark += r["state"] == "Held dark"
                bits, packets = bits + r["kilobits_a_second"], packets + r["packets_a_second"]
            state = r["state"] if r else "Not used" if not way.universes else "Ready" if way.ready else "Away"
            tone = {"Sending": GOOD, "Ready": M.text, "Not used": M.muted, "Not sending": BAD, "Away": BAD}.get(state, WARN)
            rows.append((way.key, (way.title, way.where, way.priority, spans(way.universes), state, f"{r['frames_a_second']:.1f}" if r else "—", f"{r['kilobits_a_second']:,}" if r else "—",
                                   f"{r['errors']:,}" if r else "—", f"{r['waited']:,}" if r else "—"), {4: tone}))
        self.table.show(rows, {self.chosen} if self.chosen else ())
        universes = sorted(u for way in self.lines for u in way.universes)
        used = [way for way in self.lines if way.universes]
        if session is not None:
            self.figure("Lines", f"{sending} of {len(seen)} sending", f"{dark} held dark" if dark else "All lines follow the show" if sending == len(seen) else f"{len(seen) - sending} not sending")
            self.figure("Traffic", f"{bits / 1000:.1f} Mbit/s" if bits >= 1000 else f"{bits} kbit/s", f"{packets:,} packets a second")
        else:
            ready = sum(way.ready for way in used)
            self.figure("Lines", f"{ready} of {len(used)} ready" if used else "None", "Output is off")
            self.figure("Traffic", "None", "Output is off")
        self.figure("Universes", f"{len(universes):,}", (f"U{universes[0]} to U{universes[-1]}" if len(universes) > 1 else f"U{universes[0]}") if universes else "None has a way out yet")
        self.figure("Errors in this session", f"{self.log.errors:,}", time.strftime("Last at %H:%M:%S", time.localtime(self.log.last_error_at)) if self.log.last_error_at else "None since Pulse was opened")
        off = session is None
        for key in (self.apply_key, self.remove_key):
            key.state(["!disabled" if off and (key is self.apply_key or self.chosen) else "disabled"])
        self.show_needs(session)
        self.show_others()

    def figure(self, name, value, detail):
        say(self.figures[name].value, value)
        say(self.figures[name].detail, detail)

    # ----- one line -----
    def names(self):
        found = [one.words for one in self.interfaces if not one.loopback]
        return found if self.protocol == "sACN" and self.kind.value == "Multicast" else [AUTO, *found]

    def new_line(self, protocol, universes=""):
        self.chosen, self.protocol = None, protocol
        self.interfaces, self.interfaces_at = self.listed(), time.monotonic()
        self.host.set("")
        self.universes.set(universes.replace("–", "-"))
        self.priority.set(str(network_route.PRIORITY))
        self.show_editor(f"New {protocol} line")
        self.show_kind("Multicast" if protocol == "sACN" else "One receiver")
        names = self.names()
        self.via.set(names[0] if len(names) == 1 or names[:1] == [AUTO] else "")
        self.tell("")
        self.table.show(self.table.rows)

    def choose(self, key):
        way = next((w for w in self.lines if w.key == key), None)
        if way is None:
            return
        self.chosen = key
        self.tell(f"{way.why}." if way.why else "")
        if not way.network:
            self.editor.title.configure(text=way.title)
            for part in (self.kind.holder, self.host_box.box, self.via_box.box, self.pair):
                part.pack_forget()
            say(self.help, f"{spans(way.universes)}. This interface is set up on Hardware, where its connection, firmware and RDM are shown.")
            say(self.apply_key, "Open Hardware")
            return
        route = network_route.parse(key)
        self.protocol = route["protocol"]
        self.host.set("" if route["host"] == network_route.MULTICAST else route["host"])
        self.universes.set(capacity.universe_spans(way.universes).replace("–", "-"))
        self.priority.set(str(route.get("priority", network_route.PRIORITY)))
        self.show_editor(way.title)
        self.show_kind("Multicast" if route["host"] == network_route.MULTICAST else "One receiver")
        self.via.set(next((one.words for one in self.interfaces if one.id == route.get("via")), route.get("via") or AUTO))

    def show_editor(self, title):
        self.editor.title.configure(text=title)
        say(self.apply_key, "Apply")
        for part in (self.kind.holder, self.host_box.box, self.via_box.box, self.pair):
            part.pack_forget()
        if self.protocol == "sACN":
            self.kind.holder.pack(fill="x", pady=(0, 8), before=self.help)
        self.via_box.box.pack(fill="x", pady=(0, 9), before=self.help)
        self.pair.pack(fill="x", pady=(0, 9), before=self.help)
        if self.protocol == "sACN":
            self.priority_box.box.grid()
        else:
            self.priority_box.box.grid_remove()

    def show_kind(self, kind):
        self.kind.show(kind)
        if kind == "Multicast":
            self.host_box.box.pack_forget()
        elif not self.host_box.box.winfo_manager():
            self.host_box.box.pack(fill="x", pady=(0, 9), before=self.via_box.box)
        self.via_box.configure(values=self.names())
        if kind == "Multicast" and self.via.get() == AUTO:
            self.via.set("")
        elif kind != "Multicast" and not self.via.get():
            self.via.set(AUTO)
        priority = "Two consoles on one universe: the higher priority wins."
        say(self.help, f"Every receiver on this network that is set to a universe follows it. {priority}" if kind == "Multicast" else
            f"Only this receiver gets these universes. {priority}" if self.protocol == "sACN" else "Only this receiver gets these universes.")

    def tell(self, words):
        tell(self.status, words, pady=(9, 0))

    def may(self):
        """Lines are changed while nothing is sent, by somebody who may."""
        live = getattr(self.app, "live_output", None)
        if self.app.physical_session_active() or (live is not None and (live.running or getattr(live, "waiting", False))):
            self.tell("Turn Output off first. A line is not changed while it sends.")
            return False
        if not self.app.command_allowed("hardware"):
            self.tell("Sign in as somebody who may change hardware.")
            return False
        return True

    def apply(self):
        way = next((w for w in self.lines if w.key == self.chosen), None)
        if way is not None and not way.network:
            self.app.select_workspace("Network Center", "Hardware")
            return
        if not self.may():
            return
        many = self.protocol == "sACN" and self.kind.value == "Multicast"
        words = self.via.get()
        via = next((one.id for one in self.interfaces if one.words == words), "" if words in ("", AUTO) else words)
        try:
            if not self.universes.get().strip():
                raise ValueError("Say which universes, such as 1-4, 9")
            key = change(self.hardware, self.chosen, self.protocol, network_route.MULTICAST if many else self.host.get(), via,
                         network_route.priority_number(self.priority.get()), capacity.universe_list(self.universes.get(), self.protocol))
        except ValueError as error:
            self.tell(f"{error}.")
            return
        self.refresh()
        self.choose(key)
        self.table.show(self.table.rows, {key})
        self.tell("Set. Nothing is sent until Output is turned on.")

    def remove(self):
        way = next((w for w in self.lines if w.key == self.chosen), None)
        if way is None or not self.may():
            return
        if not messagebox.askyesno("Remove line", f"Take {way.title} away? {spans(way.universes)} then ha{'s' if len(way.universes) == 1 else 've'} no way out." if way.universes else f"Take {way.title} away?",
                                   parent=self.app.r):
            return
        if way.network:
            forget(self.hardware, way.key)
        else:
            for universe in way.universes:
                self.hardware.unassign(universe)
        self.new_line("sACN")
        self.refresh()

    # ----- needs you -----
    def show_needs(self, session):
        dark = tuple((line.title, tuple(line.universes)) for line in session.dark_lines()) if session is not None and hasattr(session, "dark_lines") else ()
        events = tuple(e for e in reversed(self.log.events) if not (e[1] == "warn" and any(e[2] == title for title, _u in dark)))[:6]
        if (dark, events) == self.shown_events:
            return
        self.shown_events = dark, events
        for child in self.needs.winfo_children():
            child.destroy()
        if dark:
            many = len(dark) > 1
            self.notice("warn", f"{len(dark)} lines are back and held dark" if many else f"{dark[0][0]} is back and held dark",
                        (", ".join(title for title, _u in dark) if many else spans(int(u) for u in dark[0][1])) + " · the lights follow the show again when you release " + ("them" if many else "it"),
                        "Release lines" if many else "Release line", self.release, primary=True)
        for at, kind, line, words, more in events:
            title = f"{time.strftime('%H:%M:%S', time.localtime(at))}  {line + ': ' if line and kind == 'bad' else line + ' ' if line else ''}{words}"
            self.notice(kind, title, more, *(("Details", lambda t=title, m=more, n=line: self.details(t, m, n)) if kind == "bad" else ()))
        if not dark and not events:
            ttk.Label(self.needs, style="Muted.TLabel", text="Nothing. What happens to a line is written here.").pack(anchor="w")

    def notice(self, kind, title, more, key="", command=None, primary=False):
        box = ui_kit.outlined(self.needs, background=M.raised, highlightthickness=1, highlightbackground=M.border, highlightcolor=M.border)
        box.pack(fill="x", pady=(0, 9))
        import design_system as ds
        tk.Frame(box, background=TONES[kind], width=ds.px(8), height=ds.px(24)).pack(side="left", padx=(10, 10), pady=12)
        if key:
            ttk.Button(box, text=key, style="Primary.Compact.TButton" if primary else "Compact.TButton", command=command).pack(side="right", padx=10, pady=8)
        text = tk.Frame(box, background=M.raised)
        text.pack(side="left", fill="x", expand=True, pady=6)
        for words, role, colour in ((title, "label.bold", M.text), (more, "secondary", M.muted)):
            if words:
                line = tk.Label(text, text=words, background=M.raised, foreground=colour, font=str(ds.font(role)), anchor="w", justify="left", width=1)
                line.pack(fill="x")
                line.bind("<Configure>", lambda e, l=line: str(l.cget("wraplength")) != str(e.width - 4) and l.configure(wraplength=max(60, e.width - 4)))

    def details(self, title, more, line):
        session = self.session()
        r = next((r for r in session.reports() if r["title"] == line), None) if session is not None and hasattr(session, "reports") else None
        now = f"\n\nNow: {r['state']}. {r['frames']:,} frames, {r['errors']} errors, back {r['returns']} times, slowest hand-over {r['slowest_ms']} ms." if r else ""
        messagebox.showinfo("What happened", f"{title}\n{more}{now}", parent=self.app.r)

    def release(self):
        if self.app.command_allowed("play"):
            self.app.live_output.release_lines()
            self.refresh()

    # ----- the network -----
    def discover(self):
        """Asks Art-Net nodes to name themselves, and listens for sACN sources. Never DMX."""
        if self.may():
            self.hardware.request_network_discovery()
            self.tell("Looking for Art-Net nodes and sACN sources…")
            self.page.frame.after(6500, lambda: self.tell(self.hardware.network_snapshot()[1]))

    def listen(self, discover=None, priorities=None):
        if self.listening is not None:
            return
        from network_nodes import discover_sacn, hear_priorities
        from network_dmx import persistent_cid
        own = persistent_cid()

        def work():
            try:
                sources, note = (discover or discover_sacn)(timeout=LISTEN, own_cid=own)
                heard = (priorities or hear_priorities)([u for s in sources for u in s.universes[:4]]) if sources else {}
                self.heard = [(s.name or s.host, s.universes, sorted({p for (cid, _u), p in heard.items() if cid == s.long_name.partition(" ")[2]})) for s in sources], note
            except OSError as error:
                self.heard = [], f"Cannot listen: {error}"
        self.listen_key.configure(text="Listening…")
        self.listen_key.state(["disabled"])
        self.listening = threading.Thread(target=work, daemon=True, name="Pulse listens for other consoles")
        self.listening.start()

    def show_others(self):
        if self.listening is not None and not self.listening.is_alive():
            self.listening = None
            self.listen_key.configure(text="Listen again")
            self.listen_key.state(["!disabled"])
            self.others, note = self.heard or ([], "")
            say(self.listen_note, "Found by listening for ten seconds. Nothing is sent to look for them." if self.others else f"{note or 'No other console announced itself'}. Nothing was sent to look for them.")
            self.drawn_others = None
        ours = {u for way in self.lines for u in way.universes if way.title.startswith("sACN")}
        look = tuple((name, tuple(universes), tuple(priority), tuple(sorted(ours.intersection(universes)))) for name, universes, priority in self.others)
        if look == getattr(self, "drawn_others", None):
            return
        self.drawn_others = look
        for child in self.found.winfo_children():
            child.destroy()
        for name, universes, priority, same in look[:4]:
            shorter = spans(universes)
            ui_kit.fact_row(self.found, f"{name[:22]} · sACN", shorter if len(shorter) < 20 else f"{len(universes)} universes")
            ui_kit.fact_row(self.found, "Priority there", ", ".join(map(str, priority)) or "Not heard")
            value = ui_kit.fact_row(self.found, "Same universe as here", spans(same) if same else "None")
            if same:
                value.configure(foreground=BAD)
        if len(look) > 4:
            ttk.Label(self.found, style="Muted.TLabel", text=f"and {len(look) - 4} more").pack(anchor="w")

    # ----- report -----
    def export(self, path=None):
        path = path or filedialog.asksaveasfilename(parent=self.app.r, title="Export report", defaultextension=".csv", initialfile=time.strftime("pulse-lines-%Y%m%d-%H%M.csv"), filetypes=(("CSV", "*.csv"),))
        if not path:
            return None
        self.refresh()
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                lines = csv.writer(handle)
                lines.writerow([title for title, _w in self.table.columns])
                lines.writerows(row[1] for row in self.table.rows)
                lines.writerow([])
                lines.writerow(("When", "Line", "What", "More"))
                lines.writerows((time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at)), line, words, more) for at, _kind, line, words, more in self.log.events)
        except OSError as error:
            messagebox.showerror("Export report", str(error), parent=self.app.r)
            return None
        self.tell("The report is written.")
        return path


def build_network_routing(tabs, app):
    app.network_routing = NetworkRouting(tabs, app)
    return app.network_routing
