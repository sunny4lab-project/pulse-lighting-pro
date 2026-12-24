"""Page layouts that follow the window, never their own content.

A page inside a scrolled canvas grows to whatever its content asks for, so a layout chosen from the page's own width
chases itself (and on macOS never settles). Everything here measures the viewport: the canvas or notebook around it."""
import tkinter as tk
from tkinter import ttk

import design_system as ds


def viewport(widget):
    """The canvas or notebook the page is seen through, which only the window sizes."""
    parent = widget.master
    while parent is not None and not isinstance(parent, (tk.Canvas, ttk.Notebook, tk.Tk, tk.Toplevel)):
        parent = parent.master
    return parent or widget.winfo_toplevel()


def on_room(widget, handler):
    """Call ``handler(width)`` with the viewport's width in design pixels, now and whenever it or the text size changes."""
    view = viewport(widget)

    def run(_event=None):
        try:
            if widget.winfo_exists() and view.winfo_width() > 2:
                handler(view.winfo_width() / ds.SYSTEM.scale)
        except tk.TclError:
            pass
    view.bind("<Configure>", run, add="+")
    ds.SYSTEM.listeners.append(lambda kind: run() if kind == "scale" else None)
    run()
    return run


def columns_by_room(widget, boxes, steps, gap=12):
    """Lay ``boxes`` out in as many columns as the viewport has room for. ``steps``: [(least width, columns)], widest
    first; the last one is used below that."""
    state = {"columns": None}

    def arrange(width):
        columns = next((count for least, count in steps if width >= least), steps[-1][1])
        if columns == state["columns"]:
            return
        state["columns"] = columns
        for index, box in enumerate(boxes):
            box.grid(row=index // columns, column=index % columns, sticky="nsew",
                     padx=(0 if index % columns == 0 else ds.px(gap), 0), pady=(0 if index < columns else ds.px(gap), 0))
        for column in range(len(boxes)):
            widget.columnconfigure(column, weight=1 if column < columns else 0,
                                   uniform="responsive" if column < columns else "")
    for index, box in enumerate(boxes):                    # until the page is seen: as designed
        box.grid(row=index // steps[0][1], column=index % steps[0][1], sticky="nsew",
                 padx=(0 if index % steps[0][1] == 0 else ds.px(gap), 0))
        widget.columnconfigure(index % steps[0][1], weight=1, uniform="responsive")
    widget._own_layout = True
    on_room(widget, arrange)
    return state


def shelf(parent, make=ttk.Frame, **options):
    """(holder, row): a row of keys that wraps inside ``holder`` and never asks the page for more width."""
    import fluid_text
    holder = make(parent, height=30, **options)
    row = make(holder, **options)
    row.place(x=0, y=0, relwidth=1)

    def follow(event):
        if event.height > 1 and int(str(holder.cget("height"))) != event.height:
            holder.configure(height=event.height)
    row.bind("<Configure>", follow, add="+")
    return holder, fluid_text.flow(row)


def wrap_to_room(row, margin):
    """A row of keys in a page that grows with its content: wrapped to the viewport's width less ``margin`` (design
    pixels), back on one line when it fits."""
    import fluid_text

    def fit(width):
        room = round((width - margin) * ds.SYSTEM.scale)
        if hasattr(row, "_fluid_pack"):
            fluid_text._unwrap_row(row)
        if row.pack_slaves() and fluid_text_need(row) > room:
            fluid_text._wrap_lines(row, room)

    def fluid_text_need(container):
        return sum(child.winfo_reqwidth() + fluid_text._pad(child.pack_info(), "padx") for child in container.pack_slaves())
    return on_room(row, fit)
