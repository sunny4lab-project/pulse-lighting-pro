"""Reads from ProPresenter 7 which song is on and which part of it (Verse 1, Chorus). It only reads: four GET addresses, nothing else is ever
asked, so it cannot change a slide. Official description: https://openapi.propresenter.com (ProPresenter: Settings, Network, "Enable Network").

The words of the slides come along in one of the answers. They are not kept, shown or passed on: only names of songs and parts are.
Only a computer in this building is spoken to (a private or local address), only the one a person typed, and only after "Connect"."""
import http.client
import ipaddress
import json
import socket
import threading
import time

VERSION, INDEX, ACTIVE = "/version", "/v1/presentation/slide_index", "/v1/presentation/active"
PORT = 50001                                                # what the description names; ProPresenter shows its own in Settings
EVERY, AGAIN, PATIENCE = .4, 3.0, 1.5                       # seconds between looks, after a failure, and for one answer
MOST = 8 * 2 ** 20                                          # bytes of one answer


def check_place(host, port):
    """(host, port) as typed; ValueError when it is no place in this building."""
    host = str(host).strip()
    try:
        port = int(str(port).strip())
    except ValueError:
        raise ValueError("The port is a number, such as 50001. ProPresenter shows it in Settings, Network") from None
    if not 1 <= port <= 65535:
        raise ValueError("The port is a number from 1 to 65535")
    if not 1 <= len(host) <= 253 or not all(c.isalnum() or c in ".-" for c in host):
        raise ValueError("Type the address of the computer with ProPresenter, such as 192.168.1.20, or localhost for this one")
    return host, port


def _address(host):
    """The IPv4 address, when it is in this building."""
    found = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    if not ipaddress.IPv4Address(found).is_private and not ipaddress.IPv4Address(found).is_link_local:
        raise ValueError("That address is on the internet. Pulse only speaks to a ProPresenter in the same building")
    return found


def ask(address, port, path):
    """One GET. None when there is nothing (no slide is on)."""
    connection = http.client.HTTPConnection(address, port, timeout=PATIENCE)
    try:
        connection.request("GET", path, headers={"Accept": "application/json"})
        answer = connection.getresponse()
        data = answer.read(MOST + 1)
    finally:
        connection.close()
    if answer.status in (204, 404):
        return None
    if answer.status != 200 or len(data) > MOST:
        raise OSError(f"ProPresenter answered {answer.status}")
    if not data.strip():
        return None
    return json.loads(data)


def _name(value):
    value = value if isinstance(value, str) else ""
    return "".join(c for c in value if c.isprintable()).strip()[:120]


def groups_of(answer):
    """[(name of the part, how many slides)]. Everything else of the answer, the words too, is dropped here."""
    song = answer.get("presentation") if isinstance(answer, dict) else None
    found = []
    for group in (song or {}).get("groups") or []:
        slides = group.get("slides") if isinstance(group, dict) else None
        if isinstance(slides, list):
            found.append((_name(group.get("name")), len(slides)))
    return found


def part_at(groups, index):
    for name, count in groups:
        if index < count:
            return name
        index -= count
    return ""


class ProPresenterLink:
    """Asks in a thread of its own. ``now`` is (song, part, number of the slide) or None; reading it never waits."""

    def __init__(self, asking=ask, finding=_address):
        self.asking, self.finding = asking, finding
        self.place, self.now, self.problem, self.version, self.seen = None, None, "", "", None
        self._stop, self._thread = None, None

    @property
    def on(self):
        return self._stop is not None

    @property
    def state(self):
        if not self.on:
            return "Not connected"
        if self.problem:
            return "No answer, trying again"
        if self.now is None:
            return "Connected, no slide is on" if self.version else "Connecting…"
        song, part, _number = self.now
        return f"{song} · {part}" if part else song or "Connected"

    def start(self, host, port):
        place = check_place(host, port)
        self.stop()
        self.place, self.now, self.problem, self.version = place, None, "", ""
        stop = self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(stop, place), daemon=True, name="Pulse ProPresenter")
        self._thread.start()

    def stop(self):
        stop, self._stop = self._stop, None
        if stop is not None:
            stop.set()
        self.now, self.problem = None, ""                    # the thread ends by itself after its present question

    def _run(self, stop, place):
        address, held, groups = None, None, []
        while not stop.is_set():
            try:
                if address is None:
                    address = self.finding(place[0])
                    found = self.asking(address, place[1], VERSION)
                    if not isinstance(found, dict) or "api_version" not in found:
                        raise OSError("Something answers there, but it is not ProPresenter")
                    version = _name(found.get("host_description")) or "ProPresenter"
                    if not stop.is_set():
                        self.version = version
                answer = self.asking(address, place[1], INDEX)
                at = answer.get("presentation_index") if isinstance(answer, dict) else None
                now = None
                if isinstance(at, dict) and type(at.get("index")) is int and at["index"] >= 0 and isinstance(at.get("presentation_id"), dict):
                    song = at["presentation_id"]
                    if (song.get("uuid"), song.get("name")) != held:
                        groups = groups_of(self.asking(address, place[1], ACTIVE))
                        held = song.get("uuid"), song.get("name")
                    now = _name(song.get("name")), part_at(groups, at["index"]), at["index"]
                if stop.is_set():
                    return
                self.now, self.problem, self.seen = now, "", time.monotonic()
                stop.wait(EVERY)
            except Exception as error:                       # whatever the network or the other program does: it is said, and tried again
                if stop.is_set():
                    return
                self.now, self.problem, address, held = None, str(error) or type(error).__name__, None, None
                stop.wait(AGAIN)
