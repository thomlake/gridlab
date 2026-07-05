"""Observation policy: world state -> structured Observation (design §16).

Supports full-grid and Chebyshev-radius local fields. Unseen cells are marked
*unknown* (not omitted) by default. Privileged component fields are withheld.
"""

from __future__ import annotations

from typing import Iterable

from pydantic import BaseModel

from ..core.actions import ActionType
from ..core.entities import Entity
from ..core.events import Event
from ..core.geometry import Position
from ..core.state import WorldState
from .observation import (
    ObservedCell,
    ObservedComponent,
    ObservedEntity,
    ObservedEvent,
    Observation,
    Viewport,
)


class ObservationConfig(BaseModel):
    mode: str = "full"  # "full" | "radius"
    radius: int = 3
    unseen: str = "unknown"  # "unknown" | "omit"
    include_public_events: bool = True
    visible_globals: list[str] = []
    observer_tag: str = "player"


class ObservationPolicy:
    def __init__(self, config: ObservationConfig) -> None:
        self.config = config

    def _observer(self, world: WorldState, observer_id: int | None) -> Entity | None:
        if observer_id is not None:
            return world.entities.get(observer_id)
        return world.first_with_tag(self.config.observer_tag)

    def _visible(self, world: WorldState, observer: Entity | None) -> set[Position] | None:
        if self.config.mode == "full" or observer is None or observer.position is None:
            return None  # everything visible
        r = self.config.radius
        center = observer.position
        return {
            p
            for p in world.grid.positions()
            if center.chebyshev(p) <= r
        }

    def _observe_entity(self, entity: Entity) -> ObservedEntity:
        components: list[ObservedComponent] = []
        for kind, component in sorted(entity.components.items()):
            privileged = component.privileged_fields
            fields = {
                name: getattr(component, name)
                for name in type(component).model_fields
                if name != "kind" and name not in privileged
            }
            components.append(ObservedComponent(kind=kind, fields=fields))
        return ObservedEntity(
            id=entity.id,
            kind=entity.kind,
            position=entity.position,
            glyph=entity.glyph,
            tags=tuple(sorted(entity.tags)),
            components=tuple(components),
        )

    def observe(
        self,
        world: WorldState,
        *,
        observer_id: int | None = None,
        events: Iterable[Event] = (),
        available_actions: tuple[ActionType, ...] = (),
        goal_positions: tuple[Position, ...] = (),
    ) -> Observation:
        observer = self._observer(world, observer_id)
        visible = self._visible(world, observer)

        occupants_by_pos: dict[Position, list[ObservedEntity]] = {}
        for entity in world.entities_sorted():
            if entity.position is None:
                continue
            if visible is not None and entity.position not in visible:
                continue
            occupants_by_pos.setdefault(entity.position, []).append(
                self._observe_entity(entity)
            )

        cells: list[ObservedCell] = []
        for position in world.grid.positions():
            known = visible is None or position in visible
            if not known and self.config.unseen == "omit":
                continue
            cell = world.grid.cell_at(position)
            cells.append(
                ObservedCell(
                    position=position,
                    terrain_type=cell.terrain_type if known else "unknown",
                    known=known,
                    occupants=tuple(occupants_by_pos.get(position, ())),
                )
            )

        public_events: tuple[ObservedEvent, ...] = ()
        if self.config.include_public_events:
            public_events = tuple(
                ObservedEvent(
                    type=e.type,
                    position=e.position,
                    source_id=e.source_id,
                    target_id=e.target_id,
                    data=e.data,
                )
                for e in events
                if e.public
            )

        visible_globals = {
            key: world.globals.get(key)
            for key in self.config.visible_globals
            if key in world.globals.values
        }

        if observer is not None and observer.position is not None:
            viewport = Viewport(
                mode=self.config.mode,
                width=world.grid.width,
                height=world.grid.height,
                radius=self.config.radius if self.config.mode == "radius" else None,
                center=observer.position,
            )
        else:
            viewport = Viewport(mode="full", width=world.grid.width, height=world.grid.height)

        return Observation(
            turn=world.turn,
            viewport=viewport,
            cells=tuple(cells),
            observer=self._observe_entity(observer) if observer else None,
            visible_globals=visible_globals,
            public_events=public_events,
            available_actions=tuple(available_actions),
            goal_positions=tuple(goal_positions),
        )
