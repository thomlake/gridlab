# Gridlab

*Causal inference in text-based grid games*

Gridlab is a deterministic, turn-based, tile-based environment for training and
evaluating language-model agents on tasks that require **inferring hidden causal
mechanics from observation** — forming hypotheses, testing them with actions,
updating on evidence, and generalizing across maps.

It is inspired by games like Sokoban but is not centered on any single
mechanic. Games are assembled from small Python **mechanic** objects (push,
hazards, switches, patrols, mirrors, locked doors, …) over a compact kernel that
owns only universal state and conflict semantics. Adding a mechanic does not
touch the kernel.

## Install

Uses [`uv`](https://docs.astral.sh/uv/). Requires Python ≥ 3.12.

```shell
uv sync
uv run pytest        # 73 tests
uv run python examples/demo.py
uv run python examples/demo_yaml.py   # the same level, loaded from YAML
```

## Quickstart

```python
from gridlab.engine import Game
from gridlab.entity import Entity, Solid
from gridlab.goals import ReachExitGoal
from gridlab.mechanics.push import CanPush, Pushable, PushMechanic
from gridlab.observer import Observer
from gridlab.render import render_ascii
from gridlab.types import Action, Position
from gridlab.world import WorldState, make_terrain

player = Entity(1, Position(0, 0), {Solid: Solid(), CanPush: CanPush(frozenset({"normal"}))})
block = Entity(2, Position(1, 0), {Solid: Solid(), Pushable: Pushable()})

world = WorldState(
    width=5, height=1,
    terrain=make_terrain(5, 1),
    entities={1: player, 2: block},
    player_id=1,
)

game = Game(
    world,
    mechanics=[PushMechanic()],
    goal=ReachExitGoal(Position(4, 0)),
)
observer = Observer()   # a standalone view over game.state, not owned by Game

result = game.step(Action.MOVE_EAST)   # pushes the block one tile east
print(render_ascii(observer.observe(game.state)))
print(result.reward, result.terminated, result.success)
```

`examples/demo.py` is a fuller hand-authored level combining push, keys/doors,
a hazard, and a patrol, rendered turn by turn.

## Authoring levels in YAML

Building `Entity`/`WorldState` objects by hand is fine for tests, but levels are
easier to author as an ASCII grid. `gridlab.config.load_game` turns a YAML file
into a ready-to-run game plus the observer its level defines:

```python
from gridlab.config import load_game
loaded = load_game("examples/demo.yaml")
game, observer = loaded.game, loaded.observer
```

```yaml
size: [6, 3]
recipes:                        # override the built-in recipes as needed
  door: {components: {Door: {key_type: red}}}
grid: |
  @b.D.E                        # @ player  b block  D door  x spikes  P patrol
  k.....                        # # wall  . floor  E exit marker  k key
  ..x.P.
mechanics: [PushMechanic, KeyDoorMechanic, HazardMechanic, PatrolMechanic]
goal:
  CompositeGoal:
    - {ReachExitGoal: {exit: exit}}
    - {PlayerDeathFail: {}}
observer:
  component_fields: {Health: [current], Door: [open], Keyring: [counts]}
```

A **legend** maps grid symbols to **recipes** (named entity templates, with
sensible defaults); positionless, co-located, or cross-referencing entities go
in an explicit `entities:` list. The format is the `LevelConfig` dataclass, so
its fields *are* the schema — unknown keys fail loud. Symbols are drawn by entity
**kind** via a pluggable render `Theme` (`DEFAULT_THEME` matches the default
legend). See [`USER_GUIDE.md` §8](USER_GUIDE.md#8-load-a-level-from-yaml) for the
full format.

## Documentation

| Doc | For |
| --- | --- |
| [`USER_GUIDE.md`](USER_GUIDE.md) | Building levels and writing new mechanics — the practical guide. |
| [`docs/ENGINE.md`](docs/ENGINE.md) | Architecture: the wave/turn pipeline, resolver, determinism, module map. |
| [`docs/DESIGN.md`](docs/DESIGN.md) | The design specification (reflects the implementation). |

## Shape of the system

* One primitive action per `step`: `MOVE_{NORTH,SOUTH,EAST,WEST}`, `INTERACT`, `WAIT`.
* Every attempted action — player, enemy, or reactive follow-up — becomes an
  `ActionRequest`, is expanded into an atomic `ActionProposal`, and resolved
  against one snapshot. All parts of a proposal succeed or fail together.
* A turn runs the external action, then a small bounded number of autonomous
  "world waves," then end-of-turn effects; goals are evaluated at every stable
  boundary.
* **Occupancy is one symmetric rule**: a move is blocked only when the mover and
  the obstacle are *both* solid. Non-solid things (spikes, keys, plates,
  projectiles) never block; conditional barriers are solid entities that a
  mechanic can neutralize.
* Deterministic: same initial state + seed + actions ⇒ identical trace.
