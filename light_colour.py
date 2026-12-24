"""The colour of a light. It is shown as it is in every theme: a cyan beam stays cyan where the interface is lime."""


class LightColour(str):
    """A "#rrggbb" that design_system never maps to the theme."""
    __slots__ = ()
