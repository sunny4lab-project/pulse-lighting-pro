"""A sender of its own for every way out that can hang by itself, so that one stuck interface never delays the others.

Until now one thread wrote to all lines in turn. A stuck USB interface held the rest up for as long as its time limit (0.05 to
0.1 s), and a driver that ignores its time limit held them up for ever. With two or more ways out:

* the output thread keeps the timetable, lays each new frame out for every sender and goes on. It never touches an interface;
* a sender takes the newest frame only. What it was too slow for is left out (``skipped``), so a blackout is never behind
  older frames: it is the next thing that is sent;
* a sender that is busy with one line for HUNG_SECONDS is given up: its lines count as lost, and come back as any lost line
  does, held dark until the operator releases them, with a new sender;
* the lateness of every line is counted (output_stats.FrameTiming.line), so a slow interface cannot hide behind the timetable.

One way out is: a USB interface; or all network lines that leave by the same network interface, because those share its queue.
Lines without a named interface leave by whatever the system chooses and count as one. With a single way out nothing changes:
the output thread writes itself, as before."""
from threading import Condition, Event, Thread
import time

HUNG_SECONDS = .25              # five times the time limit of a USB write; at 25 frames a second, six frames
LAST_FRAME_SECONDS = .3         # how long the end of output waits for the dark frame to be handed over
CLOSE_SECONDS = .5              # and for a port that does not close


def _key(line, number):
    from network_lines import NetworkLine
    import network_route
    if isinstance(line.writer, NetworkLine):
        return "network", line.writer.via
    away = getattr(line, "away", None)
    return ("network", network_route.way(away[0])[2]) if away else ("usb", number)


def groups(lines):
    """[[line, ...]]: the lines that share a way out."""
    found = {}
    for number, line in enumerate(lines):
        found.setdefault(_key(line, number), []).append(line)
    return list(found.values())


class Lane:
    def __init__(self, output, lines):
        self.output, self.lines = output, tuple(lines)
        self.given_up = False
        self.skipped = 0                                    # frames replaced by a newer one before they could go out
        self.busy_since = None
        self._next, self._ending, self._idle = None, False, True
        self._news = Condition()
        self.thread = Thread(target=self._run, daemon=True, name=f"Pulse output {self.lines[0].name}")
        self.thread.start()

    def post(self, frames):
        with self._news:
            if self.given_up or self._ending:
                return
            if self._next is not None:
                self.skipped += 1
            self._next, self._idle = frames, False
            self._news.notify_all()

    def hangs(self, now):
        since = self.busy_since
        return not self.given_up and since is not None and now - since > HUNG_SECONDS

    def settled(self, until):
        """True when nothing is left to send; waits until then at the longest."""
        with self._news:
            return self._news.wait_for(lambda: self._idle or self.given_up, max(0, until - time.perf_counter())) and not self.given_up

    def end(self):
        """Send what is laid out, then stop."""
        with self._news:
            self._ending = True
            self._news.notify_all()

    def _run(self):
        import output_scheduling
        output_scheduling.boost_output_thread()
        while True:
            with self._news:
                if self._next is None:
                    self._idle = True
                    self._news.notify_all()
                    self._news.wait_for(lambda: self._next is not None or self._ending or self.given_up)
                if self.given_up or self._next is None:
                    return
                frames, self._next = self._next, None
            for line in self.lines:
                if line.lost or self.given_up:
                    continue
                self.busy_since = time.perf_counter()
                try:
                    self.output._hand_over(line, frames, self)
                except OSError:
                    pass                                    # noted with the line, which is out now
                self.busy_since = None


def settle(lanes, seconds):
    """The lanes that still have something to send after that many seconds."""
    until = time.perf_counter() + seconds
    return [lane for lane in lanes if not lane.given_up and any(not line.lost for line in lane.lines) and not lane.settled(until)]


def stop(lanes, seconds=CLOSE_SECONDS):
    """End all senders. Returns those that hang: their threads are left behind, they hold nothing but their own port."""
    for lane in lanes:
        lane.end()
    until = time.perf_counter() + seconds
    for lane in lanes:
        lane.thread.join(max(0, until - time.perf_counter()) if not lane.given_up else 0)
    hanging = [lane for lane in lanes if lane.thread.is_alive()]
    for lane in hanging:
        lane.given_up = True
    return hanging


def finish(work, seconds):
    """Do ``work`` in a thread of its own and wait that long at the most. True when it is done; its OSError is raised here."""
    done, failed = Event(), []

    def run():
        try:
            work()
        except Exception as exc:
            failed.append(exc)
        done.set()
    Thread(target=run, daemon=True, name="Pulse port closing").start()
    if not done.wait(seconds):
        return False
    if failed and isinstance(failed[0], OSError):
        raise failed[0]
    return True
