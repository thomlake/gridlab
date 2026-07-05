"""Structured observation intermediate representation (design §16).

The observation is the canonical machine-facing view. Renderers (ASCII, natural
language) consume it. It separates *visibility of location* from *visibility of
internal state*: an entity may appear while its privileged component fields are
withheld.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.actions import ActionType
from ..core.events import EventType
from ..core.geometry import Position


class ObservedComponent(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str
    # Only non-privileged fields appear here.
    fields: dict[str, Any] = Field(default_factory=dict)


class ObservedEntity(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    kind: str
    position: Position
    glyph: str | None = None
    tags: tuple[str, ...] = ()
    components: tuple[ObservedComponent, ...] = ()


class ObservedCell(BaseModel):
    model_config = ConfigDict(frozen=True)

    position: Position
    terrain_type: str
    # False for cells outside the visibility field (marked unknown, not omitted).
    known: bool = True
    occupants: tuple[ObservedEntity, ...] = ()


class Viewport(BaseModel):
    model_config = ConfigDict(frozen=True)

    mode: str  # "full" or "radius"
    width: int
    height: int
    radius: int | None = None
    center: Position | None = None


class ObservedEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: EventType
    position: Position | None = None
    source_id: int | None = None
    target_id: int | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class Observation(BaseModel):
    model_config = ConfigDict(frozen=True)

    turn: int
    viewport: Viewport
    cells: tuple[ObservedCell, ...]
    observer: ObservedEntity | None = None
    visible_globals: dict[str, Any] = Field(default_factory=dict)
    public_events: tuple[ObservedEvent, ...] = ()
    available_actions: tuple[ActionType, ...] = ()
    # Target tiles of any spatial goal (e.g. reach-position); the objective is
    # not a hidden mechanic, so it is part of the agent-visible view.
    goal_positions: tuple[Position, ...] = ()

    def cell_at(self, position: Position) -> ObservedCell | None:
        for cell in self.cells:
            if cell.position == position:
                return cell
        return None
