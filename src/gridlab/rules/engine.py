"""The rule engine: deterministic dispatch of triggers to effects (design §12.5).

Rules triggered by the same event execute ordered by (priority, rule id). Rules
may emit events that trigger further rules; the cascade is bounded by explicit
per-turn and per-rule limits, and exceeding a limit raises deterministically
rather than silently dropping updates.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from ..core.errors import RuleExecutionError
from ..core.events import EventBus, EventType, Stage
from ..core.registry import Registry
from ..core.rng import RngHub
from ..core.state import WorldState
from .base import RuleContext, RuleSpec
from .mutation import Mutator


class RuleEngine:
    def __init__(
        self,
        rules: list[RuleSpec],
        registry: Registry,
        *,
        max_events_per_turn: int = 1000,
    ) -> None:
        self.registry = registry
        self.max_events_per_turn = max_events_per_turn
        self.rules = sorted(rules, key=lambda r: (r.priority, r.id))
        self._by_event: dict[EventType, list[RuleSpec]] = defaultdict(list)
        self._by_stage: dict[Stage, list[RuleSpec]] = defaultdict(list)
        for rule in self.rules:
            if rule.trigger.event is not None:
                self._by_event[rule.trigger.event].append(rule)
            else:
                self._by_stage[rule.trigger.stage].append(rule)

    # -- event-triggered cascade --

    def run_event_cascade(
        self, world: WorldState, bus: EventBus, rng: RngHub, mutator: Mutator
    ) -> None:
        """Dispatch not-yet-processed events to event-triggered rules.

        The cursor and firing counts live on the bus so that this method, called
        once per turn stage, processes each event exactly once across the whole
        turn (including events emitted mid-cascade).
        """
        while bus.cursor < len(bus.events):
            event = bus.events[bus.cursor]
            bus.cursor += 1
            bus.processed += 1
            if bus.processed > self.max_events_per_turn:
                raise RuleExecutionError(
                    f"event cascade exceeded {self.max_events_per_turn} events in one turn"
                )
            for rule in self._by_event.get(event.type, []):
                mutator.stage = event.stage
                ctx = RuleContext(
                    world=world,
                    stage=event.stage,
                    turn=world.turn,
                    mutator=mutator,
                    rng=rng,
                    event=event,
                    subject_id=event.source_id,
                )
                if self._conditions_pass(rule, ctx):
                    self._count_firing(rule, bus.firings)
                    self._run_effects(rule, ctx)
                    mutator.flush()

    # -- stage-triggered rules (evaluated once per candidate entity) --

    def run_stage(
        self, world: WorldState, bus: EventBus, rng: RngHub, mutator: Mutator, stage: Stage
    ) -> None:
        firings: Counter[str] = Counter()
        for rule in self._by_stage.get(stage, []):
            for entity in world.entities_sorted():
                mutator.stage = stage
                ctx = RuleContext(
                    world=world,
                    stage=stage,
                    turn=world.turn,
                    mutator=mutator,
                    rng=rng,
                    event=None,
                    subject_id=entity.id,
                )
                if self._conditions_pass(rule, ctx):
                    self._count_firing(rule, firings)
                    self._run_effects(rule, ctx)
                    mutator.flush()

    # -- helpers --

    def _count_firing(self, rule: RuleSpec, firings: Counter) -> None:
        firings[rule.id] += 1
        if firings[rule.id] > rule.max_firings_per_turn:
            raise RuleExecutionError(
                f"rule {rule.id!r} exceeded max_firings_per_turn={rule.max_firings_per_turn}"
            )

    def _conditions_pass(self, rule: RuleSpec, ctx: RuleContext) -> bool:
        for spec in rule.conditions:
            fn = self.registry.condition(spec.name)
            ctx.params = spec.params
            try:
                if not fn(ctx):
                    return False
            except Exception as exc:  # noqa: BLE001
                raise RuleExecutionError(
                    f"condition {spec.name!r} in rule {rule.id!r} failed: {exc}"
                ) from exc
        return True

    def _run_effects(self, rule: RuleSpec, ctx: RuleContext) -> None:
        for spec in rule.effects:
            fn = self.registry.effect(spec.name)
            ctx.params = spec.params
            try:
                fn(ctx)
            except Exception as exc:  # noqa: BLE001
                raise RuleExecutionError(
                    f"effect {spec.name!r} in rule {rule.id!r} failed: {exc}"
                ) from exc
