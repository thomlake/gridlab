"""Fully-resolved, serializable game instance (design §14).

A ``GameInstance`` is the frozen result of resolving a scenario: grid, initial
entities, rules, goal, reward, observation policy, and turn/action/seed settings.
Generated instances must not depend on later configuration changes, so an
instance is fully self-contained and round-trips through JSON.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from ..core.actions import ActionType
from ..core.entities import Entity
from ..core.resolution import ConflictPolicy
from ..core.state import Grid
from ..goals.base import GoalSpec
from ..goals.rewards import RewardConfig
from ..observation.policy import ObservationConfig
from ..rules.base import RuleSpec

DEFAULT_ACTIONS: tuple[ActionType, ...] = (
    ActionType.MOVE_NORTH,
    ActionType.MOVE_SOUTH,
    ActionType.MOVE_EAST,
    ActionType.MOVE_WEST,
    ActionType.INTERACT,
    ActionType.WAIT,
)


class InteractPolicy(str, Enum):
    CURRENT = "current"
    FACING = "facing"
    CURRENT_THEN_FACING = "current_then_facing"
    FACING_THEN_CURRENT = "facing_then_current"


class GameInstance(BaseModel):
    version: str = "1"
    name: str = "unnamed"
    grid: Grid
    entities: list[Entity] = Field(default_factory=list)
    rules: tuple[RuleSpec, ...] = ()
    goal: GoalSpec
    reward: RewardConfig = Field(default_factory=RewardConfig)
    observation: ObservationConfig = Field(default_factory=ObservationConfig)
    turn_limit: int = 100
    enabled_actions: tuple[ActionType, ...] = DEFAULT_ACTIONS
    seed: int = 0
    conflict_policy: ConflictPolicy = ConflictPolicy.ALL_FAIL
    interact_policy: InteractPolicy = InteractPolicy.CURRENT_THEN_FACING
    player_tag: str = "player"
