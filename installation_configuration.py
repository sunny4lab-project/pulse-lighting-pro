"""Enter reviewed physical routes and safety envelopes inside the console."""
from tkinter import messagebox, simpledialog

from fixture_pixels import emitters, is_colour
from installation_output import TRANSMITTABLE_ATTRIBUTES
from safe_frame import profile_for, review_dialog as review_safe_frame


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
    from rdm_import import rdm_records
    records = rdm_records(patch)
    try:
        from fixture_catalog import load_catalog
        catalog, _problems = load_catalog(include_library=False)     # your profiles and examples
    except (OSError, ValueError, ImportError):
        catalog = []

    def layout(fixture):
        """Fixtures sharing a layout (and, for RDM imports, a profile) can share one review."""
        profile = records.get(fixture.name, {}).get("profile", {})
        return (fixture.footprint, tuple(sorted(fixture.channels.items())),
                profile.get("manufacturer"), profile.get("model"))

    entries = []
    shared = {}            # layout -> the review answers, once the operator applied them to the others
    for fixture in patch.fixtures.values():
        name = fixture.name
        if layout(fixture) in shared:
            answers = shared[layout(fixture)]
            entries.append({
                "entry": {"name": name, "universe": fixture.universe, "address": fixture.address,
                          "group": fixture.group, "profile": dict(answers["profile"]),
                          "safe_slots": list(answers["safe_slots"]),
                          "movement_limits": {k: list(v) for k, v in answers["movement"].items()},
                          "channel_limits": {k: list(v) for k, v in answers["guarded"].items()}},
                "chart": answers["chart"], "ranges": {k: list(v) for k, v in answers["ranges"].items()},
                "safe_review": [dict(row) for row in answers["safe_review"]],
            })
            continue
        known = records.get(name, {}).get("profile", {})
        manufacturer = ask("Fixture manufacturer", f"{name}\nEnter the manufacturer from the fixture documentation.",
                           known.get("manufacturer", ""))
        chart = ask("Reviewed channel chart", f"{name}\nEnter the manual and personality reference.",
                    known.get("documentation", ""))
        model = ask("Fixture model", f"{name}\nEnter the documented fixture model.", known.get("model", ""))
        # Safe frame: prefilled only from documented evidence, every other slot entered or confirmed.
        definition, origin = profile_for(fixture, records, catalog)
        identical = [other.name for other in patch.fixtures.values()
                     if other.name != name and layout(other) == layout(fixture)]
        safe_slots, safe_review = review_safe_frame(parent, fixture, definition, origin, identical)
        if len(safe_slots) != fixture.footprint or any(not 0 <= value <= 255 for value in safe_slots):
            raise ValueError(f"{name} requires exactly {fixture.footprint} values from 0 to 255.")
        movement = {axis: bounds(axis) for axis in ("Pan", "Tilt") if axis in fixture.channels}
        guarded = {axis: bounds(axis) for axis in ("Shutter", "Strobe") if axis in fixture.channels}
        # Strobe can be chosen only when the fixture has one; its range is the reviewed strobe limit.
        supported = sorted((TRANSMITTABLE_ATTRIBUTES.intersection(fixture.channels)) | set(emitters(fixture.channels)))
        own_dimmer = bool(fixture.channels.get("Dimmer"))
        colours = [name for name in fixture.channels if fixture.channels[name] and is_colour(name)]
        supported = [name for name in supported if fixture.channels[name]]
        attributes = [part.strip() for part in ask(
            "Physical attributes", f"{name}\nReviewed attributes to transmit, separated by commas.\nAvailable: {', '.join(supported)}",
            "Dimmer" if own_dimmer else ", ".join(colours),
        ).split(",")]
        if set(attributes) - set(supported) or (own_dimmer and "Dimmer" not in attributes):
            raise ValueError("Select supported physical attributes and include Dimmer.")
        if not own_dimmer and set(colours) - set(attributes):
            raise ValueError("Include every colour: a light without a dimmer channel goes dark through its colours.")
        known = movement | guarded
        ranges = {attribute: known[attribute] if attribute in known else bounds(attribute)
                  for attribute in attributes}
        profile = {"model": model, "manufacturer": manufacturer, "footprint": fixture.footprint,
                   "channels": dict(fixture.channels)}
        entries.append({
            "entry": {"name": name, "universe": fixture.universe, "address": fixture.address,
                      "group": fixture.group, "profile": profile,
                      "safe_slots": safe_slots, "movement_limits": movement, "channel_limits": guarded},
            "chart": chart, "ranges": ranges, "safe_review": safe_review,
        })
        others = [other.name for other in patch.fixtures.values()
                  if other.name != name and layout(other) == layout(fixture)
                  and not any(entry["entry"]["name"] == other.name for entry in entries)]
        if others and messagebox.askyesno(
                "Same review for identical fixtures",
                f"Apply this review (chart, safe frame, transmitted attributes and ranges) to the "
                f"{len(others)} other fixture{'s' if len(others) != 1 else ''} with exactly the same channel "
                f"layout?\n\n" + ", ".join(others[:12]) + (" …" if len(others) > 12 else "") +
                "\n\nChoose No to review each one separately.", parent=parent):
            shared[layout(fixture)] = {"profile": profile, "safe_slots": safe_slots, "safe_review": safe_review,
                                       "movement": movement,
                                       "guarded": guarded, "chart": chart, "ranges": ranges}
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
