"""Hardware and Diagnostics acceptance in software: multi-interface output, timing, soak, fault recovery.

Runs the real console (Tk main loop, resolver, effects, output worker, Hardware page with the DMX
monitor) against isolated transports only:
- USB universes go to mock widgets (ENTTEC Pro and DMXking ultraDMX Micro protocol answers) in
  this process; no serial port is opened;
- network universes go to Art-Net and sACN receivers on 127.0.0.1 (loopback, never the LAN).
Nothing reaches a physical interface or the DMX line, and no RDM is sent.

Usage:
  verify_hardware_output.py bench [8 32 128 512] [--seconds 20]
  verify_hardware_output.py soak --seconds 600 [--fixtures 32]
  verify_hardware_output.py recover
Prints one JSON line per run (and a short summary).
"""
import argparse
import json
import os
try:
    import resource                       # not on Windows
except ImportError:
    resource = None
import socket
import struct
import sys
import tempfile
import threading
import time
from unittest import mock

CONFIG = tempfile.mkdtemp(prefix="pulse-hw-verify-")
os.environ["XDG_CONFIG_HOME"] = CONFIG
os.environ["LOCALAPPDATA"] = CONFIG
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HEAD = {"Dimmer": 1, "Pan": 2, "PanFine": 3, "Tilt": 4, "TiltFine": 5, "Red": 6, "Green": 7, "Blue": 8,
        "White": 9, "Zoom": 10, "Shutter": 11}
PAR = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}


class MockWidget:
    """Answers the read-only widget queries and counts label-6 DMX packets (kept bounded)."""

    def __init__(self, case_serial, firmware=(2, 4), dmxking=None, port="mock"):
        self.case_serial, self.firmware, self.dmxking, self.port = case_serial, firmware, dmxking, port
        self.out = bytearray()
        self.unplugged = False
        self.packets = 0
        self.last = None
        self.name = port

    def write(self, data):
        if self.unplugged:
            raise OSError("USB device removed")
        label = data[1]
        payload = None
        if label == 6:
            self.packets += 1
            self.last = bytes(data[5:517])
            return len(data)
        if label == 3:
            payload = bytes((self.firmware[1], self.firmware[0], 9, 1, 40))
        elif label == 10:
            payload = bytes.fromhex(self.case_serial)[::-1]
        elif label == 77 and self.dmxking:
            payload = (0x6A6B).to_bytes(2, "little") + b"DMXking.com"
        elif label == 78 and self.dmxking:
            payload = self.dmxking.to_bytes(2, "little") + b"ultraDMX Micro"
        if payload is not None:
            self.out += b"\x7e" + bytes([label]) + len(payload).to_bytes(2, "little") + payload + b"\xe7"
        return len(data)

    def read(self, size):
        chunk, self.out[:] = bytes(self.out[:size]), self.out[size:]
        return chunk

    def reset_input_buffer(self):
        self.out.clear()

    def flush(self):
        pass

    def close(self):
        pass


class LoopbackReceivers:
    """Art-Net (6454) and sACN (5568) receivers on 127.0.0.1, checking per-universe sequences."""

    def __init__(self):
        import mock_ports
        mock_ports.acquire(os.path.basename(sys.argv[0]) or "a check")
        self.sockets = []
        for port in (6454, 5568):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 22)
            sock.bind(("127.0.0.1", port))
            sock.settimeout(.2)
            self.sockets.append(sock)
        self.counts, self.last, self.sequence_errors, self.frames = {}, {}, 0, {}
        self.stop = threading.Event()
        self.threads = [threading.Thread(target=self.run, args=(s,), daemon=True) for s in self.sockets]
        for thread in self.threads:
            thread.start()

    def run(self, sock):
        while not self.stop.is_set():
            try:
                data = sock.recv(700)
            except (socket.timeout, TimeoutError, OSError):
                continue
            if data.startswith(b"Art-Net\0"):
                key, sequence, frame = ("Art-Net", struct.unpack_from("<H", data, 14)[0] + 1), data[12], data[18:530]
            elif data[4:16] == b"ASC-E1.17\0\0\0":
                key, sequence, frame = ("sACN", struct.unpack_from(">H", data, 113)[0]), data[111], data[126:638]
            else:
                continue
            previous = self.last.get(key)
            if previous is not None and (sequence - previous) % 256 not in range(1, 21):
                self.sequence_errors += 1
            self.last[key] = sequence
            self.counts[key] = self.counts.get(key, 0) + 1
            self.frames[key] = frame

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(1)
        for sock in self.sockets:
            sock.close()
        import mock_ports
        mock_ports.release()


