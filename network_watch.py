"""What happened on the output lines in this session: output on and off, a line lost, back, released, and errors.

Asked once a second from the reports each line keeps of itself; it only reads. No Tk, nothing is sent."""
import time

KEEP = 200


class LineLog:
    def __init__(self, clock=time.time):
        self.clock, self.events = clock, []                 # newest last: (time, kind, line, words, more)
        self.errors, self.last_error_at = 0, None
        self._session, self._before = None, {}

    def add(self, kind, line, words, more="", at=None):
        self.events.append((self.clock() if at is None else at, kind, line, words, more))
        del self.events[:-KEEP]

    def look(self, session, fault=""):
        """Compare the lines with how they were a second ago."""
        reports = session.reports() if session is not None and hasattr(session, "reports") else None
        if session is not self._session:
            if self._session is not None:
                self.add("bad" if fault else "off", "", fault or "Output off")
            self._session, self._before = session, {}
            if reports is not None:
                universes = sum(len(r["universes"]) for r in reports)
                self.add("good", "", "Output on", f"{universes:,} universe{'' if universes == 1 else 's'} on {len(reports)} line{'' if len(reports) == 1 else 's'}")
        if reports is None:
            return
        for r in reports:
            name = r["title"], r["universes"]
            before = self._before.get(name, {"state": "Starting", "errors": 0, "returns": 0})
            if r["errors"] > before["errors"]:
                self.errors += r["errors"] - before["errors"]
                self.last_error_at = r["last_error_at"]
            if r["state"] == "Not sending" and before["state"] != "Not sending":
                others = len(reports) - 1
                self.add("bad", r["title"], r["why"] or r["last_error"] or "not sending", (f"The other {others} line{'' if others == 1 else 's'} went on. " if others else "") + "Pulse tries again every second.", r["last_error_at"])
            elif r["state"] == "Held dark" and before["state"] != "Held dark":
                self.add("warn", r["title"], "is back and held dark")
            elif r["state"] == "Sending" and before["state"] == "Held dark":
                self.add("good", r["title"], "released: it follows the show again")
            self._before[name] = {"state": r["state"], "errors": r["errors"], "returns": r["returns"]}
