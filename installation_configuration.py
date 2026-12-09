"""Enter reviewed physical routes and safety envelopes inside the console."""
from tkinter import simpledialog

from installation_output import TRANSMITTABLE_ATTRIBUTES


class ConfigurationCancelled(Exception):
    pass


def configure_installation(parent, patch, hardware=None):
    """Return one complete reviewed configuration or leave the previous one intact.

    USB routes come from the Hardware Manager assignments, using the serial and
    firmware each interface reported. Universes without a USB interface can use an
    explicit Art-Net or sACN receiver.
    """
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
    from rdm_import import mapping_problems
    unconfirmed = mapping_problems(patch)
    if unconfirmed:
        raise ValueError("Confirm the channel mapping of imported RDM fixtures first (Patch → "
                         "Review RDM channel mapping):\n" + "\n".join(unconfirmed[:8]))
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
        # Strobe can be chosen only when the fixture has one; its range is the reviewed strobe limit.
        supported = sorted(TRANSMITTABLE_ATTRIBUTES.intersection(fixture.channels))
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
    usb_routes, problems = hardware.routes() if hardware is not None else ({}, {})
    routes = {}
    for universe in sorted({fixture.universe for fixture in patch.fixtures.values()}):
        if str(universe) in usb_routes:
            routes[str(universe)] = dict(usb_routes[str(universe)])
            continue
        if universe in problems:
            raise ValueError(f"Universe {universe}: {problems[universe]}. Check it in Hardware Manager.")
        protocol = ask("Universe route", f"Universe {universe} has no USB interface assigned in Hardware Manager.\n"
                                         "Enter Art-Net or sACN for a network receiver.")
        if protocol not in ("Art-Net", "sACN"):
            raise ValueError("Assign a USB interface in Hardware Manager, or choose Art-Net or sACN.")
        host = ask("Network receiver", f"Universe {universe}\nEnter the receiver's unicast IPv4 address.")
        routes[str(universe)] = {"protocol": protocol, "host": host}
    return {"fixtures": entries, "routes": routes}
