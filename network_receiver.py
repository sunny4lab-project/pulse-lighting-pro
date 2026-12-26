"""Hardware > + Add network node: one receiver by its address, or sACN multicast, by the network interface you choose.

Only writes down where a universe may go. Nothing is sent; Output does that, and only for universes you assign afterwards."""
import tkinter as tk
from tkinter import ttk

import network_interfaces
import network_route

AUTO = "Let the system choose"


class AddReceiver:
    def __init__(self, app, manager, protocol, done=None, listed=network_interfaces.interfaces):
        self.app, self.manager, self.protocol, self.done, self.listed = app, manager, protocol, done, listed
        self.key = None
        window = self.window = tk.Toplevel(app.r)
        window.title(f"Add {protocol} receiver")
        window.transient(app.r)
        outer = ttk.Frame(window, padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(1, weight=1)
        ttk.Label(outer, text=f"Add {protocol} receiver", style="PageTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        self.multicast = tk.BooleanVar(window, False)
        self.host, self.via, self.priority = tk.StringVar(window), tk.StringVar(window, AUTO), tk.StringVar(window, str(network_route.PRIORITY))
        row = 1
        if protocol == "sACN":
            for value, words in ((False, "One receiver, by its address"), (True, "Multicast: every receiver on one network that listens to the universe")):
                ttk.Radiobutton(outer, text=words, variable=self.multicast, value=value, command=self.show).grid(row=row, column=0, columnspan=2, sticky="w", pady=2)
                row += 1
        self.host_label = ttk.Label(outer, text="IP address", style="Muted.TLabel")
        self.host_box = ttk.Entry(outer, textvariable=self.host, width=30)
        self.host_row = row
        ttk.Label(outer, text="Network interface", style="Muted.TLabel").grid(row=row + 1, column=0, sticky="w", pady=4)
        self.via_box = ttk.Combobox(outer, textvariable=self.via, state="readonly", width=38)
        self.via_box.grid(row=row + 1, column=1, sticky="ew", padx=(12, 0), pady=4)
        if protocol == "sACN":
            ttk.Label(outer, text="Source priority", style="Muted.TLabel").grid(row=row + 2, column=0, sticky="w", pady=4)
            ttk.Entry(outer, textvariable=self.priority, width=6).grid(row=row + 2, column=1, sticky="w", padx=(12, 0), pady=4)
            ttk.Label(outer, text="0 to 200, usually 100. When two consoles send the same universe, receivers follow the higher one.",
                      style="Muted.TLabel", wraplength=460, justify="left").grid(row=row + 3, column=1, sticky="w", padx=(12, 0))
        self.status = ttk.Label(outer, wraplength=560, justify="left")
        self.status.grid(row=row + 4, column=0, columnspan=2, sticky="w", pady=(10, 8))
        ends = ttk.Frame(outer)
        ends.grid(row=row + 5, column=0, columnspan=2, sticky="ew")
        self.button = ttk.Button(ends, text="Add receiver", style="Primary.Compact.TButton", command=self.add)
        self.button.pack(side="left")
        ttk.Button(ends, text="Cancel", style="Compact.TButton", command=window.destroy).pack(side="right")
        window.bind("<Return>", lambda _e: self.add())
        window.bind("<Escape>", lambda _e: window.destroy())
        self.show()

    def show(self):
        many = self.multicast.get()
        self.found = self.listed()
        names = [one.words for one in self.found if not one.loopback]
        self.via_box.configure(values=names if many else [AUTO, *names])
        if many and self.via.get() not in names:
            self.via.set(names[0] if len(names) == 1 else "")          # with several, the operator says which
        elif not many and not self.via.get():
            self.via.set(AUTO)
        if many:
            self.host_label.grid_forget()
            self.host_box.grid_forget()
        else:
            self.host_label.grid(row=self.host_row, column=0, sticky="w", pady=4)
            self.host_box.grid(row=self.host_row, column=1, sticky="ew", padx=(12, 0), pady=4)
        self.tell("No network is connected." if many and not names else
                  "Every receiver on that network that is set to a universe follows it. Use the lighting network, not the building's." if many else
                  "Nothing is sent now. Assign universes to it afterwards.")

    def tell(self, words):
        self.status.configure(text=words)

    def add(self):
        via = next((one.id for one in self.found if one.words == self.via.get()), "")
        try:
            self.key = self.manager.add_network_node(self.protocol, network_route.MULTICAST if self.multicast.get() else self.host.get(),
                                                     via=via, priority=self.priority.get() if self.protocol == "sACN" else network_route.PRIORITY)
        except ValueError as exc:
            self.tell(f"{exc}.")
            return
        self.window.destroy()
        if self.done:
            self.done(self.key)
