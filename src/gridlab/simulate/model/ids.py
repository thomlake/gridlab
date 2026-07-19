"""Entity identity.

`EntityId` is a serializable value, not object identity (design Section 49).
Components reference other entities by `EntityId`, and snapshots store them
directly.
"""

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class EntityId:
    """A stable, serializable entity identifier."""

    value: str


# The world entity holds game-wide state (turn number, remaining moves, puzzle
# phase, ...) so that all game data flows through one component/transaction
# model (design Section 9). Its id is reserved so allocation never collides.
WORLD = EntityId("world")


def allocate_entity_id(next_counter: int) -> tuple[EntityId, int]:
    """Return a fresh entity id and the advanced counter.

    Ids are formatted from an integer counter (``e0``, ``e1``, ...) so that a
    single ``State.next_entity_id`` int both drives allocation and serializes
    cleanly, while ids themselves remain opaque strings.
    """

    return EntityId(f"e{next_counter}"), next_counter + 1
