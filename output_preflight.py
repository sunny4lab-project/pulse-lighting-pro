"""Live preflight checks shown before an operator arms output (Figma flow 06).

Pure functions: they read the patch, the reviewed routes and the console state, and
never arm anything. Arming stays in Installation Output with its own confirmation.
"""
from patch_math import universe_usage

PASS, WARN, FAIL = "PASS", "CHECK", "FAIL"


def preflight_checks(fixtures, routes, *, cue=None, fault=None, armed=False, allowed=True):
    """[(title, detail, state)] in the order an operator reads them."""
    checks = []
    universes = sorted({f.universe for f in fixtures})
    clashes = [u for u in universes if universe_usage(fixtures, u)[2]]
    if not fixtures:
        checks.append(("DMX patch", "No fixtures patched", FAIL))
    elif clashes:
        checks.append(("DMX patch", "Overlapping addresses on universe " + ", ".join(f"{u:02}" for u in clashes), FAIL))
    else:
        checks.append(("DMX patch", f"No overlapping addresses on {len(universes)} universe"
                                    f"{'s' if len(universes) != 1 else ''}", PASS))
    routed = {int(key) for key in routes}
    missing = [u for u in universes if u not in routed]
    if not routes:
        checks.append(("Output routes", "No reviewed Installation Output configuration", FAIL))
    elif missing:
        checks.append(("Output routes", "No route for universe " + ", ".join(f"{u:02}" for u in missing), FAIL))
    else:
        protocols = sorted({route.get("protocol", "?") for route in routes.values()})
        checks.append(("Output routes", f"{len(routed)} reviewed route{'s' if len(routed) != 1 else ''} · "
                                        + ", ".join(protocols), PASS))
    checks.append(("Output connection", fault, FAIL) if fault else
                  ("Output connection", "Armed" if armed else "No fault reported; disarmed", PASS))
    checks.append(("Cue to hold at arm", cue or "No cue loaded", PASS if cue else WARN))
    checks.append(("Operator permission", "Playback allowed for this operator" if allowed
                   else "Signed-in operator cannot run playback", PASS if allowed else FAIL))
    return checks


def ready_to_arm(checks):
    return all(state != FAIL for _title, _detail, state in checks)
