"""Outcomes: goal, failure, and termination conditions.

Outcomes are checked after every commit. If any rule returns an `Outcome`,
simulation halts immediately and the triggering transaction's own reactions are
not processed (design Section 31).

Rules are ordered and pluggable so different games pick their own win/lose
conditions; a handful of common ones are provided.
"""

from dataclasses import dataclass, field
from typing import Callable, Mapping

from gridlab.simulate.model.components import Goal, Health, Player, RemainingMoves
from gridlab.simulate.ops.delta import StateDelta
from gridlab.simulate.model.ids import WORLD
from gridlab.simulate.model.state import StateView
from gridlab.simulate.ops.transaction import Transaction


@dataclass(frozen=True)
class Outcome:
    """A terminal result: the game ended."""

    kind: str
    details: Mapping[str, object] = field(default_factory=dict)


OutcomeRule = Callable[[StateView, Transaction, StateDelta], Outcome | None]


class OutcomeRegistry:
    """An ordered list of outcome rules; the first match wins."""

    def __init__(self) -> None:
        self._rules: list[OutcomeRule] = []

    def register(self, rule: OutcomeRule) -> None:
        self._rules.append(rule)

    def evaluate(
        self, state: StateView, transaction: Transaction, delta: StateDelta
    ) -> Outcome | None:
        for rule in self._rules:
            outcome = rule(state, transaction, delta)

            if outcome is not None:
                return outcome

        return None


# --- Standard rules -----------------------------------------------------------


def rule_defeat_without_player() -> OutcomeRule:
    """Defeat once no Player-tagged entity survives.

    Register this only for games that start with a player; it then fires exactly
    when the player is destroyed (e.g. by a hazard or enemy).
    """

    def rule(
        state: StateView, transaction: Transaction, delta: StateDelta
    ) -> Outcome | None:
        for entity_id in state_all_ids(state):
            if state.has_component(entity_id, Player):
                return None

        return Outcome(kind="defeat", details={"reason": "player_destroyed"})

    return rule


def rule_player_reaches_goal() -> OutcomeRule:
    """Victory when the player shares a tile with a Goal."""

    def rule(
        state: StateView, transaction: Transaction, delta: StateDelta
    ) -> Outcome | None:
        for entity_id in state_all_ids(state):
            if not state.has_component(entity_id, Player):
                continue

            position = state.position_of(entity_id)

            if position is None:
                continue

            for other in state.entities_at(position):
                if state.has_component(other, Goal):
                    return Outcome(
                        kind="victory", details={"reason": "goal_reached"}
                    )

        return None

    return rule


def rule_out_of_moves() -> OutcomeRule:
    """Defeat when the world's RemainingMoves has reached zero."""

    def rule(
        state: StateView, transaction: Transaction, delta: StateDelta
    ) -> Outcome | None:
        remaining = state.get_component(WORLD, RemainingMoves)

        if remaining is not None and remaining.value <= 0:
            return Outcome(kind="defeat", details={"reason": "out_of_moves"})

        return None

    return rule


# --- State iteration helper ---------------------------------------------------
#
# StateView intentionally does not expose "all entity ids" (queries are by
# id/position). Outcome rules need to scan for tagged entities, so this helper
# reaches through the concrete State when available.


def state_all_ids(state: StateView):
    entities = getattr(state, "entities", None)

    if entities is None:
        raise TypeError("outcome rules require a State exposing .entities")

    return tuple(entities.keys())
