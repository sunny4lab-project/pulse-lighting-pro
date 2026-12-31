"""Small-screen check: no clipped controls at 1280 x 720 and 1366 x 768.

    python verify_small_screens.py [--scale 100] [--sizes 1280x720,1366x768] [--json OUT]

Opens the real console (simulated show, output disarmed, no hardware) in a fresh settings folder,
visits Live, Setup and every Program workspace, and reports:
  * no-room     - a key that its neighbours pushed out: it is not shown at all
  * cut         - a key with room for its words only in the margin its look keeps free
  * squeezed    - a key as narrow as its text, though it asks for more
  * truncated   - a button or label narrower or shorter than its own text
  * outside     - a control past the window edge that is not inside a scrolled area
  * h-overflow  - a page wider than the window (its right side needs sideways scrolling)
  * essentials  - Blackout, Output, Master, and GO / HOLD (and STOP in Program) not whole and on screen
Executor fader banks scroll sideways by design and are not counted. Exit code 1 on any problem.
Each size runs in its own process."""
import argparse, json, os, subprocess, sys, tempfile, time

def child(size, scale, theme, out):
    os.environ["XDG_CONFIG_HOME"] = os.environ["LOCALAPPDATA"] = cfg = tempfile.mkdtemp()
    os.makedirs(cfg + "/PulseLightingPro")
    json.dump({"theme": theme, "ui_scale": int(scale)}, open(cfg + "/PulseLightingPro/preferences.json", "w"))
    import tkinter as tk
    from tkinter import ttk
    from pathlib import Path
    from unittest.mock import patch
    import enterprise_console
    from church_demo import write_church_demo
    w, h = map(int, size.split("x"))
    root = tk.Tk(); root.geometry(f"{w}x{h}+0+0")
    app = enterprise_console.EnterpriseConsole(root); root.geometry(f"{w}x{h}+0+0"); root.update()
    import design_system
    used = design_system.SYSTEM.theme.name, round(design_system.SYSTEM.scale * 100)
    if used != (theme, int(scale)):
        raise SystemExit(f"Not checked: the console uses {used}, not {(theme, int(scale))}")
    d = tempfile.mkdtemp(); show = Path(d) / "Sunday Service.json"; write_church_demo(show)
    if os.environ.get("PULSE_CHECK_SHOW"):
        # a copy of another show (for example long fixture and cue names); the original is not opened
        import shutil
        show = Path(d) / Path(os.environ["PULSE_CHECK_SHOW"]).name
        shutil.copyfile(os.environ["PULSE_CHECK_SHOW"], show)
    with patch("enterprise_console.filedialog.askopenfilename", return_value=str(show)), \
         patch("enterprise_console.messagebox.askyesno", return_value=True):
        app.open_project()

    def pump(t=1.0):
        end = time.time() + t
        while time.time() < end:
            root.update(); time.sleep(.02)

    TEXTY = (tk.Button, tk.Label, ttk.Button, ttk.Label, ttk.Checkbutton, ttk.Radiobutton, ttk.Menubutton,
             tk.Checkbutton, tk.Radiobutton, tk.Menubutton)

    def scrolled(widget):
        p = widget.master
        while p is not None:
            if isinstance(p, tk.Canvas) and (p.cget("yscrollcommand") or p.cget("xscrollcommand")
                                             or p.cget("scrollregion")):
                return p
            p = p.master
        return None

    def text_of(wd):
        try:
            return str(wd.cget("text"))
        except tk.TclError:
            return ""

    import tkinter.font as tkfont
    def text_need(wd):
        """Width/height the text itself needs (not the widget's minimum width in characters)."""
        try:
            f = wd.cget("font")
        except tk.TclError:
            f = ""
        if not f:
            style = ""
            try:
                style = wd.cget("style")
            except tk.TclError:
                pass
            f = ttk.Style().lookup(style or wd.winfo_class(), "font") or "TkDefaultFont"
        # Measured with the font itself. A tkinter Font made from it is a copy by family name, and on Windows the copy of
        # "Inter Medium" was another font: "No operator accounts" is drawn 148 wide there, the copy said 157.
        try:
            root.tk.call("font", "metrics", f, "-linespace")
        except tk.TclError:
            f = "TkDefaultFont"
        measure = lambda words: int(root.tk.call("font", "measure", f, words))
        linespace = int(root.tk.call("font", "metrics", f, "-linespace"))
        lines = text_of(wd).split("\n")
        wrap = 0
        try:
            wrap = int(str(wd.cget("wraplength")) or 0)
        except (tk.TclError, ValueError):
            pass
        if wrap:
            return 0, linespace - 2      # wrapping text reflows; check one line of height
        return max(measure(l) for l in lines) + 2, len(lines) * linespace - 2

    def side_room(button):
        """What the style of a key keeps free on each side of its words."""
        padding = root.tk.splitlist(ttk.Style(root).lookup(button.cget("style") or "TButton", "padding") or 0)
        return int(float(str(padding[0]))) if padding else 0

    def audit():
        rx, ry = root.winfo_rootx(), root.winfo_rooty()
        rw, rh = root.winfo_width(), root.winfo_height()
        found = []
        stack = [root]
        while stack:
            wd = stack.pop()
            stack.extend(wd.winfo_children())
            try:
                if not wd.winfo_viewable():
                    # Packed beside keys that took all the room: Tk then does not show it at all.
                    if (isinstance(wd, (ttk.Button, ttk.Menubutton)) and wd.winfo_manager() == "pack" and wd.master.winfo_viewable()
                            and text_of(wd).strip()):
                        found.append(("no-room", f"{wd.winfo_class()} {str(wd)[-60:]} '{text_of(wd)[:40]}'", [0, 0, wd.winfo_reqwidth(), wd.winfo_reqheight()]))
                    continue
            except tk.TclError:
                continue
            x, y = wd.winfo_rootx() - rx, wd.winfo_rooty() - ry
            ww, wh = wd.winfo_width(), wd.winfo_height()
            if ww <= 1 or wh <= 1:
                continue
            if isinstance(wd, tk.Canvas) and wd.cget("xscrollcommand") and not getattr(wd, "_sideways_strip", False):
                a, b = wd.xview()
                if b - a < 0.985:
                    found.append(("h-overflow", f"Canvas {str(wd)[-60:]}", [round(b - a, 3), ww]))
            canvas = scrolled(wd)
            name = f"{wd.winfo_class()} {str(wd)[-60:]} '{text_of(wd)[:40]}'"
            if canvas is None and (x + ww > rw + 1 or y + wh > rh + 1) and x < rw and y < rh:
                found.append(("outside-window", name, [x, y, ww, wh]))
            if isinstance(wd, TEXTY) and text_of(wd).strip():
                need_w, need_h = text_need(wd)
                if ww < need_w - 8 or wh < need_h - 6:
                    found.append(("truncated", name, [ww, wh, need_w, need_h]))
                elif isinstance(wd, ttk.Button) and ww - 2 * side_room(wd) < need_w - 3:      # the look keeps this room free: the word is cut there
                    found.append(("cut", name, [ww, wh, need_w + 2 * side_room(wd), need_h]))
                elif isinstance(wd, (ttk.Button, ttk.Menubutton)) and ww < need_w + 4 and ww < wd.winfo_reqwidth() - 6:
                    found.append(("squeezed", name, [ww, wh, wd.winfo_reqwidth(), wd.winfo_reqheight()]))
            if canvas is not None:
                # visible part of a scrolled item is fine, but a canvas that is itself cut by the window is not
                pass
        return found

    essential = {}
    def check_essentials():
        rw, rh = root.winfo_width(), root.winfo_height()
        rx, ry = root.winfo_rootx(), root.winfo_rooty()
        res = {}
        controls = [("blackout", app.blackout_button), ("output", app.output_button), ("master", app.master_spin)]
        mode = app.current_mode()
        if mode == "Live":
            go, hold = getattr(app, "live_keys", None) or (app.performance_deck.go_button, app.performance_deck.hold_button)
            controls += [("GO", go), ("HOLD", hold)]
        elif mode == "Program":
            controls += list(zip(("GO", "HOLD", "STOP"), app.nocturne_cues.playback_keys() or app.program_keys))
        for key, wd in controls:
            if wd is None:
                res[key] = "missing attribute"; continue
            try:
                x, y = wd.winfo_rootx() - rx, wd.winfo_rooty() - ry
                need_w, need_h = text_need(wd) if isinstance(wd, TEXTY) else (0, 0)
                canvas = scrolled(wd)
                if canvas is not None:        # on a scrolled page it must be in view without scrolling
                    top = canvas.winfo_rooty() - ry
                    if y < top or y + wd.winfo_height() > top + canvas.winfo_height():
                        res[key] = f"NOT in view {x},{y}"; continue
                if wd.winfo_width() < need_w - 4 or wd.winfo_height() < need_h - 4:
                    res[key] = f"CUT {wd.winfo_width()}x{wd.winfo_height()}"; continue
                ok = wd.winfo_viewable() and x >= 0 and y >= 0 and x + wd.winfo_width() <= rw and y + wd.winfo_height() <= rh
                res[key] = "visible" if ok else f"NOT visible {x},{y}"
            except tk.TclError as e:
                res[key] = str(e)
        return res

    report = {"size": size, "scale": scale, "theme": theme, "pages": {}}
    targets = ([("mode", "Live"), ("mode", "Setup")]
               + [("step", name) for name in ("Fixture patch", "DMX monitor", "Advanced")]
               + [("ws", lab) for lab in app.nav_buttons] + [("page", "Stage Design"), ("page", "Fixture Inventory"), ("page", "Bulk Patch"), ("page", "Pixel Mapping"),
                  ("page", "Network Routing")])
    for kind, lab in targets:
        if kind == "mode":
            app.select_mode(lab)
        elif kind == "step":
            app.select_setup_step(lab)
        elif kind == "page":
            app.select_workspace(lab, {"Fixture Inventory": "Fixtures", "Bulk Patch": "Patch", "Pixel Mapping": "Effects",
                                       "Network Routing": "Hardware"}.get(lab, "Visualizer"))
        else:
            app.nav_buttons[lab].invoke()
        pump(2.5)
        if not root.winfo_viewable():
            raise SystemExit("Not checked: the window was hidden or minimised while it was looked at")
        key = f"{kind}:{lab}"
        report["pages"][key] = {"problems": audit(), "essentials": check_essentials(),
                                "workspace": app.current_workspace(), "mode": app.current_mode()}
    json.dump(report, open(out, "w"), indent=1)
    root.destroy()


