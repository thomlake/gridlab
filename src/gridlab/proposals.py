"""The request/proposal vocabulary submitted to the resolver.

This module is deliberately low-level: it depends only on ``types`` so that
every other kernel piece can import it without cycles. The ``Effect`` protocol
references higher-level types by forward reference only.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from gridlab.types import EntityId, FailureReason, Position, ProposalId, WorldAction

if TYPE_CHECKING:
    from gridlab.changeset import ChangeSet
    from gridlab.world import WorldState, WorldView


@dataclass(frozen=True)
class ActionRequest:
    """What an actor is attempting. Not yet a complete atomic operation.

    ``origin`` records where the request came from ("external" for the agent, or
    the mechanic that queued it) purely for tracing. ``attempt`` lets a mechanic
    bound its own retries (e.g. a patrol fallback is attempt 1).
    """

    actor_id: EntityId
    action: WorldAction
    origin: object | None = None
    attempt: int = 0


class RequestQueue:
    """Ordered queue of requests for a single wave.

    Insertion order is preserved so that expansion/resolution order is
    deterministic without any implicit sorting.
    """

    def __init__(self, requests: Iterable[ActionRequest] = ()) -> None:
        self._requests: list[ActionRequest] = list(requests)

    def append(self, request: ActionRequest) -> None:
        self._requests.append(request)

    def extend(self, requests: Iterable[ActionRequest]) -> None:
        self._requests.extend(requests)

    def take_all(self) -> list[ActionRequest]:
        """Return every queued request and empty the queue."""
        taken = self._requests
        self._requests = []
        return taken

    def clear(self) -> None:
        self._requests = []

    def __iter__(self) -> Iterator[ActionRequest]:
        return iter(self._requests)

    def __len__(self) -> int:
        return len(self._requests)

    def __bool__(self) -> bool:
        return bool(self._requests)


@dataclass(frozen=True)
class Movement:
    entity_id: EntityId
    source: Position
    destination: Position


@runtime_checkable
class Effect(Protocol):
    """A proposal-bound, non-spatial change that commits iff its proposal wins.

    Effects are ordinary mechanic-specific objects; there is no universal effect
    schema. ``validate`` is checked against the wave snapshot before commit;
    ``apply`` mutates the world and records the change on commit.
    """

    def validate(self, view: "WorldView") -> bool: ...

    def apply(self, world: "WorldState", changes: "ChangeSet") -> None: ...


@dataclass
class ActionProposal:
    """The complete atomic operation submitted to the resolver.

    All movements and effects succeed or fail together. ``occupancy_overrides``
    lists solid entity ids whose occupancy the resolver ignores *for this
    proposal only* (e.g. a door being unlocked in the same atomic step); each
    override must be paired with an effect that disables/removes that solid.
    """

    id: ProposalId
    owner_id: EntityId
    movements: list[Movement] = field(default_factory=list)
    effects: list[Effect] = field(default_factory=list)
    priority: int = 0
    origin: object | None = None
    occupancy_overrides: set[EntityId] = field(default_factory=set)


@dataclass(frozen=True)
class ProposalOutcome:
    proposal_id: ProposalId
    owner_id: EntityId
    succeeded: bool
    failure_reason: FailureReason | None = None
