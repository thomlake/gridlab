"""Deterministic natural-language renderer (design §17.3).

Describes observable state (not mechanics) from fixed templates. The same
observation and configuration always produce identical text. Entities are
ordered canonically by (distance, row, column). Optional deltas relative to a
previous observation describe what moved since the last turn.
"""

from __future__ import annotations

from ..observation.observation import ObservedEntity, Observation

DetailLevel = str  # "minimal" | "spatial" | "exhaustive"


def _direction_phrase(d_row: int, d_col: int) -> str:
    parts: list[str] = []
    if d_row < 0:
        parts.append(f"{-d_row} tile{'s' if -d_row > 1 else ''} north")
    elif d_row > 0:
        parts.append(f"{d_row} tile{'s' if d_row > 1 else ''} south")
    if d_col > 0:
        parts.append(f"{d_col} tile{'s' if d_col > 1 else ''} east")
    elif d_col < 0:
        parts.append(f"{-d_col} tile{'s' if -d_col > 1 else ''} west")
    if not parts:
        return "on your tile"
    return " and ".join(parts)


def _goal_lines(observation: Observation) -> list[str]:
    if not observation.goal_positions:
        return []
    observer = observation.observer
    origin = observer.position if observer is not None else None
    lines: list[str] = []
    for target in observation.goal_positions:
        if origin is None:
            lines.append(f"The goal is at row {target.row}, column {target.col}.")
        elif target == origin:
            lines.append("You are on the goal.")
        else:
            phrase = _direction_phrase(target.row - origin.row, target.col - origin.col)
            lines.append(f"The goal is {phrase} of you.")
    return lines


def _others(observation: Observation) -> list[ObservedEntity]:
    observer = observation.observer
    others: list[ObservedEntity] = []
    for cell in observation.cells:
        for entity in cell.occupants:
            if observer is not None and entity.id == observer.id:
                continue
            others.append(entity)
    return others


def render(
    observation: Observation,
    *,
    detail: DetailLevel = "spatial",
    previous: Observation | None = None,
) -> str:
    observer = observation.observer
    lines: list[str] = []
    if observer is None or observer.position is None:
        lines.append(f"Turn {observation.turn}.")
    else:
        lines.append(
            f"You are at row {observer.position.row}, column {observer.position.col}."
        )

    if detail == "minimal":
        return "\n".join(lines)

    lines.extend(_goal_lines(observation))

    others = _others(observation)
    if observer is not None and observer.position is not None:
        origin = observer.position
        others.sort(
            key=lambda e: (origin.manhattan(e.position), e.position.row, e.position.col)
        )
        for entity in others:
            d_row = entity.position.row - origin.row
            d_col = entity.position.col - origin.col
            phrase = _direction_phrase(d_row, d_col)
            article = "An" if entity.kind[:1].lower() in "aeiou" else "A"
            lines.append(f"{article} {entity.kind} is {phrase} of you.")

    if detail == "exhaustive" and observation.visible_globals:
        for key in sorted(observation.visible_globals):
            lines.append(f"Global {key} is {observation.visible_globals[key]}.")

    if previous is not None:
        deltas = _movement_deltas(previous, observation)
        lines.extend(deltas)

    return "\n".join(lines)


def _movement_deltas(previous: Observation, current: Observation) -> list[str]:
    prev_pos = {e.id: e.position for c in previous.cells for e in c.occupants}
    observer_id = current.observer.id if current.observer else None
    deltas: list[str] = []
    moved: list[tuple[ObservedEntity, tuple[int, int]]] = []
    for cell in current.cells:
        for entity in cell.occupants:
            if entity.id == observer_id:
                continue
            old = prev_pos.get(entity.id)
            if old is not None and old != entity.position:
                moved.append(
                    (entity, (entity.position.row - old.row, entity.position.col - old.col))
                )
    moved.sort(key=lambda m: m[0].id)
    for entity, (d_row, d_col) in moved:
        deltas.append(
            f"Since the previous turn, the {entity.kind} moved {_direction_phrase(d_row, d_col)}."
        )
    return deltas
