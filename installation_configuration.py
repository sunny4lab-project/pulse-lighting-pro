"""Enter reviewed physical routes and safety envelopes inside the console."""
from tkinter import simpledialog

from commissioning import MANUAL_ATTRIBUTES
from hardware_drivers import USB_DRIVERS
from usb_discovery import usb_interfaces


class ConfigurationCancelled(Exception):
    pass


def configure_installation(parent, patch):
    """Return one complete reviewed configuration or leave the previous one intact."""
    def ask(title, prompt, initial=""):
        value = simpledialog.askstring(title, prompt, initialvalue=initial, parent=parent)
        if value is None:
            raise ConfigurationCancelled
        if not value.strip():
            raise ValueError(f"{title} requires a value")
        return value.strip()

    def bounds(attribute):
        text = ask("Reviewed channel range", f"{fixture.name} · {attribute}\nEnter minimum and maximum, separated by a comma.")
        values = [int(part) for part in text.split(",")]
        if len(values) != 2:
            raise ValueError(f"{attribute} requires two values")
        return values

    if not patch.fixtures or patch.simulation_only:
        raise ValueError("Patch at least one documented physical fixture before configuring output.")
    entries = []
    for fixture in patch.fixtures.values():
        name = fixture.name
        manufacturer = ask("Fixture manufacturer", f"{name}\nEnter the manufacturer from the fixture documentation.")
        chart = ask("Reviewed channel chart", f"{name}\nEnter the manual and personality reference.")
        model = ask("Fixture model", f"{name}\nEnter the documented fixture model.")
        safe_slots = [int(part) for part in ask(
            "Fixture safe frame", f"{name}\nEnter all {fixture.footprint} documented safe slot values in order, separated by commas."
        ).split(",")]
        if len(safe_slots) != fixture.footprint or any(not 0 <= value <= 255 for value in safe_slots):
            raise ValueError(f"{name} requires exactly {fixture.footprint} values from 0 to 255.")
        movement = {axis: bounds(axis) for axis in ("Pan", "Tilt") if axis in fixture.channels}
        guarded = {axis: bounds(axis) for axis in ("Shutter", "Strobe") if axis in fixture.channels}
        supported = sorted(MANUAL_ATTRIBUTES.intersection(fixture.channels))
        attributes = [part.strip() for part in ask(
            "Physical attributes", f"{name}\nReviewed attributes to transmit, separated by commas.\nAvailable: {', '.join(supported)}",
            "Dimmer",
        ).split(",")]
        if set(attributes) - set(supported) or "Dimmer" not in attributes:
            raise ValueError("Select supported physical attributes and include Dimmer.")
        known = movement | guarded
        ranges = {attribute: known[attribute] if attribute in known else bounds(attribute)
                  for attribute in attributes}
        entries.append({
            "entry": {"name": name, "universe": fixture.universe, "address": fixture.address,
                      "group": fixture.group, "profile": {"model": model, "manufacturer": manufacturer,
                      "footprint": fixture.footprint, "channels": dict(fixture.channels)},
                      "safe_slots": safe_slots, "movement_limits": movement, "channel_limits": guarded},
            "chart": chart, "ranges": ranges,
        })
    protocols = (*USB_DRIVERS, "Art-Net", "sACN")
    routes = {}
    for universe in sorted({fixture.universe for fixture in patch.fixtures.values()}):
        protocol = ask("Universe route", f"Universe {universe}\nSelect one of: {', '.join(protocols)}")
        if protocol not in protocols:
            raise ValueError("Select a supported output driver.")
        if protocol in USB_DRIVERS:
            devices = usb_interfaces()
            choices = "\n".join(f"{dev['port']} · {dev['model']}" for dev in devices[:12])
            port = ask("USB interface", f"Universe {universe}\n{choices or 'No serial interfaces detected.'}\nEnter the reviewed port.")
            serial = ask("Reviewed device serial", "Enter the eight hexadecimal case serial digits.", "").lower()
            if len(serial) != 8 or any(character not in "0123456789abcdef" for character in serial):
                raise ValueError("Use exactly eight hexadecimal serial digits.")
            firmware = ask("Reviewed firmware", "Enter the expected widget firmware as major.minor.")
            routes[str(universe)] = {"protocol": protocol, "port": port, "case_serial": serial, "firmware": firmware}
        else:
            host = ask("Network receiver", f"Universe {universe}\nEnter the receiver's unicast IPv4 address.")
            routes[str(universe)] = {"protocol": protocol, "host": host}
    return {"fixtures": entries, "routes": routes}
