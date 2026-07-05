"""Typed component state (design §7.4).

Components hold *state*, not behaviour. Behaviour comes from rules that inspect
components. Components form a Pydantic discriminated union keyed on ``kind`` so
that world state round-trips through serialization deterministically.

Field-level visibility (design §15) is declared per class via the
``privileged_fields`` ClassVar. Fields listed there are hidden from public
observations (e.g. a patrol's period). The default is fully public.
"""

from __future__ import annotations

from typing import Annotated, ClassVar, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from .geometry import CardinalDirection


class _Component(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Names of fields that must not appear in public observations.
    privileged_fields: ClassVar[frozenset[str]] = frozenset()


class Blocking(_Component):
    """Occupies a solid slot; at most one enabled Blocking entity per tile."""

    kind: Literal["Blocking"] = "Blocking"
    enabled: bool = True


class Movable(_Component):
    """The entity may be pushed / relocated by mechanics."""

    kind: Literal["Movable"] = "Movable"
    enabled: bool = True


class Direction(_Component):
    """A facing / heading, used by the player and by patrols."""

    kind: Literal["Direction"] = "Direction"
    value: CardinalDirection


class PeriodicActor(_Component):
    """Marks an autonomous actor that acts every ``period`` turns.

    ``period`` and ``offset`` are hidden causal structure: the agent may observe
    the resulting behaviour but not read the schedule directly.
    """

    kind: Literal["PeriodicActor"] = "PeriodicActor"
    period: int = Field(gt=0)
    offset: int = 0

    privileged_fields: ClassVar[frozenset[str]] = frozenset({"period", "offset"})


class ToggleState(_Component):
    """Binary on/off state, e.g. a switch or pressure plate."""

    kind: Literal["ToggleState"] = "ToggleState"
    active: bool = False


class Collectible(_Component):
    """A pickup with an item type."""

    kind: Literal["Collectible"] = "Collectible"
    item_type: str


class Interactable(_Component):
    """Marks the entity as a candidate for the INTERACT action."""

    kind: Literal["Interactable"] = "Interactable"
    enabled: bool = True


# Discriminated union of all built-in components. Plugins would extend this in a
# later phase; for the vertical slice the set is fixed.
AnyComponent = Annotated[
    Union[
        Blocking,
        Movable,
        Direction,
        PeriodicActor,
        ToggleState,
        Collectible,
        Interactable,
    ],
    Field(discriminator="kind"),
]

# Lookup by ``kind`` string, used by the registry and config loader.
COMPONENT_TYPES: dict[str, type[_Component]] = {
    cls.model_fields["kind"].default: cls
    for cls in (
        Blocking,
        Movable,
        Direction,
        PeriodicActor,
        ToggleState,
        Collectible,
        Interactable,
    )
}
