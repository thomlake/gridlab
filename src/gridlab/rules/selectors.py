"""Entity selectors shared by conditions and effects.

A selector is a small dict, e.g. ``{"tag": "blue_door"}`` or ``{"kind": "door"}``.
Results are always returned sorted by entity id for determinism.
"""

from __future__ import annotations

from typing import Any

from ..core.entities import Entity
from ..core.state import WorldState


def select_entities(world: WorldState, selector: dict[str, Any]) -> list[Entity]:
    tag = selector.get("tag")
    kind = selector.get("kind")
    entity_id = selector.get("id")
    result: list[Entity] = []
    for entity in world.entities_sorted():
        if entity_id is not None and entity.id != entity_id:
            continue
        if tag is not None and not entity.has_tag(tag):
            continue
        if kind is not None and entity.kind != kind:
            continue
        result.append(entity)
    return result
