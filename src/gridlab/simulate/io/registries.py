"""Stable type identifiers for serialization.

Serialization uses stable string ids rather than Python module paths, so
renaming or moving a class never invalidates snapshots or traces (design
Section 48). One registry covers every serializable value type: the identity and
geometry values, entities, components, changes, and requests.
"""

from gridlab.simulate.ops import change as _change
from gridlab.simulate.model import components as _components
from gridlab.simulate.ops import request as _request
from gridlab.simulate.model.entity import Entity
from gridlab.simulate.model.geometry import Offset, Position
from gridlab.simulate.model.ids import EntityId


class TypeRegistry:
    """A bijection between stable type ids and Python types."""

    def __init__(self) -> None:
        self._by_id: dict[str, type] = {}
        self._by_type: dict[type, str] = {}

    def register(self, type_id: str, cls: type) -> None:
        if type_id in self._by_id:
            raise ValueError(f"type id already registered: {type_id}")

        if cls in self._by_type:
            raise ValueError(f"type already registered: {cls.__name__}")

        self._by_id[type_id] = cls
        self._by_type[cls] = type_id

    def id_of(self, cls: type) -> str:
        type_id = self._by_type.get(cls)

        if type_id is None:
            raise KeyError(f"unregistered type: {cls.__name__}")

        return type_id

    def type_of(self, type_id: str) -> type:
        cls = self._by_id.get(type_id)

        if cls is None:
            raise KeyError(f"unknown type id: {type_id}")

        return cls

    def has_type(self, cls: type) -> bool:
        return cls in self._by_type


# Stable ids for value/identity types and the entity container.
_CORE_TYPES: tuple[tuple[str, type], ...] = (
    ("entity_id", EntityId),
    ("position", Position),
    ("offset", Offset),
    ("entity", Entity),
)

# Stable ids for components. Kept explicit (not derived from class names) so
# refactors cannot silently change the on-disk format.
_COMPONENT_TYPES: tuple[tuple[str, type], ...] = (
    ("solid", _components.Solid),
    ("pushable", _components.Pushable),
    ("can_push", _components.CanPush),
    ("disabled", _components.Disabled),
    ("health", _components.Health),
    ("hazard", _components.Hazard),
    ("key", _components.Key),
    ("door", _components.Door),
    ("inventory", _components.Inventory),
    ("patrol", _components.Patrol),
    ("mirror", _components.Mirror),
    ("pressure_plate", _components.PressurePlate),
    ("goal", _components.Goal),
    ("actor", _components.Actor),
    ("player", _components.Player),
    ("turn_number", _components.TurnNumber),
    ("remaining_moves", _components.RemainingMoves),
    ("puzzle_phase", _components.PuzzlePhase),
)

# Stable ids for changes and requests (for trace/replay serialization).
_CHANGE_TYPES: tuple[tuple[str, type], ...] = (
    ("relocate", _change.Relocate),
    ("set_component", _change.SetComponent),
    ("add_component", _change.AddComponent),
    ("remove_component", _change.RemoveComponent),
    ("create_entity", _change.CreateEntity),
    ("destroy_entity", _change.DestroyEntity),
    ("damage", _change.Damage),
)

_REQUEST_TYPES: tuple[tuple[str, type], ...] = (
    ("move", _request.Move),
    ("teleport", _request.Teleport),
    ("swap", _request.Swap),
    ("wait", _request.Wait),
    ("attack", _request.Attack),
    ("open", _request.Open),
    ("pickup", _request.Pickup),
    ("drop", _request.Drop),
)


def default_type_registry() -> TypeRegistry:
    """A registry populated with every V1 serializable type."""

    registry = TypeRegistry()

    for groups in (
        _CORE_TYPES,
        _COMPONENT_TYPES,
        _CHANGE_TYPES,
        _REQUEST_TYPES,
    ):
        for type_id, cls in groups:
            registry.register(type_id, cls)

    return registry
