# Gridlab

*Causal inference in text-based grid games*

Gridlab is a deterministic, turn-based simulation engine for games played on a
two-dimensional grid: Sokoban-style puzzles, puzzle roguelikes, and games with
pushing, doors, keys, switches, traps, hazards, enemies, and linked objects —
where one action can trigger an immediate cascade of consequences.

The engine is intentionally narrow. It assumes discrete turns, discrete grid
positions, deterministic simulation, relatively small worlds, and mechanics that
**compose without being tightly coupled**. Rendering, content authoring, and
presentation are kept separate from the simulation core.

See [`docs/SIMULATION_DESIGN.md`](docs/SIMULATION_DESIGN.md) for the full design.

## The core idea

Everything flows through one pipeline:

```
Request → Resolve → Validate → Commit → StateDelta → Outcome → React → (more Requests)
```

The central distinction is between **requests** and **changes**:

- A **Request** describes *attempted behavior* (`Move`, `Teleport`, `Swap`,
  `Attack`, `Open`, …).
- A **Change** is a *canonical state mutation* (`Relocate`, `SetComponent`,
  `Damage`, `CreateEntity`, …).

Different behaviors resolve into the same changes — `Move`, `Teleport`, and
`Swap` all emit `Relocate` — so downstream mechanics compose across them. A
pressure plate doesn't care *how* something arrived on its tile; it reacts to
the resulting occupancy change. This is what lets mechanics stay decoupled.

## Requirements & install

Python ≥ 3.11. The project uses [`uv`](https://docs.astral.sh/uv/):

```shell
uv sync            # install project + dev dependencies (pytest, hypothesis)
```

## Quickstart

Build a tiny Sokoban level, push a crate onto a pressure plate, and reach a goal:

```python
from gridlab import (
    State, Entity, EntityId, WORLD, Position, TurnNumber,
    Solid, CanPush, Pushable, Player, Actor, PressurePlate, Goal,
    Game, Move, PLAYER, default_engine, build_default_controllers,
    rule_player_reaches_goal, rule_defeat_without_player,
)
from gridlab.render import render

state = State()
state.add_entity(Entity.create(WORLD, TurnNumber(0)))

player, crate, plate, goal = map(EntityId, ("player", "crate", "plate", "goal"))
state.add_entity(Entity.create(
    player, Position(1, 1), Solid(), CanPush(), Player(),
    Actor(controller=PLAYER),
))
state.add_entity(Entity.create(crate, Position(2, 1), Solid(), Pushable()))
state.add_entity(Entity.create(plate, Position(3, 1), PressurePlate(False)))
state.add_entity(Entity.create(goal, Position(1, 3), Goal()))

engine = default_engine([rule_defeat_without_player(), rule_player_reaches_goal()])
game = Game(state, engine, build_default_controllers())

result = game.step(Move(player, Position(2, 1)))   # walk east, pushing the crate
print(render(game.state, width=5, height=5))
print("plate active:", state.get_component(plate, PressurePlate).active)  # True
print("outcome:", result.outcome)                  # None (game continues)
```

Pushing the crate onto the plate flips it active **as a reaction** to the
relocation — no special "push onto plate" rule is needed.

A complete runnable version lives in [`examples/sokoban.py`](examples/sokoban.py):

```shell
uv run python -m examples.sokoban
```

## Architecture

The simulation is authoritative; every other system feeds it inputs or derives
outputs from it. One player-facing `game.step(request)` advances a full **turn**,
which may contain several actor **activations**, each of which commits one or more
atomic **transactions** and processes their **reactions**:

```
Turn
└── Activation          one scheduler-granted opportunity for an actor to act
    └── Transaction     an atomic collection of canonical changes
        └── Reaction    observes a committed transaction, may request more
```

Responsibilities:

| Stage | Question it answers |
|-------|---------------------|
| Scheduler | Who acts, and when? |
| Controller | What does this actor attempt? |
| Resolver | What does that attempted behavior mean? (→ a transaction or a rejection) |
| Validator | Is the complete transaction internally valid? (engine invariants) |
| Committer | Apply the transaction; summarize affected state as a `StateDelta`. |
| Outcome rules | Did the transaction end the game? |
| Reaction rules | What immediate consequences follow? (→ more requests) |

Resolution is **single-owner** (one authoritative resolver per request type) and
explicit; reactions are **many-to-one** and extensible. Nothing is mutated during
resolution — resolvers build against a projected copy and either return a
complete transaction or a rejection.

## Package layout

The engine is a layered DAG (`model ← ops ← runtime ← io`); rendering and example
levels are separate:

```
src/gridlab/
  simulate/
    model/    ids, geometry, component(s), entity, state   # authoritative state
    ops/      request, change, transaction, apply, projected,
              resolution, resolvers, validate, commit, delta
    runtime/  outcome, reactions, activation, turn          # driving a turn
    io/       registries, serialize                         # snapshots
  render/     ascii.py                                      # debug renderer
examples/     sokoban.py                                    # runnable demo
```

Both `gridlab.simulate` and `gridlab.render` are re-exported at the top level, so
the common surface is a flat `from gridlab import ...`.

## Core concepts

**Entities & components.** An entity is a stable `EntityId` plus a set of
data-only components (one per type). Components describe capabilities and state;
mechanics interpret them. Components must be serializable data — no callbacks or
live references.

```python
Entity.create(EntityId("crate"), Position(3, 3), Solid(), Pushable())
```

**World state** (turn number, move budgets, puzzle phase) lives on a distinguished
`WORLD` entity, so game-wide values use the same component and transaction model.

**Reactions** recompute from current truth rather than enumerating causes:

```python
# A pressure plate reacts to occupancy changes, however they happened —
# walk, push, teleport, swap, create, or destroy.
def react_pressure_plates(state, transaction, delta):
    for position in delta.changed_positions:
        for plate in pressure_plates_at(state, position):
            ...
```

**Determinism.** Given the same initial snapshot, inputs, scheduler, controllers,
and RNG state, the simulation produces identical transactions, deltas, outcomes,
and final state. Iteration and reaction order are stable; randomness draws only
from the simulation-owned `RngState`.

## Built-in mechanics

Movement (with recursive pushing and door entry), teleportation, swapping,
pressure plates, doors & keys, hazards, combat (health/damage/attack), goal &
failure detection, plus three enemy/link styles: a scheduled patrol enemy, a
scheduled mirror enemy (inspects turn history), and an immediate mirror object
(reacts within the same activation).

Key components include `Solid`, `Pushable`, `CanPush`, `Health`, `Hazard`,
`Key`, `Door`, `Inventory`, `PressurePlate`, `Goal`, `Mirror`, `Patrol`, and
`Actor`. `CanPush` and `Pushable` are orthogonal: a chain-pushing crate carries
both, while a `Pushable`-only crate is a heavy anchor that stops a push chain.

## Serialization

Authoritative state is data-only and snapshots without executing game logic.
Snapshots use stable type ids (not module paths), so refactors don't invalidate
saved games; derived structures like the spatial index are rebuilt on load.

```python
from gridlab import snapshot_json, restore_json

blob = snapshot_json(game.state)
restored = restore_json(blob)   # spatial index rebuilt, references validated
```

The engine guarantees deterministic continuation: snapshot → run inputs →
restore → run the same inputs → identical transactions, deltas, and final state.

## Testing

```shell
uv run pytest            # unit + property-based (Hypothesis) tests
```

The suite covers resolution, deltas, reaction composition, rejections, outcomes,
turn scheduling, and serialization round-trips, plus property tests for the
spatial invariant, replay determinism, and serialization round-tripping.
