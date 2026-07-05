"""Goals as predicates over state and events (design §18)."""

from __future__ import annotations

from typing import Any, Protocol, Sequence, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from ..core.events import Event
from ..core.state import WorldState


class GoalResult(BaseModel):
    completed: bool = False
    failed: bool = False
    progress: float = 0.0


@runtime_checkable
class Goal(Protocol):
    def evaluate(
        self, before: WorldState, after: WorldState, events: Sequence[Event]
    ) -> GoalResult: ...


class GoalSpec(BaseModel):
    """Declarative goal configuration."""

    model_config = ConfigDict(frozen=True)

    type: str
    params: dict[str, Any] = Field(default_factory=dict)


def build_goal(spec: GoalSpec, registry) -> Goal:
    factory = registry.goal(spec.type)
    return factory(spec.params, registry)
