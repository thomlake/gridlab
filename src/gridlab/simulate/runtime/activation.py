"""Activation: driving one request to a stable state.

An activation begins with one request and runs until nothing remains pending or
a terminal outcome is reached. Each request resolves, validates, and commits as
its *own* transaction; the reactions it produces are appended to a FIFO queue,
so consequences fan out breadth-first in deterministic order (design Part VIII).
"""

from collections import deque
from dataclasses import dataclass, field

from gridlab.simulate.ops.commit import commit
from gridlab.simulate.runtime.outcome import Outcome, OutcomeRegistry
from gridlab.simulate.runtime.reactions import ReactionRegistry
from gridlab.simulate.ops.request import Request
from gridlab.simulate.ops.resolution import Rejection, ResolverRegistry, resolve
from gridlab.simulate.model.state import State
from gridlab.simulate.ops.transaction import Cause, Transaction
from gridlab.simulate.ops.validate import validate_or_raise

# Hard cap on requests processed per activation, guarding against runaway
# reaction cycles (design Section 38).
MAX_REQUESTS_PER_ACTIVATION = 100


@dataclass(frozen=True)
class RejectedRequest:
    """A request that resolution declined, with its reason."""

    request: Request
    reason: Rejection


@dataclass
class ActivationResult:
    """Everything that happened during one activation."""

    transactions: list[Transaction] = field(default_factory=list)
    rejections: list[RejectedRequest] = field(default_factory=list)
    outcome: Outcome | None = None


@dataclass
class Engine:
    """The registries that define a game's rules."""

    resolvers: ResolverRegistry
    reactions: ReactionRegistry
    outcomes: OutcomeRegistry


def default_engine(outcome_rules: list | tuple | None = None) -> Engine:
    """Assemble an engine with the default resolvers, reactions, and given
    outcome rules (in evaluation order)."""

    from gridlab.simulate.runtime.reactions import default_reaction_registry
    from gridlab.simulate.ops.resolvers import default_registry

    outcomes = OutcomeRegistry()

    if outcome_rules:
        for rule in outcome_rules:
            outcomes.register(rule)

    return Engine(
        resolvers=default_registry(),
        reactions=default_reaction_registry(),
        outcomes=outcomes,
    )


class ReactionLimitError(Exception):
    """Raised when an activation exceeds `MAX_REQUESTS_PER_ACTIVATION`."""

    def __init__(self, trace: list[Transaction]):
        super().__init__(
            f"activation exceeded {MAX_REQUESTS_PER_ACTIVATION} requests"
        )
        self.trace = trace


def run_activation(
    engine: Engine,
    state: State,
    initial_request: Request,
    cause: Cause | None = None,
) -> ActivationResult:
    """Resolve, commit, and react until the activation stabilizes."""

    # Each queued item carries its cause so provenance survives fan-out.
    pending: deque[tuple[Request, Cause | None]] = deque(
        [(initial_request, cause)]
    )
    reaction_cause = Cause(kind="reaction")
    result = ActivationResult()
    processed = 0

    while pending:
        processed += 1

        if processed > MAX_REQUESTS_PER_ACTIVATION:
            raise ReactionLimitError(result.transactions)

        request, request_cause = pending.popleft()
        resolution = resolve(state, request, engine.resolvers, cause=request_cause)

        if isinstance(resolution, Rejection):
            result.rejections.append(
                RejectedRequest(request=request, reason=resolution)
            )

            continue

        transaction = resolution
        validate_or_raise(state, transaction)
        delta = commit(state, transaction)
        result.transactions.append(transaction)

        outcome = engine.outcomes.evaluate(state, transaction, delta)

        if outcome is not None:
            result.outcome = outcome

            # Halt immediately: the triggering transaction's reactions are not
            # processed once the game has ended.
            return result

        for reaction_request in engine.reactions.react(state, transaction, delta):
            pending.append((reaction_request, reaction_cause))

    return result
