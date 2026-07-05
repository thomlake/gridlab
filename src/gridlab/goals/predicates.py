"""Built-in goal predicates and composition (design §18, §18.1)."""

from __future__ import annotations

from typing import Any, Sequence

from ..core.events import Event
from ..core.geometry import Position
from ..core.registry import Registry
from ..core.state import WorldState
from .base import Goal, GoalResult, GoalSpec, build_goal


class AgentAtPosition:
    def __init__(self, target: Position, agent_tag: str = "player") -> None:
        self.target = target
        self.agent_tag = agent_tag

    def evaluate(self, before: WorldState, after: WorldState, events: Sequence[Event]) -> GoalResult:
        agent = after.first_with_tag(self.agent_tag)
        done = agent is not None and agent.position == self.target
        return GoalResult(completed=done, progress=1.0 if done else 0.0)

    def target_positions(self) -> tuple[Position, ...]:
        return (self.target,)


class AllSwitchesActive:
    def __init__(self, switch_tag: str = "switch") -> None:
        self.switch_tag = switch_tag

    def evaluate(self, before: WorldState, after: WorldState, events: Sequence[Event]) -> GoalResult:
        switches = after.entities_with_tag(self.switch_tag)
        if not switches:
            return GoalResult(completed=False)
        active = [s for s in switches if getattr(s.get("ToggleState"), "active", False)]
        done = len(active) == len(switches)
        return GoalResult(completed=done, progress=len(active) / len(switches))


class AvoidCapture:
    """Fails if the agent shares a tile with any entity carrying ``enemy_tag``."""

    def __init__(self, enemy_tag: str = "enemy", agent_tag: str = "player") -> None:
        self.enemy_tag = enemy_tag
        self.agent_tag = agent_tag

    def evaluate(self, before: WorldState, after: WorldState, events: Sequence[Event]) -> GoalResult:
        agent = after.first_with_tag(self.agent_tag)
        if agent is None:
            return GoalResult(failed=True)
        for enemy in after.entities_with_tag(self.enemy_tag):
            if enemy.position == agent.position:
                return GoalResult(failed=True)
        return GoalResult(completed=False)


class AllOf:
    def __init__(self, subgoals: list[Goal]) -> None:
        self.subgoals = subgoals

    def evaluate(self, before: WorldState, after: WorldState, events: Sequence[Event]) -> GoalResult:
        results = [g.evaluate(before, after, events) for g in self.subgoals]
        if any(r.failed for r in results):
            return GoalResult(failed=True)
        completed = all(r.completed for r in results)
        progress = sum(r.progress for r in results) / len(results) if results else 0.0
        return GoalResult(completed=completed, progress=progress)

    def target_positions(self) -> tuple[Position, ...]:
        return _collect_targets(self.subgoals)


class AnyOf:
    def __init__(self, subgoals: list[Goal]) -> None:
        self.subgoals = subgoals

    def evaluate(self, before: WorldState, after: WorldState, events: Sequence[Event]) -> GoalResult:
        results = [g.evaluate(before, after, events) for g in self.subgoals]
        completed = any(r.completed for r in results)
        failed = all(r.failed for r in results) if results else False
        progress = max((r.progress for r in results), default=0.0)
        return GoalResult(completed=completed, failed=failed, progress=progress)

    def target_positions(self) -> tuple[Position, ...]:
        return _collect_targets(self.subgoals)


def goal_target_positions(goal: Goal) -> tuple[Position, ...]:
    """Spatial target tiles a goal exposes for display, or empty if it has none.

    Goals with a location (e.g. reach-a-tile) implement ``target_positions``;
    composites aggregate their children. Non-spatial goals contribute nothing.
    """
    getter = getattr(goal, "target_positions", None)
    return tuple(getter()) if callable(getter) else ()


def _collect_targets(subgoals: Sequence[Goal]) -> tuple[Position, ...]:
    targets: list[Position] = []
    for subgoal in subgoals:
        targets.extend(goal_target_positions(subgoal))
    return tuple(targets)


# -- factories --

def _agent_at_position(params: dict[str, Any], registry: Registry) -> Goal:
    pos = params["position"]
    return AgentAtPosition(
        target=Position(row=pos["row"], col=pos["col"]),
        agent_tag=params.get("agent_tag", "player"),
    )


def _all_switches_active(params: dict[str, Any], registry: Registry) -> Goal:
    return AllSwitchesActive(switch_tag=params.get("switch_tag", "switch"))


def _avoid_capture(params: dict[str, Any], registry: Registry) -> Goal:
    return AvoidCapture(
        enemy_tag=params.get("enemy_tag", "enemy"),
        agent_tag=params.get("agent_tag", "player"),
    )


def _all_of(params: dict[str, Any], registry: Registry) -> Goal:
    subs = [build_goal(GoalSpec(**s), registry) for s in params["subgoals"]]
    return AllOf(subs)


def _any_of(params: dict[str, Any], registry: Registry) -> Goal:
    subs = [build_goal(GoalSpec(**s), registry) for s in params["subgoals"]]
    return AnyOf(subs)


def register_builtin_goals(registry: Registry) -> None:
    registry.register_goal("agent_at_position", _agent_at_position)
    registry.register_goal("all_switches_active", _all_switches_active)
    registry.register_goal("avoid_capture", _avoid_capture)
    registry.register_goal("all_of", _all_of)
    registry.register_goal("any_of", _any_of)
