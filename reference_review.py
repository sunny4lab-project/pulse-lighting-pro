"""A person checks the marks that the recognition is measured against (Phase 6). Opened from Stage Studio, Check.

    folder/NAME.jpg            the photo
    folder/NAME.truth.json     marks to check: [{"kind", "on", "box"}], made by a model
    folder/NAME.answer.json    what a finder answered; the reviewer never sees it before the end
    folder/NAME.reviewed.json  written here: the marks as the person left them, who it was, and when

A photo counts as reviewed only when the person says so for that photo and has given a name. Whoever made the finder should
not be the reviewer. The marks are shown to the person, so this is a check, not a fresh, independent marking; the result says so.
"""
import json
import os
import time
import tkinter as tk
from tkinter import filedialog, ttk

from fixture_finder import family, score

KINDS = {"Lamp, on": ("light", True), "Lamp, off": ("light", False), "Truss or pipe": ("truss or pipe", True),
         "Screen or LED wall": ("LED wall or screen", True), "Front edge of the stage": ("stage edge", True), "Cannot be counted": ("ignore", True)}
COLOURS = {"Lamp, on": "#3df58c", "Lamp, off": "#ff6a5e", "Truss or pipe": "#ffb23e", "Screen or LED wall": "#ff5cf0",
           "Front edge of the stage": "#49b7ff", "Cannot be counted": "#8d99a6"}
GROUPS = ("light", "truss or pipe", "LED wall or screen", "stage edge")


def word(mark):
    return next(w for w, (kind, on) in KINDS.items() if kind == mark["kind"] and (kind != "light" or on == bool(mark.get("on"))))


def photos(folder):
    """Names with a photo and marks to check."""
    return sorted(n[:-11] for n in os.listdir(folder) if n.endswith(".truth.json") and os.path.exists(os.path.join(folder, n[:-11] + ".jpg")))


def read(folder, name, what):
    try:
        with open(os.path.join(folder, f"{name}.{what}.json"), encoding="utf-8") as source:
            return json.load(source)
    except (OSError, ValueError):
        return None


def _middle(item):
    left, top, right, bottom = item["box"] if "box" in item else (item[k] for k in ("left", "top", "right", "bottom"))
    return {"kind": item["kind"], "x": (left + right) / 2, "y": (top + bottom) / 2, "w": right - left, "h": bottom - top}


def compare(found, truth, width):
    """{group: {"right", "wrong", "missed"}} by the same rule as measure_recognition.py."""
    aside, result = [t["box"] for t in truth if t["kind"] == "ignore"], {}
    for group in GROUPS:
        one = [_middle(f) for f in found if family(f["kind"]) == group]
        two = [_middle(t) for t in truth if t["kind"] == group]
        result[group] = {k: v for k, v in score(one, two, .015 * width, aside).items() if k in ("right", "wrong", "missed")}
    return result


def result_of(folder, width=1500):
    """What the reviewed photos say: {"photos", "reviewers", "marks", "finder"}. Photos that were not reviewed are left out."""
    total = {"photos": 0, "of": 0, "reviewers": [], "changed": {"removed": 0, "added": 0, "kept": 0},
             "finder": {g: {"right": 0, "wrong": 0, "missed": 0} for g in GROUPS}}
    for name in photos(folder):
        total["of"] += 1
        reviewed, first, answer = (read(folder, name, w) for w in ("reviewed", "truth", "answer"))
        if not reviewed or not reviewed.get("reviewer") or not reviewed.get("done"):
            continue
        total["photos"] += 1
        if reviewed["reviewer"] not in total["reviewers"]:
            total["reviewers"].append(reviewed["reviewer"])
        same = lambda a, b: a["kind"] == b["kind"] and a["box"] == b["box"] and bool(a.get("on", True)) == bool(b.get("on", True))
        kept = sum(any(same(m, t) for t in reviewed["marks"]) for m in first)
        for key, value in (("kept", kept), ("removed", len(first) - kept), ("added", len(reviewed["marks"]) - kept)):
            total["changed"][key] += value
        for group, counts in compare((answer or {}).get("items", []), reviewed["marks"], reviewed.get("width", width)).items():
            for key in counts:
                total["finder"][group][key] += counts[key]
    return total


