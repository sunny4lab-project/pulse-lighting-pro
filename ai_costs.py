"""What asking Claude costs, and the limit the operator sets (Phase 6). Pure arithmetic and one small file; no network, no Tk.

The company sends the real bill. This file keeps Pulse's own account of it: before a request the most it can cost is written
down and counted, afterwards that is replaced by what the answer says was used. So the limit holds even when the connection
breaks, the program ends in the middle, or two windows ask at once. When the account cannot be read or written, nothing is
asked: a limit that is not certain is no limit.
"""
import json
import math
import os
import threading
import time
import uuid

# US dollars for a million tokens (what is sent, what is answered). From the company's price page, December 2026.
PRICES = {"claude-opus-5-6": (4.0, 20.0), "claude-opus-5-5": (4.0, 20.0), "claude-opus-5": (5.0, 25.0), "claude-opus-4-8": (5.0, 25.0),
          "claude-sonnet-5": (2.0, 10.0), "claude-sonnet-5-5": (2.0, 10.0)}
DEAREST = (5.0, 25.0)                      # for a model that is not listed: never too little
PRICED = "December 2026"
WORDS = {"photo": 1900, "scenes": 1700}    # tokens of the question itself, rounded up
ANSWER = {"photo": 3500, "scenes": 1800}   # a usual answer, thinking included
LONGEST = {"photo": 16000, "scenes": 8000}
DEFAULTS = {"month": 5.0, "day": 2.0}
HIGHEST = 1000.0


class LimitReached(RuntimeError):
    """Says in the operator's words why nothing was asked."""


def picture_tokens(width, height):
    return math.ceil(width / 28) * math.ceil(height / 28)


def usual(kind, picture=0):
    """What a request will probably cost, in dollars."""
    first = PRICES["claude-opus-5-6"]
    return ((WORDS[kind] + picture) * first[0] + ANSWER[kind] * first[1]) / 1e6


def most(kind, picture=0):
    """The most it can cost: the longest answer, and a second model that is asked when the first one declines."""
    first = PRICES["claude-opus-5-6"]
    return ((WORDS[kind] + picture) * (first[0] + DEAREST[0]) + LONGEST[kind] * DEAREST[1]) / 1e6


def cost(usage):
    """Dollars for [{"model", "sent", "answered"}], one entry for each model that worked on it."""
    total = 0.0
    for part in usage:
        price = PRICES.get(part.get("model"), DEAREST)
        total += (max(0, part.get("sent", 0)) * price[0] + max(0, part.get("answered", 0)) * price[1]) / 1e6
    return total


def money(dollars):
    """"8 cents", "$1.20"."""
    if dollars <= 0:
        return "nothing"
    if dollars < .01:
        return "less than 1 cent"
    if dollars < .995:
        cents = round(dollars * 100)
        return f"{cents} cent" + ("" if cents == 1 else "s")
    return f"${dollars:,.2f}"


