"""Autonomous-actor movement intents and conflict resolution (design §10.2-10.4).

Autonomous entities never mutate state one at a time. Each proposes a
``MoveIntent`` against the same pre-update snapshot; the resolver then evaluates
all intents together under an explicit ``ConflictPolicy``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from .entities import EntityId, SpatialIndex
from .geometry import Position
from .state import WorldState


class ConflictPolicy(str, Enum):
    ALL_FAIL = "all_fail"
    PRIORITY_WINS = "priority_wins"
    ALLOW_SWAPS = "allow_swaps"
    ALLOW_CYCLES = "allow_cycles"


@dataclass(frozen=True)
class MoveIntent:
    actor_id: EntityId
    source: Position
    destination: Position
    priority: int = 0


@dataclass(frozen=True)
class Resolution:
    """Outcome of resolving all intents for one stage."""

    committed: tuple[MoveIntent, ...]
    blocked: tuple[MoveIntent, ...]


def resolve_intents(
    world: WorldState,
    intents: list[MoveIntent],
    policy: ConflictPolicy,
) -> Resolution:
    """Decide which intents commit and which are blocked.

    For the vertical slice the default ``ALL_FAIL`` policy is implemented fully;
    ``PRIORITY_WINS`` breaks ties on destination contention. Swaps and cycles are
    disallowed unless their policy is selected. Ordering is deterministic:
    intents are considered sorted by (-priority, source, actor_id).
    """
    index = SpatialIndex.build(world.entities.values())
    ordered = sorted(
        intents,
        key=lambda i: (-i.priority, i.source.row, i.source.col, i.actor_id),
    )

    # Group by destination to detect contention.
    by_dest: dict[Position, list[MoveIntent]] = {}
    for intent in ordered:
        by_dest.setdefault(intent.destination, []).append(intent)

    committed: list[MoveIntent] = []
    blocked: list[MoveIntent] = []
    claimed: set[Position] = set()
    moving_from: dict[Position, MoveIntent] = {i.source: i for i in ordered}

    for intent in ordered:
        dest = intent.destination
        contenders = by_dest[dest]

        # Destination contention.
        if len(contenders) > 1 and policy != ConflictPolicy.PRIORITY_WINS:
            blocked.append(intent)
            continue
        if len(contenders) > 1 and policy == ConflictPolicy.PRIORITY_WINS:
            if intent is not contenders[0]:  # ``ordered`` put the winner first
                blocked.append(intent)
                continue

        # Destination already claimed by an earlier committed move.
        if dest in claimed:
            blocked.append(intent)
            continue

        # A stationary solid occupies the destination.
        occupant = index.solid_at(dest)
        if occupant is not None and occupant != intent.actor_id:
            # Is the occupant itself moving away this turn?
            leaver = moving_from.get(dest)
            swapping = leaver is not None and leaver.destination == intent.source
            if swapping and policy != ConflictPolicy.ALLOW_SWAPS:
                blocked.append(intent)
                continue
            if not swapping and dest not in {i.source for i in ordered}:
                blocked.append(intent)
                continue
            if not swapping and policy not in (
                ConflictPolicy.ALLOW_CYCLES,
                ConflictPolicy.ALLOW_SWAPS,
            ):
                # Entering a tile another actor is leaving: allowed only if the
                # leaver actually commits. Conservative slice behaviour: block.
                blocked.append(intent)
                continue

        committed.append(intent)
        claimed.add(dest)

    committed.sort(key=lambda i: i.actor_id)
    blocked.sort(key=lambda i: i.actor_id)
    return Resolution(committed=tuple(committed), blocked=tuple(blocked))
