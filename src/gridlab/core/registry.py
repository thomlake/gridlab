"""Central name -> implementation registry (design §5, §13).

A ``Registry`` maps stable string names to component types, rule conditions,
rule effects, goal factories, and entity templates. It is the single point
through which declarative YAML configuration and (later) plugins bind to Python
implementations. Registration order never affects semantics; all lookups are by
explicit name.
"""

from __future__ import annotations

from typing import Any, Callable

from .components import COMPONENT_TYPES, _Component


class Registry:
    def __init__(self) -> None:
        self._components: dict[str, type[_Component]] = dict(COMPONENT_TYPES)
        self._conditions: dict[str, Callable[..., bool]] = {}
        self._effects: dict[str, Callable[..., None]] = {}
        self._goals: dict[str, Callable[..., Any]] = {}
        self._entity_templates: dict[str, Any] = {}

    # -- components --
    def component_type(self, kind: str) -> type[_Component]:
        try:
            return self._components[kind]
        except KeyError as exc:
            raise KeyError(f"unknown component kind {kind!r}") from exc

    # -- conditions --
    def register_condition(self, name: str, fn: Callable[..., bool]) -> None:
        if name in self._conditions:
            raise ValueError(f"condition {name!r} already registered")
        self._conditions[name] = fn

    def condition(self, name: str) -> Callable[..., bool]:
        try:
            return self._conditions[name]
        except KeyError as exc:
            raise KeyError(f"unknown condition {name!r}") from exc

    # -- effects --
    def register_effect(self, name: str, fn: Callable[..., None]) -> None:
        if name in self._effects:
            raise ValueError(f"effect {name!r} already registered")
        self._effects[name] = fn

    def effect(self, name: str) -> Callable[..., None]:
        try:
            return self._effects[name]
        except KeyError as exc:
            raise KeyError(f"unknown effect {name!r}") from exc

    # -- goals --
    def register_goal(self, name: str, factory: Callable[..., Any]) -> None:
        if name in self._goals:
            raise ValueError(f"goal {name!r} already registered")
        self._goals[name] = factory

    def goal(self, name: str) -> Callable[..., Any]:
        try:
            return self._goals[name]
        except KeyError as exc:
            raise KeyError(f"unknown goal {name!r}") from exc


def default_registry() -> Registry:
    """Build a registry populated with all built-in conditions, effects, goals."""
    from ..goals.predicates import register_builtin_goals
    from ..rules.conditions import register_builtin_conditions
    from ..rules.effects import register_builtin_effects

    registry = Registry()
    register_builtin_conditions(registry)
    register_builtin_effects(registry)
    register_builtin_goals(registry)
    return registry
