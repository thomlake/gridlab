"""Deterministic ASCII renderer (design §17.2).

Renders an ``Observation`` as a compact grid plus a legend. Stacked occupants are
resolved by an explicit priority (solid occupant first, then lowest id) so output
is stable. Unknown cells render as ``?``.
"""

from __future__ import annotations

from ..core.geometry import Position
from ..observation.observation import ObservedCell, ObservedEntity, Observation

_TERRAIN_GLYPHS = {"floor": ".", "wall": "#", "unknown": "?", "pit": "x", "water": "~"}
_GOAL_GLYPH = "*"


def _component_field(entity: ObservedEntity, kind: str, field: str, default=None):
    for component in entity.components:
        if component.kind == kind:
            return component.fields.get(field, default)
    return default


def entity_glyph(entity: ObservedEntity) -> str:
    # A door reflects its open/closed state rather than a fixed glyph.
    if entity.kind == "door":
        blocking = _component_field(entity, "Blocking", "enabled", True)
        return "D" if blocking else "'"
    if entity.glyph:
        return entity.glyph
    return entity.kind[:1].upper()


def _display_occupant(cell: ObservedCell) -> ObservedEntity | None:
    if not cell.occupants:
        return None
    solids = [
        e
        for e in cell.occupants
        if _component_field(e, "Blocking", "enabled", False)
    ]
    pool = solids or list(cell.occupants)
    return sorted(pool, key=lambda e: e.id)[0]


def render(observation: Observation, *, legend: bool = True) -> str:
    """Render ``observation`` as an ASCII grid with a legend.

    A spatial goal's target tiles (``observation.goal_positions``) are marked
    ``*`` on known, unoccupied cells; occupants always take precedence.
    """
    grid = observation.viewport
    rows: list[str] = []
    lookup = {c.position: c for c in observation.cells}
    goals = frozenset(observation.goal_positions)
    seen: dict[str, str] = {}
    for r in range(grid.height):
        line_chars: list[str] = []
        for c in range(grid.width):
            position = Position(row=r, col=c)
            cell = lookup.get(position)
            if cell is None:
                line_chars.append(" ")
                continue
            if not cell.known:
                line_chars.append(_TERRAIN_GLYPHS["unknown"])
                continue
            occupant = _display_occupant(cell)
            if occupant is not None:
                glyph = entity_glyph(occupant)
                line_chars.append(glyph)
                seen.setdefault(glyph, occupant.kind)
                continue
            if position in goals:
                line_chars.append(_GOAL_GLYPH)
                seen.setdefault(_GOAL_GLYPH, "goal")
            else:
                line_chars.append(_TERRAIN_GLYPHS.get(cell.terrain_type, "."))
        rows.append("".join(line_chars))

    out = [f"Turn: {observation.turn}", ""]
    out.extend(rows)
    if legend and seen:
        out.append("")
        for glyph in sorted(seen):
            out.append(f"{glyph} {seen[glyph]}")
    return "\n".join(out)