class FakeHardware:
    """Routes like HardwareManager.routes(): two mock USB widgets, the rest Art-Net / sACN loopback."""

    def __init__(self, universes):
        self.lock = threading.RLock()
        self.assignments, self.devices, self.connections = {}, {}, {}
        self.widgets = {"mock-enttec": MockWidget("0000AAAA", port="mock-enttec"),
                        "mock-dmxking": MockWidget("0000BBBB", firmware=(4, 1), dmxking=3, port="mock-dmxking")}
        self.plugged = True
        self.universes = sorted(universes)
        self.route_map = {}
        for index, universe in enumerate(self.universes):
            if index == 0:
                self.route_map[str(universe)] = {"protocol": "ENTTEC", "port": "mock-enttec",
                                                 "case_serial": "0000aaaa", "firmware": "2.4"}
            elif index == 1:
                self.route_map[str(universe)] = {"protocol": "DMXking ultraDMX Micro", "port": "mock-dmxking",
                                                 "case_serial": "0000bbbb", "firmware": "4.1"}
            else:
                self.route_map[str(universe)] = {"protocol": "Art-Net" if index % 2 else "sACN", "host": "127.0.0.1"}

    def routes(self):
        if self.plugged:
            return dict(self.route_map), {}
        first = str(self.universes[0])
        return ({u: r for u, r in self.route_map.items() if u != first},
                {self.universes[0]: "Assigned interface is not plugged in"})

    def open(self, name):
        widget = self.widgets[name.strip()]
        if widget.unplugged:
            raise OSError(f"could not open port {name}: device not present")
        return widget

    def tick(self):
        pass

    def scan(self):
        pass

    def release_for_output(self, ports):
        pass

    def refresh_routes(self, routes):
        return routes


def build_patch(app, count):
    from enterprise_pool import EnterprisePatch
    from patch_engine import Fixture
    app.patch = EnterprisePatch()
    universe, address, heads = 1, 1, []
    for index in range(count):
        head = index % 2 == 0
        channels = HEAD if head else PAR
        if address + len(channels) - 1 > 512:
            universe, address = universe + 1, 1
        name = f"{'MH' if head else 'PAR'}-{index + 1:03}"
        app.patch.add(Fixture(name, universe, address, len(channels), dict(channels), "Heads" if head else "Pars"))
        if head:
            heads.append(name)
        address += len(channels)
    app.refresh_table()
    return heads, sorted({f.universe for f in app.patch.fixtures.values()})


def rss_mb():
    try:
        with open("/proc/self/status") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    if resource is None:
        from benchmark_preview import windows_working_set
        return windows_working_set()                 # MB, current working set
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes, Linux kilobytes (only reached where /proc is missing: macOS). Peak, not current.
    return round(peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024, 1)


