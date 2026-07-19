"""Serialization: snapshots and a self-describing value codec.

All authoritative state is data-only, so it can be snapshotted without executing
game logic (design Part X). The codec is fully self-describing: every non-scalar
value carries its stable type id, so decoding needs no field-type introspection.
Derived structures (the spatial index) are rebuilt after loading, not stored.
"""

import json
from dataclasses import dataclass, fields, is_dataclass

from gridlab.simulate.model.entity import Entity
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId
from gridlab.simulate.io.registries import TypeRegistry, default_type_registry
from gridlab.simulate.model.state import RngState, State, build_spatial_index

SCHEMA_VERSION = 1

# Reserved keys for builtin container/type encodings; component type ids never
# collide because they are plain identifiers.
_TUPLE = "$tuple"
_LIST = "$list"
_DICT = "$dict"
_TYPEREF = "$typeref"
_ENTITY = "$entity"


# --- Value codec --------------------------------------------------------------


def encode_value(registry: TypeRegistry, value: object) -> object:
    """Encode any serializable value to JSON-safe data."""

    if value is None or isinstance(value, (bool, int, float, str)):
        return value

    if isinstance(value, EntityId):
        return {"$t": registry.id_of(EntityId), "value": value.value}

    if isinstance(value, Entity):
        # Components are keyed by type; store their values sorted by type id for
        # a stable, order-independent encoding.
        encoded = sorted(
            (encode_value(registry, component) for component in value.components.values()),
            key=lambda item: item["$t"],
        )

        return {
            "$t": _ENTITY,
            "id": encode_value(registry, value.id),
            "components": encoded,
        }

    if isinstance(value, tuple):
        return {"$t": _TUPLE, "items": [encode_value(registry, v) for v in value]}

    if isinstance(value, list):
        return {"$t": _LIST, "items": [encode_value(registry, v) for v in value]}

    if isinstance(value, dict):
        return {
            "$t": _DICT,
            "items": [
                [encode_value(registry, k), encode_value(registry, v)]
                for k, v in value.items()
            ],
        }

    if isinstance(value, type):
        return {"$t": _TYPEREF, "id": registry.id_of(value)}

    if is_dataclass(value) and registry.has_type(type(value)):
        encoded = {"$t": registry.id_of(type(value))}

        for field in fields(value):
            encoded[field.name] = encode_value(registry, getattr(value, field.name))

        return encoded

    raise TypeError(f"cannot encode value of type {type(value).__name__}")


def decode_value(registry: TypeRegistry, data: object) -> object:
    """Inverse of `encode_value`."""

    if data is None or isinstance(data, (bool, int, float, str)):
        return data

    if not isinstance(data, dict) or "$t" not in data:
        raise TypeError(f"cannot decode value: {data!r}")

    tag = data["$t"]

    if tag == _TUPLE:
        return tuple(decode_value(registry, v) for v in data["items"])

    if tag == _LIST:
        return [decode_value(registry, v) for v in data["items"]]

    if tag == _DICT:
        return {
            decode_value(registry, k): decode_value(registry, v)
            for k, v in data["items"]
        }

    if tag == _TYPEREF:
        return registry.type_of(data["id"])

    if tag == _ENTITY:
        entity_id = decode_value(registry, data["id"])
        components = [decode_value(registry, c) for c in data["components"]]

        return Entity.create(entity_id, *components)

    cls = registry.type_of(tag)

    if cls is EntityId:
        return EntityId(value=data["value"])

    field_values = {
        field.name: decode_value(registry, data[field.name])
        for field in fields(cls)
    }

    return cls(**field_values)


# --- Snapshots ----------------------------------------------------------------


@dataclass(frozen=True)
class StateSnapshot:
    """The logical snapshot: schema, entities, allocator, and RNG state."""

    schema_version: int
    entities: tuple[object, ...]
    next_entity_id: int
    rng_state: int


def encode_state(registry: TypeRegistry, state: State) -> dict:
    """Encode authoritative state to a JSON-safe dict."""

    # Sort entities by id for a deterministic snapshot.
    ordered = sorted(state.entities.values(), key=lambda e: e.id.value)

    return {
        "schema_version": SCHEMA_VERSION,
        "entities": [encode_value(registry, entity) for entity in ordered],
        "next_entity_id": state.next_entity_id,
        "rng_state": state.rng.state,
    }


def decode_state(registry: TypeRegistry, data: dict) -> State:
    """Rebuild authoritative state (including derived indexes) from a snapshot."""

    version = data["schema_version"]

    if version != SCHEMA_VERSION:
        raise ValueError(f"unsupported snapshot schema version: {version}")

    entities = {}

    for encoded in data["entities"]:
        entity = decode_value(registry, encoded)
        entities[entity.id] = entity

    state = State(
        entities=entities,
        next_entity_id=data["next_entity_id"],
        rng=RngState(state=data["rng_state"]),
        spatial=build_spatial_index(entities),
    )
    validate_loaded_state(state)

    return state


def validate_loaded_state(state: State) -> None:
    """Fail loudly if a loaded snapshot has dangling entity references."""

    from gridlab.simulate.model.components import Inventory, Mirror

    for entity_id, entity in state.entities.items():
        mirror = entity.get(Mirror)

        if mirror is not None and not state.exists(mirror.target):
            raise ValueError(
                f"{entity_id.value} mirrors missing entity {mirror.target.value}"
            )

        inventory = entity.get(Inventory)

        if inventory is not None:
            for item in inventory.items:
                if not state.exists(item):
                    raise ValueError(
                        f"{entity_id.value} carries missing item {item.value}"
                    )


# --- Convenience --------------------------------------------------------------


def snapshot_json(state: State, registry: TypeRegistry | None = None) -> str:
    """Serialize state to a JSON string using the default registry."""

    registry = registry or default_type_registry()

    return json.dumps(encode_state(registry, state))


def restore_json(text: str, registry: TypeRegistry | None = None) -> State:
    """Deserialize state from a JSON string using the default registry."""

    registry = registry or default_type_registry()

    return decode_state(registry, json.loads(text))
