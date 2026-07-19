"""The gridlab simulation engine.

Layered as a DAG: ``model`` (state) <- ``ops`` (requests, changes, resolution)
<- ``runtime`` (outcomes, reactions, activation, turns) <- ``io`` (registries,
serialization). This module is the engine's public facade; it re-exports the
names callers need, including the component vocabulary used to author entities.
"""

from gridlab.simulate.model.component import Component
from gridlab.simulate.model.components import (
    Actor,
    CanPush,
    Disabled,
    Door,
    Goal,
    Hazard,
    Health,
    Inventory,
    Key,
    Mirror,
    Patrol,
    Player,
    PressurePlate,
    Pushable,
    PuzzlePhase,
    RemainingMoves,
    Solid,
    TurnNumber,
)
from gridlab.simulate.model.entity import Entity
from gridlab.simulate.model.geometry import (
    CARDINALS,
    EAST,
    NORTH,
    SOUTH,
    WEST,
    Offset,
    Position,
    are_adjacent,
    reflect,
)
from gridlab.simulate.model.ids import WORLD, EntityId, allocate_entity_id
from gridlab.simulate.model.state import (
    RngState,
    SpatialIndex,
    State,
    StateView,
    build_spatial_index,
    is_enabled_solid,
    is_pushable,
    solid_at,
)
from gridlab.simulate.ops.apply import apply_change
from gridlab.simulate.ops.change import (
    AddComponent,
    Change,
    CreateEntity,
    Damage,
    DestroyEntity,
    Relocate,
    RemoveComponent,
    SetComponent,
)
from gridlab.simulate.ops.commit import commit
from gridlab.simulate.ops.delta import StateDelta, compute_delta
from gridlab.simulate.ops.projected import ProjectedState
from gridlab.simulate.ops.request import (
    Attack,
    Drop,
    Intent,
    Move,
    Open,
    Pickup,
    Request,
    Swap,
    Teleport,
    Wait,
)
from gridlab.simulate.ops.resolution import (
    Rejection,
    ResolverRegistry,
    resolve,
)
from gridlab.simulate.ops.resolvers import (
    default_registry,
    register_default_resolvers,
)
from gridlab.simulate.ops.transaction import Cause, Transaction, TransactionId
from gridlab.simulate.ops.validate import ValidationError, validate_or_raise
from gridlab.simulate.runtime.activation import (
    ActivationResult,
    Engine,
    ReactionLimitError,
    RejectedRequest,
    default_engine,
    run_activation,
)
from gridlab.simulate.runtime.outcome import (
    Outcome,
    OutcomeRegistry,
    rule_defeat_without_player,
    rule_out_of_moves,
    rule_player_reaches_goal,
)
from gridlab.simulate.runtime.reactions import (
    ReactionRegistry,
    default_reaction_registry,
)
from gridlab.simulate.runtime.turn import (
    MIRROR_ENEMY,
    PATROL,
    PLAYER,
    ControllerRegistry,
    Game,
    TurnContext,
    TurnResult,
    build_default_controllers,
)
from gridlab.simulate.io.registries import TypeRegistry, default_type_registry
from gridlab.simulate.io.serialize import (
    SCHEMA_VERSION,
    decode_state,
    encode_state,
    restore_json,
    snapshot_json,
)

__all__ = [
    # model: identity / geometry
    "EntityId",
    "WORLD",
    "allocate_entity_id",
    "Position",
    "Offset",
    "are_adjacent",
    "reflect",
    "NORTH",
    "SOUTH",
    "EAST",
    "WEST",
    "CARDINALS",
    # model: entities / state
    "Component",
    "Entity",
    "State",
    "StateView",
    "SpatialIndex",
    "RngState",
    "build_spatial_index",
    "solid_at",
    "is_enabled_solid",
    "is_pushable",
    # model: components
    "Solid",
    "Pushable",
    "CanPush",
    "Disabled",
    "Health",
    "Hazard",
    "Key",
    "Door",
    "Inventory",
    "Patrol",
    "Mirror",
    "PressurePlate",
    "Goal",
    "Actor",
    "Player",
    "TurnNumber",
    "RemainingMoves",
    "PuzzlePhase",
    # ops: requests / changes / transactions
    "Request",
    "Intent",
    "Move",
    "Teleport",
    "Swap",
    "Wait",
    "Attack",
    "Open",
    "Pickup",
    "Drop",
    "Change",
    "Relocate",
    "SetComponent",
    "AddComponent",
    "RemoveComponent",
    "CreateEntity",
    "DestroyEntity",
    "Damage",
    "Transaction",
    "Cause",
    "TransactionId",
    # ops: resolution / validation / commit / apply / projection
    "resolve",
    "Rejection",
    "ResolverRegistry",
    "default_registry",
    "register_default_resolvers",
    "apply_change",
    "ProjectedState",
    "validate_or_raise",
    "ValidationError",
    "commit",
    "StateDelta",
    "compute_delta",
    # runtime: outcomes / reactions
    "Outcome",
    "OutcomeRegistry",
    "rule_defeat_without_player",
    "rule_player_reaches_goal",
    "rule_out_of_moves",
    "ReactionRegistry",
    "default_reaction_registry",
    # runtime: activation / turns
    "Engine",
    "default_engine",
    "run_activation",
    "ActivationResult",
    "RejectedRequest",
    "ReactionLimitError",
    "Game",
    "TurnContext",
    "TurnResult",
    "ControllerRegistry",
    "build_default_controllers",
    "PLAYER",
    "PATROL",
    "MIRROR_ENEMY",
    # io: registries / serialization
    "TypeRegistry",
    "default_type_registry",
    "snapshot_json",
    "restore_json",
    "encode_state",
    "decode_state",
    "SCHEMA_VERSION",
]
