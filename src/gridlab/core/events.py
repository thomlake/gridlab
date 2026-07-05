"""Immutable event records (design §11).

Every meaningful simulation change emits an ``Event``. Events serve three
purposes: triggering mechanics, debugging/replay, and external evaluation.
Events carry a monotonic ``sequence`` for stable ordering.
"""

from __future__ import annotations

from collections import Counter
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .geometry import Position


class Stage(str, Enum):
    """Internal turn stages (design §9). Recorded on each event."""

    BEGIN_TURN = "begin_turn"
    VALIDATE_PLAYER_ACTION = "validate_player_action"
    RESOLVE_PLAYER_ACTION = "resolve_player_action"
    IMMEDIATE_CONSEQUENCES = "immediate_consequences"
    COLLECT_AUTONOMOUS_INTENTS = "collect_autonomous_intents"
    RESOLVE_AUTONOMOUS_CONFLICTS = "resolve_autonomous_conflicts"
    COMMIT_AUTONOMOUS = "commit_autonomous"
    RESULTING_CONSEQUENCES = "resulting_consequences"
    ADVANCE_TIMERS = "advance_timers"
    EVALUATE_GOALS = "evaluate_goals"
    EMIT_OBSERVATION = "emit_observation"


class EventType(str, Enum):
    ACTION_ATTEMPTED = "action_attempted"
    ACTION_REJECTED = "action_rejected"
    ENTITY_MOVED = "entity_moved"
    MOVEMENT_BLOCKED = "movement_blocked"
    MOVEMENT_CONFLICT = "movement_conflict"
    ENTITY_ENTERED_CELL = "entity_entered_cell"
    ENTITY_LEFT_CELL = "entity_left_cell"
    ENTITY_SPAWNED = "entity_spawned"
    ENTITY_REMOVED = "entity_removed"
    COMPONENT_CHANGED = "component_changed"
    GLOBAL_CHANGED = "global_changed"
    SWITCH_ACTIVATED = "switch_activated"
    DAMAGE_APPLIED = "damage_applied"
    ITEM_COLLECTED = "item_collected"
    GOAL_PROGRESSED = "goal_progressed"
    GOAL_COMPLETED = "goal_completed"
    EPISODE_TERMINATED = "episode_terminated"
    INTERACTION = "interaction"


class Event(BaseModel):
    model_config = ConfigDict(frozen=True)

    sequence: int
    turn: int
    stage: Stage
    type: EventType
    source_id: int | None = None
    target_id: int | None = None
    position: Position | None = None
    # ``public`` marks whether the event may appear in the public trace.
    # Hidden mechanics may emit privileged-only events (design §11).
    public: bool = True
    data: dict[str, Any] = Field(default_factory=dict)


class EventBus:
    """Assigns monotonic sequence numbers to events within a turn.

    Shared between the kernel and the rule engine so that kernel-emitted and
    rule-emitted events interleave in a single deterministic order.
    """

    def __init__(self, turn: int) -> None:
        self.turn = turn
        self._sequence = 0
        self.events: list[Event] = []
        # Turn-scoped dispatch bookkeeping shared with the rule engine so each
        # event is dispatched to event-triggered rules exactly once, even though
        # the cascade runs across several stages.
        self.cursor = 0
        self.processed = 0
        self.firings: Counter[str] = Counter()

    def emit(
        self,
        stage: Stage,
        type: EventType,
        *,
        source_id: int | None = None,
        target_id: int | None = None,
        position: Position | None = None,
        public: bool = True,
        data: dict[str, Any] | None = None,
    ) -> Event:
        event = Event(
            sequence=self._sequence,
            turn=self.turn,
            stage=stage,
            type=type,
            source_id=source_id,
            target_id=target_id,
            position=position,
            public=public,
            data=data or {},
        )
        self._sequence += 1
        self.events.append(event)
        return event
