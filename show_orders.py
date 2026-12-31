"""Orders of a show that a person keeps under a name on this computer: the lines, the kind of show, its colours. No lights and no cues are in it."""
import show_designer as designer

FILE, MOST, LONGEST = "show-orders.json", 40, 8000


def path():
    from operator_preferences import preferences_path
    return preferences_path().with_name(FILE)


def checked(entry):
    if not isinstance(entry, dict) or entry.get("kind") not in designer.KINDS or entry.get("theme") not in designer.THEMES or type(entry.get("several")) is not bool \
            or not isinstance(entry.get("text"), str) or not 1 <= len(entry["text"].strip()) <= LONGEST:
        raise ValueError("Unknown order")
    designer.read(entry["text"], entry["kind"])             # its words, when it holds no part
    return {"kind": entry["kind"], "text": entry["text"].strip(), "theme": entry["theme"], "several": entry["several"]}


def load():
    """{name: order}. A damaged one is left out, a damaged file is as none."""
    from sync_desk import name_of, read
    try:
        entries = read(path())
    except (OSError, ValueError):
        return {}
    found = {}
    for name, entry in list(entries.items())[:MOST] if isinstance(entries, dict) else ():
        try:
            found[name_of(name)] = checked(entry)
        except ValueError:
            pass
    return found


def save(name, entry):
    from sync_desk import name_of, write
    name, own = name_of(name), load()
    if name not in own and len(own) >= MOST:
        raise ValueError(f"At most {MOST} orders. Delete one first")
    write(path(), {**own, name: checked(entry)})
    return name


def delete(name):
    from sync_desk import write
    own = load()
    own.pop(name, None)
    write(path(), own)
