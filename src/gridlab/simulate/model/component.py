"""Component base marker.

Components are data-only descriptions of an entity's capabilities and state.
They must not contain callbacks, closures, live services, or mutable caches --
this keeps state serializable without executing game logic (see design Part X).

`Component` is only a marker. Every concrete component is a frozen dataclass so
that instances are immutable and hashable, which makes state copying cheap: a
copy only needs new container objects, never new component objects.
"""


class Component:
    """Marker base class for all components."""

    pass
