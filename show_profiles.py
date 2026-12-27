"""Light profiles travel inside the show file (Phase 8, fix 5). No Tk, no output.

A profile says what each channel does and which value is safe at rest. Before, it stood only in the profile folder of the computer
where the light was added: the same show on another computer knew the channels but not the resting values. Now the show keeps one
copy per kind of light it uses. A profile in the operator's own folder always wins; the show's copy is used only when the folder
has no single answer. Nothing is written into that folder. Older versions of Pulse read past the new part of the file."""
from fixture_catalog import Entry, _kind, load_catalog
from fixture_intelligence import validate_profile

MOST = 512
KEY = "light_profiles"


def layout(channels, footprint):
    return footprint, tuple(sorted(channels.items(), key=lambda item: (item[1], item[0])))


def entries(patch):
    return [Entry(p, "show", p.get("documentation", ""), "This show", "", _kind(p)) for p in getattr(patch, "show_profiles", ())]


def catalog_for(patch):
    """The operator's own profiles and the examples, then the show's own copies."""
    try:
        found = load_catalog(include_library=False)[0]
    except (OSError, ValueError, ImportError):
        found = []
    return [*found, *entries(patch)]


def encode(patch):
    """The profiles to write: one for each kind of light in the patch, as this computer uses it now."""
    from safe_frame import profile_for
    kinds, held = {}, {}
    records = getattr(patch, "rdm_fixtures", None) or {}
    for f in patch.fixtures.values():
        known = held.get(id(f.channels))
        if known is None:
            known = held[id(f.channels)] = layout(f.channels, f.footprint)
        if f.name not in records:                          # an RDM record carries its own profile already
            kinds.setdefault(known, f)
    if not kinds:
        return []
    catalog, found = catalog_for(patch), []
    for f in list(kinds.values())[:MOST]:
        profile, _source = profile_for(f, {}, catalog)
        if profile is not None and not profile.get("preview_only"):
            found.append(validate_profile(profile))
    return found


def decode(data):
    if not isinstance(data, list) or len(data) > MOST:
        raise ValueError("Invalid light profiles in the show")
    try:
        found = [validate_profile(item) for item in data]
    except (TypeError, KeyError, AttributeError) as error:
        raise ValueError("Invalid light profile in the show") from error
    if len({layout(p["channels"], p["footprint"]) for p in found}) != len(found):
        raise ValueError("The show has two profiles for the same light")
    return found


def remember(patch, profiles):
    """Lights were added with these profiles: the show keeps them. The newest one wins for the same channels."""
    kept = {layout(p["channels"], p["footprint"]): p for p in getattr(patch, "show_profiles", ())}
    kept.update({layout(p["channels"], p["footprint"]): validate_profile(p) for p in profiles})
    patch.show_profiles = list(kept.values())[-MOST:]
