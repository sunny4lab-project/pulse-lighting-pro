"""Text-size and theme change timing on the running application (``--measure-interface OUT.json``).

Used for acceptance on the real installed application on each platform. Each page is shown, then
the text size goes 150 → 200 → 100 % and the theme Studio Light → Graphite → the operator's theme;
every change is timed to the end of its redraw (``update``). The operator's text size and theme are
restored afterwards and not saved. Nothing is sent to any interface.
"""
import time

import design_system as ds

PAGES = (("Live", lambda app: app.select_mode("Live")),
         ("Programmer", lambda app: app.select_workspace("Enterprise programmer", "Programmer")),
         ("Hardware", lambda app: app.select_workspace("Network Center", "Hardware")),
         ("Fixtures", lambda app: app.select_workspace("Fixtures")),
         ("Setup", lambda app: app.select_mode("Setup")))


def measure_interface(app, root, settle=.3):
    system = ds.SYSTEM
    theme, scale = system.theme.name, round(system.scale * 100)
    result = {"pages": {}, "window": None}
    root.geometry("1536x1024")
    try:
        for name, show in PAGES:
            show(app)
            end = time.monotonic() + settle
            while time.monotonic() < end:
                root.update()
            sizes, themes = [], []
            for percent in (150, 200, 100):
                began = time.perf_counter()
                system.set_scale(percent)
                root.update()
                sizes.append(round((time.perf_counter() - began) * 1000))
            for other in ("Studio Light", "Graphite", theme if theme not in ("Studio Light", "Graphite") else "Midnight"):
                began = time.perf_counter()
                system.set_theme(other)
                root.update()
                themes.append(round((time.perf_counter() - began) * 1000))
            result["pages"][name] = {"scale_ms": sizes, "theme_ms": themes}
        result["window"] = [root.winfo_width(), root.winfo_height()]
        every = [v for page in result["pages"].values() for v in page["scale_ms"]]
        result["scale_ms_max"], result["theme_ms_max"] = max(every), max(
            v for page in result["pages"].values() for v in page["theme_ms"])
    finally:
        system.set_scale(scale)
        system.set_theme(theme)
    return result