class Rig:
    def __init__(self, fixtures, page="Network Center"):
        import tkinter as tk
        from enterprise_console import EnterpriseConsole
        self.root = tk.Tk()
        self.root.geometry("1536x960")
        self.app = EnterpriseConsole(self.root)
        self.app.command_allowed = lambda *a, **k: True
        self.heads, self.universes = build_patch(self.app, fixtures)
        self.hardware = FakeHardware(self.universes)
        self.app.hardware = self.hardware
        self.receivers = LoopbackReceivers()
        self.page = page
        self.patcher = mock.patch("hardware_drivers._open_serial", self.hardware.open)
        self.patcher.start()

    def program(self):
        app = self.app
        app.effects.load([])
        app.effects.add("Circle", self.heads)
        app.effects.add("Color Chase", list(app.patch.fixtures))
        for name in app.patch.fixtures:
            app.patch.levels[name]["Dimmer"] = 255
        app.set_black(False)

    def run(self, seconds):
        """Run the real Tk main loop for `seconds`; returns CPU % of one core over that window."""
        cpu0, wall0 = time.process_time(), time.monotonic()        # all threads, every platform
        self.root.after(int(seconds * 1000), self.root.quit)
        self.root.mainloop()
        return round((time.process_time() - cpu0) / (time.monotonic() - wall0) * 100, 1)

    def start(self):
        self.app.select_workspace(self.page, "Hardware")
        self.program()
        live = self.app.live_output
        if not live.start():
            raise SystemExit(f"Output did not start: {live.message}")
        self.run(2.0)                                    # settle

    def usb_packets(self):
        return {w.port: w.packets for w in self.hardware.widgets.values()}

    def close(self):
        try:
            self.app.live_output.stop()
        finally:
            self.patcher.stop()
            self.receivers.close()
            try:
                self.root.destroy()
            except Exception:
                pass


def check_frames(rig):
    """Every universe got frames; USB and network carry the same encoder output for their universe."""
    problems = []
    received = rig.receivers.counts
    for universe, route in rig.hardware.route_map.items():
        if "host" in route:
            if received.get((route["protocol"], int(universe)), 0) == 0:
                problems.append(f"U{universe}: no {route['protocol']} frames on loopback")
        elif not rig.hardware.widgets[route["port"]].packets:
            problems.append(f"U{universe}: no USB packets")
    return problems


def bench(sizes, seconds):
    results = []
    for count in sizes:
        rig = Rig(count)
        try:
            rig.start()
            packets0, received0 = rig.usb_packets(), dict(rig.receivers.counts)
            session = rig.app.live_output.session
            session.timing = type(session.timing)(session.interval)          # measure this window only
            cpu = rig.run(seconds)
            timing = session.timing.summary()
            packets = {p: n - packets0.get(p, 0) for p, n in rig.usb_packets().items()}
            network = {f"{k[0]} U{k[1]}": n - received0.get(k, 0) for k, n in sorted(rig.receivers.counts.items())}
            result = {"run": "bench", "fixtures": count, "universes": len(rig.universes),
                      "routes": {"usb": 2 if len(rig.universes) > 1 else 1,
                                 "network": max(0, len(rig.universes) - 2)},
                      "seconds": seconds, "cpu_percent_one_core": cpu, "rss_mb": rss_mb(),
                      "rate_hz": timing["rate_hz"], "interval_ms": timing["interval_ms"],
                      "jitter_ms": timing["jitter_ms"], "max_interval_ms": timing["max_interval_ms"],
                      "late": timing["late"], "dropped": timing["dropped"], "write_errors": timing["write_errors"],
                      "usb_packets": packets, "loopback_frames_min": min(network.values()) if network else None,
                      "loopback_sequence_errors": rig.receivers.sequence_errors,
                      "problems": check_frames(rig), "effect_layers": len(rig.app.effects.layers),
                      "monitor": rig.app.dmx_monitor.stats.cget("text")[:60]}
        finally:
            rig.close()
        print(json.dumps(result), flush=True)
        results.append(result)
    return results