class Account:
    """The file of requests. ``limits`` {"month", "day"} in dollars are kept in the same folder."""

    def __init__(self, folder, clock=time.time):
        self.folder, self.clock = str(folder), clock
        self.path, self.limits_path = (os.path.join(self.folder, n) for n in ("claude-usage.jsonl", "claude-limits.json"))
        self.lock = threading.Lock()

    # ----- limits
    @property
    def limits(self):
        """The operator's limits. A damaged file counts as zero: nothing is asked until limits are set again."""
        if not os.path.exists(self.limits_path):
            return dict(DEFAULTS)
        try:
            with open(self.limits_path, encoding="utf-8") as source:
                return self.checked(json.load(source))
        except (OSError, ValueError, TypeError, KeyError):
            return {"month": 0.0, "day": 0.0}

    @staticmethod
    def checked(limits):
        result = {}
        for key, word in (("month", "month"), ("day", "day")):
            value = limits[key]
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= HIGHEST:
                raise ValueError(f"The limit for a {word} is an amount from 0 to {HIGHEST:,.0f} dollars")
            result[key] = float(value)
        if result["day"] > result["month"]:
            raise ValueError("The limit for a day cannot be higher than the limit for a month")
        return result

    def set_limits(self, **limits):
        limits = self.checked(limits)
        os.makedirs(self.folder, exist_ok=True)
        unfinished = self.limits_path + ".new"
        with open(unfinished, "w", encoding="utf-8") as out:
            json.dump(limits, out)
        os.replace(unfinished, self.limits_path)

    # ----- the account
    def _lines(self):
        try:
            with open(self.path, encoding="utf-8") as source:
                lines = source.read().splitlines()
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeDecodeError) as error:
            raise LimitReached("Pulse cannot read its account of what Claude has cost, so it does not ask.") from error
        entries = {}
        for number, line in enumerate(lines):
            try:
                entry = json.loads(line)
                if not (math.isfinite(entry["cost"]) and math.isfinite(entry["at"]) and entry["cost"] >= 0):
                    raise ValueError
                entries.setdefault(entry["id"], {}).update(entry)
            except (ValueError, KeyError, TypeError) as error:
                if number == len(lines) - 1:                   # the last line, cut off by a crash: its request is counted already
                    continue
                raise LimitReached("Pulse's account of what Claude has cost is damaged, so it does not ask. Open “Costs, "
                                   "limit and key” to begin a new one.") from error
        return entries

    def _add(self, entry):
        try:
            os.makedirs(self.folder, exist_ok=True)
            cut = os.path.exists(self.path) and os.path.getsize(self.path) and not self._ends_well()
            with open(self.path, "a", encoding="utf-8") as out:
                out.write(("\n" if cut else "") + json.dumps(entry) + "\n")
                out.flush()
                os.fsync(out.fileno())
        except OSError as error:
            raise LimitReached("Pulse cannot write down what Claude costs, so it does not ask.") from error

    def _ends_well(self):
        with open(self.path, "rb") as source:
            source.seek(-1, os.SEEK_END)
            return source.read(1) == b"\n"

    def spent(self):
        """{"month", "day", "ever", "requests"} in dollars; requests still open count with the most they can cost."""
        now, result = time.localtime(self.clock()), {"month": 0.0, "day": 0.0, "ever": 0.0, "requests": 0}
        for entry in self._lines().values():
            at = time.localtime(entry["at"])
            result["ever"] += entry["cost"]
            result["requests"] += 1
            if at[:2] == now[:2]:
                result["month"] += entry["cost"]
                if at[:3] == now[:3]:
                    result["day"] += entry["cost"]
        return result

    def recent(self, count=10):
        return sorted(self._lines().values(), key=lambda e: -e["at"])[:count]

    def left(self):
        """Dollars that may still be spent now."""
        spent, limits = self.spent(), self.limits
        return max(0.0, min(limits["month"] - spent["month"], limits["day"] - spent["day"]))

    def begin(self, what, worst):
        """Count ``worst`` dollars and return the request's number, or raise LimitReached. Call before anything is sent."""
        with self.lock:
            spent, limits = self.spent(), self.limits
            for key, word in (("day", "today"), ("month", "this month")):
                if spent[key] + worst > limits[key] + 1e-9:
                    raise LimitReached(f"Not asked: it could cost up to {money(worst)}, and with {money(spent[key])} used {word} that would pass "
                                       f"your limit of ${limits[key]:.2f}. Everything else goes on working. You can change the limit under “Costs, limit and key”.")
            number = uuid.uuid4().hex
            self._add({"id": number, "at": self.clock(), "what": str(what)[:60], "cost": round(worst, 6), "state": "open"})
            return number

    def finish(self, number, usage=None, certain=True):
        """Replace the counted worst case by the real cost. ``usage`` None and not ``certain``: nobody knows, so it stays."""
        with self.lock:
            entry = self._lines().get(number)
            if entry is None:
                return 0.0
            paid = cost(usage) if usage is not None else 0.0 if certain else entry["cost"]
            self._add({"id": number, "at": entry["at"], "cost": round(paid, 6), "state": "known" if certain else "not known, counted in full",
                       "usage": usage or []})
            return paid

    def reset_damaged(self):
        """Put a damaged account aside (it is kept) and begin a new one that starts with the whole month's limit used."""
        with self.lock:
            limits = self.limits
            if os.path.exists(self.path):
                os.replace(self.path, self.path + f".damaged-{int(self.clock())}")
            self._add({"id": uuid.uuid4().hex, "at": self.clock(), "what": "Unknown costs before the account was reset", "cost": limits["month"],
                       "state": "not known, counted in full"})
