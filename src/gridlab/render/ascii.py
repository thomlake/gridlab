"""ASCII rendering of world state.

A minimal debug renderer -- enough to eyeball a level, not the presentation
layer. It only reads state, so it depends on the model, never on the pipeline.
"""

from gridlab.simulate.model.components import (
    Door,
    Goal,
    Hazard,
    Key,
    Player,
    PressurePlate,
    Pushable,
    Solid,
)
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId
from gridlab.simulate.model.state import State

# Glyphs in priority order: the first matching component wins for a tile.
_GLYPH_RULES: tuple[tuple[type, str], ...] = (
    (Player, "@"),
    (Hazard, "^"),
    (Pushable, "o"),
    (Door, "D"),
    (Key, "*"),
    (Goal, "x"),
    (Solid, "#"),
    (PressurePlate, "_"),
)


def _glyph_for(state: State, entity: EntityId) -> str:
    for component_type, glyph in _GLYPH_RULES:
        if state.has_component(entity, component_type):
            # An open door reads as floor; a pressed plate reads as filled.
            if component_type is Door:
                door = state.get_component(entity, Door)

                return "." if door is not None and door.open else "D"

            return glyph

    return "?"


def _top_glyph(glyphs: list[str]) -> str:
    priority = [glyph for _, glyph in _GLYPH_RULES] + ["."]

    return min(glyphs, key=lambda g: priority.index(g) if g in priority else 99)


def render(
    state: State,
    width: int | None = None,
    height: int | None = None,
) -> str:
    """Render positioned entities as an ASCII grid.

    Bounds default to the extent of all positioned entities. When several
    entities share a tile, the highest-priority glyph is shown.
    """

    positions = [
        entity.get(Position)
        for entity in state.entities.values()
        if entity.get(Position) is not None
    ]

    if not positions:
        return "(empty)"

    max_x = width - 1 if width is not None else max(p.x for p in positions)
    max_y = height - 1 if height is not None else max(p.y for p in positions)
    rows = []

    for y in range(0, max_y + 1):
        row = []

        for x in range(0, max_x + 1):
            occupants = state.entities_at(Position(x, y))

            if occupants:
                glyphs = [_glyph_for(state, e) for e in occupants]
                # Show the highest-priority glyph present on the tile.
                row.append(_top_glyph(glyphs))

            else:
                row.append(".")

        rows.append("".join(row))

    return "\n".join(rows)
