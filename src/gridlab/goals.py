"""Goals: small objects evaluated at every stable boundary.

A goal encodes success, failure, and reward in one place. Generic predicate
composition is not required; ``CompositeGoal`` is a thin convenience for the
common "reach the exit, but lose on death" shape.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from gridlab.changeset import ChangeSet
from gridlab.entity import Health
from gridlab.types import EntityId, Position
from gridlab.world import WorldState

if TYPE_CHECKING:
    from gridlab.context import TurnContext


@dataclass(frozen=True)
class GoalResult:
    reward: float = 0.0
    terminated: bool = False
    success: bool = False


class Goal:
    def evaluate(
        self, world: WorldState, changes: ChangeSet, context: "TurnContext"
    ) -> GoalResult:
        raise NotImplementedError


class ReachExitGoal(Goal):
    """Terminal success when the player stands on the exit tile.

    Reward is emitted only on success, so evaluating this at every wave boundary
    does not double-count.
    """

    def __init__(self, exit_position: Position, reward: float = 1.0) -> None:
        self.exit_position = exit_position
        self.reward = reward

    def evaluate(
        self, world: WorldState, changes: ChangeSet, context: "TurnContext"
    ) -> GoalResult:
        if world.player().position == self.exit_position:
            return GoalResult(reward=self.reward, terminated=True, success=True)

        return GoalResult()


class PlayerDeathFail(Goal):
    """Terminal failure when the player's Health is depleted."""

    def __init__(self, penalty: float = -1.0) -> None:
        self.penalty = penalty

    def evaluate(
        self, world: WorldState, changes: ChangeSet, context: "TurnContext"
    ) -> GoalResult:
        health = world.player().maybe(Health)
        if health is not None and health.dead:
            return GoalResult(reward=self.penalty, terminated=True, success=False)

        return GoalResult()


class EntityAtGoal(Goal):
    """Terminal success when a specific entity reaches a target tile.

    Useful for tasks framed around a non-player entity (e.g. push a block onto a
    target). Fails safe: a removed target entity does not terminate.
    """

    def __init__(
        self, entity_id: EntityId, target: Position, reward: float = 1.0
    ) -> None:
        self.entity_id = entity_id
        self.target = target
        self.reward = reward

    def evaluate(
        self, world: WorldState, changes: ChangeSet, context: "TurnContext"
    ) -> GoalResult:
        entity = world.entities.get(self.entity_id)
        if entity is not None and entity.position == self.target:
            return GoalResult(reward=self.reward, terminated=True, success=True)

        return GoalResult()


class CompositeGoal(Goal):
    """Combine sub-goals: rewards sum; the first sub-goal (in order) that
    terminates decides termination and success."""

    def __init__(self, goals: Sequence[Goal]) -> None:
        self.goals = list(goals)

    def evaluate(
        self, world: WorldState, changes: ChangeSet, context: "TurnContext"
    ) -> GoalResult:
        total_reward = 0.0
        terminated = False
        success = False

        for goal in self.goals:
            result = goal.evaluate(world, changes, context)
            total_reward += result.reward
            # First terminating sub-goal wins the terminal verdict.
            if result.terminated and not terminated:
                terminated = True
                success = result.success

        return GoalResult(reward=total_reward, terminated=terminated, success=success)