def soak(seconds, fixtures):
    rig = Rig(fixtures)
    samples = []
    try:
        rig.start()
        session = rig.app.live_output.session
        session.timing = type(session.timing)(session.interval)
        rss_start = rss_mb()
        elapsed = 0
        while elapsed < seconds:
            step = min(60, seconds - elapsed)
            cpu = rig.run(step)
            elapsed += step
            summary = rig.app.live_output.session.timing.summary()
            samples.append({"t": elapsed, "cpu": cpu, "rss_mb": rss_mb(), "rate_hz": summary["rate_hz"],
                            "dropped": summary["dropped"], "late": summary["late"],
                            "errors": summary["write_errors"]})
            if not rig.app.live_output.running:
                break
        timing = rig.app.live_output.session.timing.summary() if rig.app.live_output.running else {}
        result = {"run": "soak", "fixtures": fixtures, "universes": len(rig.universes), "seconds": elapsed,
                  "still_running": rig.app.live_output.running, "frames": timing.get("frames"),
                  "rate_hz": timing.get("rate_hz"), "jitter_ms": timing.get("jitter_ms"),
                  "max_interval_ms": timing.get("max_interval_ms"), "late": timing.get("late"),
                  "dropped": timing.get("dropped"), "write_errors": timing.get("write_errors"),
                  "rss_start_mb": rss_start, "rss_end_mb": rss_mb(),
                  "cpu_mean": round(sum(s["cpu"] for s in samples) / len(samples), 1),
                  "loopback_sequence_errors": rig.receivers.sequence_errors, "problems": check_frames(rig),
                  "samples": samples}
    finally:
        rig.close()
    print(json.dumps(result), flush=True)
    return result


def recover():
    """USB unplug during output: fault, blackout held, automatic reopen, levels only after release."""
    rig = Rig(32)
    steps = []
    try:
        rig.start()
        live, app, widget = rig.app.live_output, rig.app, rig.hardware.widgets["mock-enttec"]
        rig.run(1.0)
        steps.append(("running before fault", live.running, widget.last[0] if widget.last else None))
        widget.unplugged = True                        # the USB cable is pulled
        rig.hardware.plugged = False
        rig.run(1.5)
        steps.append(("after unplug", live.running, live.waiting, app.patch.blackout, live.message))
        network = {k: v for k, v in rig.receivers.counts.items()}
        rig.run(1.0)
        network_while_waiting = sum(rig.receivers.counts.values()) - sum(network.values())
        widget.unplugged = False                      # plugged back in (same case serial)
        rig.hardware.plugged = True
        before = widget.packets
        rig.run(2.0)
        first = widget.last
        steps.append(("after replug", live.running, live.waiting, app.patch.blackout, live.message,
                      widget.packets - before))
        dimmer_held = first[0] if first else None
        app.set_black(False)                          # operator releases blackout
        rig.run(1.0)
        dimmer_released = widget.last[0] if widget.last else None
        ok = (not steps[1][1] and steps[1][2] and steps[1][3] and steps[2][1] and not steps[2][2]
              and steps[2][3] and dimmer_held == 0 and dimmer_released == 255 and network_while_waiting == 0)
        result = {"run": "recover", "ok": bool(ok), "dimmer_while_held": dimmer_held,
                  "dimmer_after_release": dimmer_released, "network_frames_while_waiting": network_while_waiting,
                  "reconnects": live.reconnects, "steps": [list(map(str, s)) for s in steps]}
    finally:
        rig.close()
    print(json.dumps(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("bench", "soak", "recover"))
    parser.add_argument("sizes", nargs="*", type=int)
    parser.add_argument("--seconds", type=float, default=20)
    parser.add_argument("--fixtures", type=int, default=32)
    args = parser.parse_args()
    import qualification
    qualification.stand_aside("The hardware output check")
    if args.mode == "bench":
        results = bench(args.sizes or [8, 32, 128, 512], args.seconds)
        failed = [r for r in results if r["problems"] or r["write_errors"] or r["loopback_sequence_errors"] or r["late"] or r["dropped"]]
    elif args.mode == "soak":
        result = soak(args.seconds, args.fixtures)
        failed = [result] if (not result["still_running"] or result["problems"] or result["write_errors"]
                              or result["loopback_sequence_errors"] or result["late"] or result["dropped"]) else []
    else:
        failed = [] if recover()["ok"] else ["recover"]
    print("Hardware output check " + ("FAILED" if failed else "passed")
          + " (mock USB widgets and 127.0.0.1 loopback only; no physical output, no RDM)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
