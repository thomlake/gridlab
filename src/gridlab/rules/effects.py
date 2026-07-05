"""Built-in rule effects (design §12.4).

Effects submit proposed mutations through the ``Mutator`` rather than touching
world state directly.
"""

from __future__ import annotations

from ..core.components import Direction
from ..core.events import EventType
from ..core.registry import Registry
from ..core.resolution import MoveIntent
from .base import RuleContext
from .selectors import select_entities


def set_component_field(ctx: RuleContext) -> None:
    selector = ctx.param("selector", {})
    component = ctx.param("component")
    field = ctx.param("field")
    value = ctx.param("value")
    for entity in select_entities(ctx.world, selector):
        if entity.has(component):
            ctx.mutator.set_component_field(entity.id, component, field, value)


def set_global(ctx: RuleContext) -> None:
    ctx.mutator.set_global(ctx.param("key"), ctx.param("value"))


def reverse_direction(ctx: RuleContext) -> None:
    subject = ctx.subject
    if subject is None:
        return
    direction = subject.get("Direction")
    if isinstance(direction, Direction):
        ctx.mutator.set_component_field(
            subject.id, "Direction", "value", direction.value.opposite()
        )


def propose_move_in_direction(ctx: RuleContext) -> None:
    subject = ctx.subject
    if subject is None or subject.position is None:
        return
    direction = subject.get("Direction")
    if not isinstance(direction, Direction):
        return
    destination = subject.position.step(direction.value)
    ctx.mutator.propose_move(
        MoveIntent(
            actor_id=subject.id,
            source=subject.position,
            destination=destination,
            priority=ctx.param("priority", 0),
        )
    )


def emit_event(ctx: RuleContext) -> None:
    type_name = ctx.param("type", EventType.SWITCH_ACTIVATED.value)
    subject = ctx.subject
    ctx.mutator.emit_event(
        EventType(type_name),
        source_id=subject.id if subject else None,
        position=subject.position if subject else None,
        public=ctx.param("public", True),
        data=ctx.param("data", {}),
    )


def add_reward(ctx: RuleContext) -> None:
    ctx.mutator.add_reward(float(ctx.param("amount", 0.0)))


def end_episode(ctx: RuleContext) -> None:
    ctx.mutator.end_episode(bool(ctx.param("success", True)))


def register_builtin_effects(registry: Registry) -> None:
    registry.register_effect("set_component_field", set_component_field)
    registry.register_effect("set_global", set_global)
    registry.register_effect("reverse_direction", reverse_direction)
    registry.register_effect("propose_move_in_direction", propose_move_in_direction)
    registry.register_effect("emit_event", emit_event)
    registry.register_effect("add_reward", add_reward)
    registry.register_effect("end_episode", end_episode)
