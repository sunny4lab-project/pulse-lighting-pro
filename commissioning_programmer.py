"""Read a single explicitly requested value from the shared programmer."""


def reviewed_programmer_value(patch, scope, name, attribute, master):
    if patch.simulation_only:
        raise ValueError("Virtual shows cannot supply physical test values")
    fixture=patch.fixtures.get(name)
    reviewed=scope["fixture"]
    channels=reviewed["profile"]["channels"]
    if (fixture is None or name!=reviewed["name"]
            or (fixture.universe,fixture.address,fixture.footprint,fixture.channels)
            !=(reviewed["universe"],reviewed["address"],reviewed["profile"]["footprint"],channels)):
        raise ValueError("The selected fixture and patch must exactly match the signed permit")
    if attribute not in scope["attribute_ranges"] or attribute not in channels:
        raise ValueError("The attribute is outside the signed permit")
    values=patch.levels[name]
    value=values[attribute]
    fine=attribute+"Fine"
    if attribute in ("Dimmer","Pan","Tilt") and fine in channels:
        value=value*256+values[fine]
    if attribute=="Dimmer":
        if type(master) is not int or not 0<=master<=100:
            raise ValueError("Invalid grand master")
        value=round(value*master/100)
    low,high=scope["attribute_ranges"][attribute]
    if not low<=value<=high:
        raise ValueError("The programmer value is outside the signed test range")
    return value