def summarise(report):
    problems = []
    for page, data in report["pages"].items():
        for kind, name, box in data["problems"]:
            problems.append((page, kind, name, box))
        for key, state in data["essentials"].items():
            if state != "visible":
                problems.append((page, "essential", key, state))
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", default="1280x720,1366x768")
    parser.add_argument("--scale", default="100")
    parser.add_argument("--theme", default="Midnight")
    parser.add_argument("--json")
    parser.add_argument("--show", help="check with a copy of this show instead of the demo")
    parser.add_argument("--child", nargs=4, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.show:
        os.environ["PULSE_CHECK_SHOW"] = os.path.abspath(args.show)
    if args.child:
        child(*args.child)
        return 0
    results, failed = {}, False
    for size in args.sizes.split(","):
        out = tempfile.mktemp(suffix=".json")
        subprocess.run([sys.executable, os.path.abspath(__file__), "--child", size, args.scale, args.theme, out],
                       check=True, timeout=900)
        report = json.load(open(out))
        problems = summarise(report)
        results[size] = {"pages": len(report["pages"]), "problems": problems}
        print(f"{size} at {args.scale} %: {len(report['pages'])} pages, {len(problems)} problems")
        for page, kind, name, box in problems:
            print(f"  {page:18s} {kind:10s} {name[-70:]} {box}")
        failed = failed or bool(problems)
    if args.json:
        json.dump(results, open(args.json, "w"), indent=1)
    print("Small-screen check " + ("FAILED" if failed else "passed") + " (simulated show, output disarmed)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
