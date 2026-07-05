# Gridlab

*Causal inference in text-based grid games*

Gridlab is a deterministic, turn-based, tile-based game environment for training
and evaluating language models on discovering and operationalizing unfamiliar
causal mechanics. It is a single configurable game with a plugin architecture,
not a general engine — see [`docs/INITIAL_DESIGN.md`](docs/INITIAL_DESIGN.md).

This is the **vertical slice**: the full architecture (Phases 1–4 of the design)
proven end-to-end on one scenario — an agent reaching a goal behind a
switch-operated door, guarded by a patrol enemy with a hidden movement period.

## Architecture

```
WorldState  ──ObservationPolicy──▶  Observation  ──Renderer──▶  ASCII | language | structured
 (truth)                             (visible subset)            (presentation)
```

- **`core/`** — deterministic kernel: grid, entities, components, spatial index,
  staged turn loop, events, RNG, canonical state hashing, snapshot/restore.
- **`rules/`** — event/condition/effect rules composed declaratively, dispatched
  in a deterministic order with a transaction-like mutation context and bounded
  cascades.
- **`goals/`** — goal predicates + composition (all-of / any-of), sparse rewards.
- **`observation/`** — full-grid and radius local-field observations; privileged
  component fields (e.g. a patrol's period) are withheld, while the objective
  (a spatial goal's target tiles) is exposed.
- **`render/`** — deterministic ASCII and natural-language renderers; the goal
  tile is marked `*` (and described in language) by default.
- **`trace/`** — public + privileged episode traces, action replay, snapshot
  branching.
- **`config/`** — YAML scenario loader → fully-resolved, serializable
  `GameInstance`.

## Quickstart

```shell
uv sync
uv run python -m gridlab play      # play the bundled scenario interactively
uv run python examples/demo.py     # or drive a scripted solution, rendered each step
uv run pytest                      # run the test suite
```

```python
from gridlab.config.loader import load_bundled_scenario
from gridlab.core.environment import Environment
from gridlab.core.actions import Action, ActionType

env = Environment(load_bundled_scenario("switch_door_patrol"))
result = env.reset(seed=7)
result = env.step(Action.of(ActionType.MOVE_EAST))
print(result.observation.turn, result.reward, result.terminated)
```

Scenarios are authored in YAML (see
[`src/gridlab/scenarios/switch_door_patrol.yaml`](src/gridlab/scenarios/switch_door_patrol.yaml)).

## Command line

`python -m gridlab <command>` exposes the environment for humans:

```shell
uv run python -m gridlab list                    # bundled scenarios (--details for size/turn limit)
uv run python -m gridlab play                     # play switch_door_patrol at the keyboard
uv run python -m gridlab play --scenario path.yaml --seed 7 --detail exhaustive
```

`play` is a turn-by-turn REPL over the real `Environment`. Move with the arrow keys
or `w`/`a`/`s`/`d`, `i` to interact, `z` to wait, `r` to reset, `q` to quit (`?` for
help) — a single keypress, no Enter. Each turn renders the ASCII grid and a
natural-language description, then reports the reward and, on termination,
success/failure with cumulative metrics. Only actions in the scenario's
`enabled_actions` are accepted. (Piping input falls back to one line per command,
so scripted sessions still replay.)

## Determinism

Given the same instance, seed, and action sequence, execution reproduces the
same states, events, rewards, observations, and `sha256` state hashes — verified
across processes and via trace replay in the test suite.
