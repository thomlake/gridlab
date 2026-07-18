"""The mechanic interface: four optional hooks, all no-ops by default.

A mechanic is an ordinary Python object. It owns game-specific behavior; the
kernel owns only universal state and conflict semantics. Subclass and override
whichever hooks a mechanic needs — there is no registration, event bus, or
phase configuration.
"""

from collections.abc import Sequence

from gridlab.changeset import ChangeSet
from gridlab.context import TurnContext
from gridlab.proposals import (
    ActionProposal,
    ActionRequest,
    ProposalOutcome,
    RequestQueue,
)
from gridlab.world import WorldState, WorldView


class Mechanic:
    def begin_world_update(
        self,
        *,
        view: WorldView,
        context: TurnContext,
        requests: RequestQueue,
    ) -> None:
        """Queue autonomous requests that occur once per turn (patrols, etc.)."""

    def expand(
        self,
        *,
        view: WorldView,
        context: TurnContext,
        request: ActionRequest,
        proposal: ActionProposal,
    ) -> None:
        """Shape an actor's request into its atomic proposal."""

    def react(
        self,
        *,
        world: WorldState,
        context: TurnContext,
        outcomes: Sequence[ProposalOutcome],
        changes: ChangeSet,
        requests: RequestQueue,
    ) -> None:
        """Respond to committed outcomes: mutate uncontested state directly, or
        queue follow-up requests for a later wave."""

    def end_turn(
        self,
        *,
        world: WorldState,
        context: TurnContext,
        changes: ChangeSet,
    ) -> None:
        """Apply effects defined over the whole completed turn."""
