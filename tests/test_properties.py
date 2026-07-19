"""Property tests (Hypothesis): invariants that must hold for any inputs."""

from hypothesis import given, settings
from hypothesis import strategies as st

from gridlab import (
    EAST,
    Entity,
    EntityId,
    Move,
    NORTH,
    Position,
    SOUTH,
    State,
    WEST,
    WORLD,
    build_default_controllers,
    default_engine,
    default_registry,
    encode_state,
    is_enabled_solid,
    resolve,
    restore_json,
    snapshot_json,
    Game,
)
from gridlab import (
    Actor,
    CanPush,
    Player,
    Pushable,
    Solid,
    TurnNumber,
)
from gridlab import default_type_registry
from gridlab import PLAYER

TYPES = default_type_registry()
REG = default_registry()

_cell = st.tuples(
    st.tuples(st.integers(0, 4), st.integers(0, 4)).filter(lambda p: p != (0, 0)),
    st.sampled_from(["wall", "crate"]),
)
_worlds = st.lists(_cell, max_size=8)
_moves = st.lists(st.sampled_from([NORTH, SOUTH, EAST, WEST]), max_size=12)


def _build(spec) -> tuple[State, EntityId]:
    state = State()
    state.add_entity(Entity.create(WORLD, TurnNumber(0)))
    player = EntityId("p")
    state.add_entity(
        Entity.create(
            player,
            Position(0, 0),
            Solid(),
            CanPush(),
            Player(),
            Actor(controller=PLAYER, initiative=0),
        )
    )

    # Later entries win, so each cell holds at most one object.
    cells = {}

    for (x, y), tag in spec:
        cells[(x, y)] = tag

    for index, ((x, y), tag) in enumerate(cells.items()):
        entity_id = EntityId(f"o{index}")

        if tag == "wall":
            state.add_entity(Entity.create(entity_id, Position(x, y), Solid()))

        else:
            # Chain-pushing crates carry both, so pushes propagate through them.
            state.add_entity(
                Entity.create(
                    entity_id, Position(x, y), Solid(), Pushable(), CanPush()
                )
            )

    return state, player


def _run(state: State, player: EntityId, moves) -> None:
    game = Game(state, default_engine([]), build_default_controllers())

    for offset in moves:
        position = state.position_of(player)

        if position is None:
            break

        game.step(Move(player, position + offset))


def _one_enabled_solid_per_tile(state: State) -> bool:
    counts: dict[Position, int] = {}

    for entity_id, entity in state.entities.items():
        position = entity.get(Position)

        if position is not None and is_enabled_solid(state, entity_id):
            counts[position] = counts.get(position, 0) + 1

    return all(count <= 1 for count in counts.values())


@settings(max_examples=200)
@given(_worlds, _moves)
def test_commit_preserves_spatial_invariant(spec, moves):
    state, player = _build(spec)

    _run(state, player, moves)

    assert _one_enabled_solid_per_tile(state)


@settings(max_examples=200)
@given(_worlds, _moves)
def test_replay_is_deterministic(spec, moves):
    state_a, player_a = _build(spec)
    state_b, player_b = _build(spec)

    _run(state_a, player_a, moves)
    _run(state_b, player_b, moves)

    assert encode_state(TYPES, state_a) == encode_state(TYPES, state_b)


@settings(max_examples=200)
@given(_worlds, _moves)
def test_serialization_round_trips(spec, moves):
    state, player = _build(spec)
    _run(state, player, moves)

    restored = restore_json(snapshot_json(state))

    assert encode_state(TYPES, restored) == encode_state(TYPES, state)


@settings(max_examples=200)
@given(_worlds, st.sampled_from([NORTH, SOUTH, EAST, WEST]))
def test_resolution_never_mutates_state(spec, offset):
    state, player = _build(spec)
    before = encode_state(TYPES, state)
    destination = state.position_of(player) + offset

    resolve(state, Move(player, destination), REG)

    assert encode_state(TYPES, state) == before
