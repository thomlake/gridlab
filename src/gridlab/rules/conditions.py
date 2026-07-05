"""Built-in, pure, side-effect-free rule conditions (design §12.3)."""

from __future__ import annotations

from ..core.components import Direction, PeriodicActor
from ..core.registry import Registry
from .base import RuleContext


def subject_has_tag(ctx: RuleContext) -> bool:
    subject = ctx.subject
    return subject is not None and subject.has_tag(ctx.param("tag"))


def subject_has_component(ctx: RuleContext) -> bool:
    subject = ctx.subject
    return subject is not None and subject.has(ctx.param("component"))


def cell_contains(ctx: RuleContext) -> bool:
    """True if the event's cell holds an entity matching a tag."""
    if ctx.event is None or ctx.event.position is None:
        return False
    tag = ctx.param("tag")
    position = ctx.event.position
    for entity in ctx.world.entities_sorted():
        if entity.position == position and entity.has_tag(tag):
            return True
    return False


def turn_matches_period(ctx: RuleContext) -> bool:
    """True on turns when the subject's hidden ``PeriodicActor`` schedule fires."""
    subject = ctx.subject
    if subject is None:
        return False
    actor = subject.get("PeriodicActor")
    if not isinstance(actor, PeriodicActor):
        return False
    if ctx.turn <= 0:
        return False
    return (ctx.turn - actor.offset) % actor.period == 0


def subject_has_direction(ctx: RuleContext) -> bool:
    subject = ctx.subject
    return subject is not None and isinstance(subject.get("Direction"), Direction)


def global_equals(ctx: RuleContext) -> bool:
    return ctx.world.globals.get(ctx.param("key")) == ctx.param("value")


def register_builtin_conditions(registry: Registry) -> None:
    registry.register_condition("subject_has_tag", subject_has_tag)
    registry.register_condition("subject_has_component", subject_has_component)
    registry.register_condition("cell_contains", cell_contains)
    registry.register_condition("turn_matches_period", turn_matches_period)
    registry.register_condition("subject_has_direction", subject_has_direction)
    registry.register_condition("global_equals", global_equals)
