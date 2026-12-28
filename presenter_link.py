"""Reads from a presentation program which song is on and which part of it (Verse 1, Chorus). It only reads: the few GET addresses that stand
here, nothing else is ever asked, so it cannot change a slide.

  ProPresenter 7   official description: https://openapi.propresenter.com
  OpenLP 3         its published source, openlp/core/api/versions/v2 (the remote control, port 4316)
  FreeShow         https://freeshow.app/api and its published source (the REST port, 5506). There a GET can also command, so only its
                   questions ("get_...") are ever sent
Any other program tells Pulse itself, by a MIDI note or OSC: see music_deck.signal and /pulse/slide in osc_input.

The words of the slides come along in one of the answers. They are not kept, shown or passed on: only names of songs and parts are.
Only a computer in this building is spoken to (a private or local address), only the one a person typed, and only after "Connect"."""
import http.client
import ipaddress
import json
import socket
import threading
import time

VERSION, INDEX, ACTIVE = "/version", "/v1/presentation/slide_index", "/v1/presentation/active"
LP_SYSTEM, LP_LIVE = "/api/v2/core/system", "/api/v2/controller/live-item"
FS_OUTPUT, FS_GROUP = "/?action=get_output", "/?action=get_output_group_name"
EVERY, AGAIN, PATIENCE = .4, 3.0, 1.5                       # seconds between looks, after a failure, and for one answer
MOST = 8 * 2 ** 20                                          # bytes of one answer


def check_place(host, port):
    """(host, port) as typed; ValueError when it is no place in this building."""
    host = str(host).strip()
    try:
        port = int(str(port).strip())
    except ValueError:
        raise ValueError("The port is a number, such as 50001. The other program shows it in its settings") from None
    if not 1 <= port <= 65535:
        raise ValueError("The port is a number from 1 to 65535")
    if not 1 <= len(host) <= 253 or not all(c.isalnum() or c in ".-" for c in host):
        raise ValueError("Type the address of the computer with the slides, such as 192.168.1.20, or localhost for this one")
    return host, port


def _address(host):
    """The IPv4 address, when it is in this building."""
    found = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    if not ipaddress.IPv4Address(found).is_private and not ipaddress.IPv4Address(found).is_link_local:
        raise ValueError("That address is on the internet. Pulse only speaks to a program in the same building")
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
    if answer.status in (401, 403):
        raise OSError("It asks for a password. Pulse does not send one: switch the password off there, for reading")
    if answer.status != 200 or len(data) > MOST:
        raise OSError(f"It answered {answer.status}")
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


class ProPresenter:
    """``ask``: one GET of this program. ``begin`` says who answers; ``now`` is (song, part, number of the slide) or None."""
    port = 50001                                            # what the description names; ProPresenter shows its own

    def __init__(self, ask):
        self.ask, self.held, self.groups = ask, None, []

    def begin(self):
        found = self.ask(VERSION)
        if not isinstance(found, dict) or "api_version" not in found:
            raise OSError("Something answers there, but it is not ProPresenter")
        return _name(found.get("host_description")) or "ProPresenter"

    def now(self):
        answer = self.ask(INDEX)
        at = answer.get("presentation_index") if isinstance(answer, dict) else None
        if not isinstance(at, dict) or type(at.get("index")) is not int or at["index"] < 0 or not isinstance(at.get("presentation_id"), dict):
            return None
        song = at["presentation_id"].get("uuid"), at["presentation_id"].get("name")
        if song != self.held:
            self.groups, self.held = groups_of(self.ask(ACTIVE)), song
        return _name(song[1]), part_at(self.groups, at["index"]), at["index"]


class OpenLP:
    port = 4316
    PARTS = {"V": "Verse", "C": "Chorus", "B": "Bridge", "P": "Pre-Chorus", "I": "Intro", "E": "Ending", "O": "Other"}

    def __init__(self, ask):
        self.ask = ask

    def begin(self):
        found = self.ask(LP_SYSTEM)
        if not isinstance(found, dict) or "api_version" not in found or "websocket_port" not in found:
            raise OSError("Something answers there, but it is not OpenLP")
        return "OpenLP"

    def now(self):
        item = self.ask(LP_LIVE)
        if not isinstance(item, dict) or not item.get("title"):
            return None
        slides = item.get("slides")
        tag = slides[0].get("tag") if isinstance(slides, list) and slides and isinstance(slides[0], dict) else ""
        if type(tag) is int:                                # a picture or a presentation: only the number of the slide
            return _name(item["title"]), "", tag - 1
        tag = _name(tag)
        part = self.PARTS.get(tag[:1].upper())
        part = f"{part} {tag[1:]}" if part and tag[1:].isdecimal() else tag
        return _name(item["title"]), part, 0


class FreeShow:
    port = 5506

    def __init__(self, ask):
        self.ask, self.held, self.name = ask, None, ""

    def value(self, path):
        answer = self.ask(path)
        return answer.get("data") if isinstance(answer, dict) else None

    def begin(self):
        found = self.ask(FS_OUTPUT)
        if found is not None and (not isinstance(found, dict) or found.get("action") != "get_output"):
            raise OSError("Something answers there, but it is not FreeShow")
        return "FreeShow"

    def now(self):
        out = self.value(FS_OUTPUT)
        slide = out.get("slide") if isinstance(out, dict) else None
        show = slide.get("id") if isinstance(slide, dict) else None
        if not isinstance(show, str) or not 1 <= len(show) <= 64 or not show.isalnum():
            return None
        if show != self.held:
            found = self.value('/?action=get_show&data=%7B%22id%22%3A%22' + show + '%22%7D')
            self.name, self.held = _name(found.get("name")) if isinstance(found, dict) else "", show
        index = slide.get("index")
        return self.name, _name(self.value(FS_GROUP)), index if type(index) is int else 0


PROGRAMS = {"ProPresenter 7": ProPresenter, "OpenLP": OpenLP, "FreeShow": FreeShow}


class SlideLink:
    """Asks in a thread of its own. ``now`` is (song, part, number of the slide) or None; reading it never waits."""

    def __init__(self, asking=ask, finding=_address):
        self.asking, self.finding, self.program = asking, finding, "ProPresenter 7"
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

    def start(self, host, port, program="ProPresenter 7"):
        place = check_place(host, port)
        if program not in PROGRAMS:
            raise ValueError("Unknown presentation program")
        self.stop()
        self.program = program
        self.place, self.now, self.problem, self.version = place, None, "", ""
        stop = self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(stop, place, PROGRAMS[program]), daemon=True, name="Pulse slides")
        self._thread.start()

    def stop(self):
        stop, self._stop = self._stop, None
        if stop is not None:
            stop.set()
        self.now, self.problem = None, ""                    # the thread ends by itself after its present question

    def _run(self, stop, place, kind):
        reader = None
        while not stop.is_set():
            try:
                if reader is None:
                    address = self.finding(place[0])
                    new = kind(lambda path: self.asking(address, place[1], path))
                    version = new.begin()
                    if stop.is_set():
                        return
                    reader, self.version = new, version
                now = reader.now()
                if stop.is_set():
                    return
                self.now, self.problem, self.seen = now, "", time.monotonic()
                stop.wait(EVERY)
            except Exception as error:                       # whatever the network or the other program does: it is said, and tried again
                if stop.is_set():
                    return
                self.now, self.problem, reader = None, str(error) or type(error).__name__, None
                stop.wait(AGAIN)