def words_of(result):
    """The result for people."""
    if not result["photos"]:
        return "No photo is reviewed yet."
    changed = result["changed"]
    lines = [f"{result['photos']} of {result['of']} photos checked by {', '.join(result['reviewers'])}. Marks kept {changed['kept']}, removed or "
             f"changed {changed['removed']}, added {changed['added']}."]
    names = {"light": "lamps", "truss or pipe": "trusses", "LED wall or screen": "screens", "stage edge": "stage edges"}
    for group, r in result["finder"].items():
        there, named = r["right"] + r["missed"], r["right"] + r["wrong"]
        if there:
            lines.append(f"Claude found {r['right']} of {there} {names[group]} ({r['right'] / there * 100:.0f} %)" +
                         (f"; {r['right'] / named * 100:.0f} % of what it named was right." if named else "."))
    lines.append("The marks were shown to the reviewer, who corrected them; they were not made afresh.")
    return "\n".join(lines)


class ReviewWindow:
    def __init__(self, parent, folder):
        self.folder, self.names, self.index, self.marks, self.zoom = folder, photos(folder), 0, [], 1.0
        self.picture, self.image, self.chosen, self.drag, self.history = None, None, None, None, []
        window = self.window = tk.Toplevel(parent)
        window.title("Check the reference photos")
        window.geometry(f"{min(1340, window.winfo_screenwidth() - 40)}x{min(840, window.winfo_screenheight() - 90)}")
        body = ttk.Frame(window, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Are these marks right?", style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(body, style="Muted.TLabel", wraplength=1200, justify="left",
                  text="Look at every mark. Click a wrong one and press Remove. For something that is missing, choose what it is, press Add, and draw a box "
                       "round it. Mark a crowded or unclear spot as “Cannot be counted”. When the whole photo is right, press the key at the bottom right.").pack(anchor="w")
        row = ttk.Frame(body)
        row.pack(fill="x", pady=8)
        ttk.Label(row, text="Your name").pack(side="left")
        self.reviewer = tk.StringVar(window, value=next((r["reviewer"] for n in self.names if (r := read(folder, n, "reviewed")) and r.get("reviewer")), ""))
        ttk.Entry(row, textvariable=self.reviewer, width=18).pack(side="left", padx=(6, 18))
        self.kind = tk.StringVar(window, value=next(iter(KINDS)))
        ttk.Combobox(row, textvariable=self.kind, values=tuple(KINDS), state="readonly", width=20).pack(side="left", padx=(0, 6))
        self.adding = False
        self.add_key = self.button(row, "Add", self.toggle_add)
        self.button(row, "Remove", self.remove)
        self.button(row, "It is another kind", self.rekind)
        self.button(row, "Undo", self.undo)
        self.button(row, "−", lambda: self.set_zoom(self.zoom / 1.5))
        self.button(row, "+", lambda: self.set_zoom(self.zoom * 1.5))
        hold = ttk.Frame(body)
        hold.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(hold, highlightthickness=0, background="#05090f")
        across, down = ttk.Scrollbar(hold, orient="horizontal", command=self.canvas.xview), ttk.Scrollbar(hold, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=across.set, yscrollcommand=down.set)
        down.pack(side="right", fill="y")
        across.pack(side="bottom", fill="x")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.words = ttk.Label(body, wraplength=1200, justify="left")
        self.words.pack(anchor="w", pady=(8, 0))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        self.button(row, "‹ Photo before", lambda: self.go(-1))
        self.button(row, "Next photo ›", lambda: self.go(1))
        self.button(row, "Result", self.show_result)
        ttk.Button(row, text="This photo is right now", style="Primary.Compact.TButton", command=self.done).pack(side="right")
        window.update_idletasks()
        if self.names:
            self.index = next((i for i, n in enumerate(self.names) if not (read(folder, n, "reviewed") or {}).get("done")), 0)
            self.open()
        else:
            self.words.configure(text="There are no photos with marks in this folder.")

    def button(self, parent, text, command):
        made = ttk.Button(parent, text=text, style="Compact.TButton", width=0, command=command)
        made.pack(side="left", padx=(0, 6))
        return made

    @property
    def name(self):
        return self.names[self.index]

    def open(self):
        from PIL import Image
        with Image.open(os.path.join(self.folder, self.name + ".jpg")) as source:
            self.picture = source.convert("RGB")
        reviewed = read(self.folder, self.name, "reviewed")
        self.marks = [dict(m) for m in (reviewed["marks"] if reviewed else read(self.folder, self.name, "truth") or [])]
        self.chosen, self.history = None, []
        room = max(400, self.canvas.winfo_width()), max(300, self.canvas.winfo_height())
        self.set_zoom(min(room[0] / self.picture.width, room[1] / self.picture.height))

    def set_zoom(self, zoom):
        self.zoom = max(.2, min(4.0, zoom))
        size = round(self.picture.width * self.zoom), round(self.picture.height * self.zoom)
        shown = self.picture.resize(size)
        self.image = tk.PhotoImage(master=self.window, data=b"P6 %d %d 255\n" % size + shown.tobytes(), format="ppm")
        self.canvas.configure(scrollregion=(0, 0, *size))
        self.draw()

    def draw(self, rubber=None):
        c, k = self.canvas, self.zoom
        c.delete("all")
        c.create_image(0, 0, image=self.image, anchor="nw")
        for mark in self.marks:
            c.create_rectangle(*(v * k for v in mark["box"]), outline=COLOURS[word(mark)], width=4 if mark is self.chosen else 2,
                               dash=(4, 3) if mark["kind"] == "ignore" else ())
        if rubber:
            c.create_rectangle(*(v * k for v in rubber), outline="#ffffff", dash=(3, 3))
        done = sum(bool((read(self.folder, n, "reviewed") or {}).get("done")) for n in self.names)
        self.words.configure(text=f"Photo {self.index + 1} of {len(self.names)} · {done} finished · {len(self.marks)} marks." +
                             (f" Chosen: {word(self.chosen)}." if self.chosen else " Drag a box round what is missing." if self.adding else ""))

    def at(self, event):
        return self.canvas.canvasx(event.x) / self.zoom, self.canvas.canvasy(event.y) / self.zoom

    def press(self, event):
        x, y = self.at(event)
        if self.adding:
            self.drag = (x, y)
            return
        hit = [m for m in self.marks if m["box"][0] - 4 <= x <= m["box"][2] + 4 and m["box"][1] - 4 <= y <= m["box"][3] + 4]
        self.chosen = min(hit, key=lambda m: (m["box"][2] - m["box"][0]) * (m["box"][3] - m["box"][1]), default=None)      # the smallest one under the finger
        self.draw()

    def move(self, event):
        if self.drag:
            x, y = self.at(event)
            self.draw((min(x, self.drag[0]), min(y, self.drag[1]), max(x, self.drag[0]), max(y, self.drag[1])))

    def release(self, event):
        if not self.drag:
            return
        (x0, y0), (x, y), self.drag = self.drag, self.at(event), None
        box = [max(0, round(min(x0, x))), max(0, round(min(y0, y))), min(self.picture.width, round(max(x0, x))), min(self.picture.height, round(max(y0, y)))]
        if box[2] - box[0] >= 4 and box[3] - box[1] >= 4:
            self.remember()
            kind, on = KINDS[self.kind.get()]
            self.marks.append({"kind": kind, **({"on": on} if kind == "light" else {}), "box": box})
            self.chosen = self.marks[-1]
            self.keep(False)
        self.draw()

    def toggle_add(self):
        self.adding, self.chosen = not self.adding, None
        self.add_key.configure(text="Stop adding" if self.adding else "Add")
        self.draw()

    def remember(self):
        self.history.append([dict(m) for m in self.marks])

    def undo(self):
        if self.history:
            self.marks, self.chosen = self.history.pop(), None
            self.keep(False)
            self.draw()

    def remove(self):
        if self.chosen in self.marks:
            self.remember()
            self.marks.remove(self.chosen)
            self.chosen = None
            self.keep(False)
            self.draw()

    def rekind(self):
        if self.chosen in self.marks:
            self.remember()
            kind, on = KINDS[self.kind.get()]
            self.chosen.pop("on", None)
            self.chosen.update(kind=kind, **({"on": on} if kind == "light" else {}))
            self.keep(False)
            self.draw()

    def keep(self, done):
        """Every change is saved at once; a changed photo is no longer finished until the person says so again."""
        path = os.path.join(self.folder, self.name + ".reviewed.json")
        with open(path + ".new", "w", encoding="utf-8") as out:
            json.dump({"reviewer": self.reviewer.get().strip()[:60], "at": time.strftime("%Y-%m-%d %H:%M"), "done": done, "width": self.picture.width,
                       "marks": self.marks}, out)
        os.replace(path + ".new", path)

    def done(self):
        if not self.reviewer.get().strip():
            self.words.configure(text="Type your name at the top first: a check counts only with a name.")
            return
        self.keep(True)
        if all((read(self.folder, n, "reviewed") or {}).get("done") for n in self.names):
            self.show_result()
        else:
            self.go(1)

    def go(self, step):
        self.index = (self.index + step) % len(self.names)
        self.open()

    def show_result(self):
        result = result_of(self.folder)
        with open(os.path.join(self.folder, "RESULT.json"), "w", encoding="utf-8") as out:
            json.dump(result, out, indent=1)
        self.words.configure(text=words_of(result))


def choose(parent):
    """Ask for the folder with the reference photos and open it."""
    folder = filedialog.askdirectory(parent=parent, title="Choose the folder “Reference photos to check”")
    return ReviewWindow(parent, folder) if folder else None
