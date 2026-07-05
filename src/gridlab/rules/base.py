"""Declarative rule specifications and the per-firing rule context (design §12)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.events import Event, EventType, Stage
from ..core.rng import RngHub
from ..core.state import WorldState

# Forward reference; Mutator lives in .mutation.
Mutator = Any


class TriggerSpec(BaseModel):
    """A rule fires either on an event type or on entry to a turn stage."""

    model_config = ConfigDict(frozen=True)

    event: EventType | None = None
    stage: Stage | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "TriggerSpec":
        if (self.event is None) == (self.stage is None):
            raise ValueError("trigger must set exactly one of 'event' or 'stage'")
        return self


class ConditionSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class EffectSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class RuleSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    trigger: TriggerSpec
    conditions: tuple[ConditionSpec, ...] = ()
    effects: tuple[EffectSpec, ...] = ()
    priority: int = 0
    max_firings_per_turn: int = 64


@dataclass
class RuleContext:
    """Live context handed to a condition or effect during one rule firing.

    ``subject_id`` is the entity the rule is acting on: the event's source for
    event-triggered rules, or the per-entity binding for stage-triggered rules
    (which the engine evaluates once per candidate entity).
    """

    world: WorldState
    stage: Stage
    turn: int
    mutator: "Mutator"
    rng: RngHub
    event: Event | None = None
    subject_id: int | None = None
    params: dict[str, Any] = None  # type: ignore[assignment]

    def param(self, key: str, default: Any = None) -> Any:
        return (self.params or {}).get(key, default)

    @property
    def subject(self):
        if self.subject_id is None:
            return None
        return self.world.entities.get(self.subject_id)
