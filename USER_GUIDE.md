# Gridlab User Guide

Practical guide for two audiences: **level builders** (assemble a game from
existing pieces) and **mechanic developers** (add new behavior). For the
architecture behind it, see [`docs/ENGINE.md`](docs/ENGINE.md).

---

## 1. The pieces, in one screen

* **`Entity`** — a thing with an id, an optional `Position`, and a dict of typed
  **components**. `entity.get(T)`, `entity.maybe(T)`, `entity.has(T)`, `entity.set(component)`.
* **Component** — a plain dataclass holding data (e.g. `Solid`, `Health`,
  `Pushable`, `Door`). Behavior lives in mechanics, not components. `Kind(name)`
  is a special one: a descriptive type label (`"door"`, `"patrol"`) the kernel
  ignores but the loader and renderer use to pick recipes and glyphs.
* **`WorldState`** — the grid: `width`, `height`, `terrain`, `entities`,
  `globals`, `player_id`, `turn`. Owns derived spatial indices.
* **`Mechanic`** — an object with up to four hooks that implement game rules.
* **`Goal`** — decides reward / success / failure / termination each turn.
* **`Observer`** — turns privileged state into what the agent is allowed to see.
* **`Game`** — wires it together and runs `step(action)`.

The kernel enforces exactly one spatial rule: **at most one *enabled* `Solid`
per tile**. Everything else is a mechanic.

---

## 2. Build a level

```python
from gridlab.entity import Entity, Solid, Health
from gridlab.types import Position
from gridlab.world import WorldState, make_terrain

# Terrain is row-major FLOOR with WALL at the given positions. Terrain is
# immutable — anything that should open/close later is a Solid *entity*, not a wall.
terrain = make_terrain(width=6, height=3, walls=[Position(2, 0)])

player = Entity(1, Position(0, 0), {Solid: Solid(), Health: Health(3, 3)})
rock   = Entity(2, Position(1, 0), {Solid: Solid()})

world = WorldState(
    width=6, height=3,
    terrain=terrain,
    entities={1: player, 2: rock},
    player_id=1,
)
```

Rules of thumb:

* Give an entity `Solid()` if it should occupy its tile exclusively (player,
  blocks, enemies, closed doors, walls-you-can-open). Leave it off for keys,
  spikes, pressure plates, exits, and "ghosts."
* Entity ids are stable and used for deterministic tie-breaking — lower id wins
  ties. The player is just `player_id`.
* An entity with `position=None` is a *logical* entity (e.g. a switch-group
  controller); it is skipped by the spatial indices.

For authoring levels as an ASCII grid instead of by hand, see §8.

---

## 3. Run it

```python
from gridlab.engine import Game
from gridlab.goals import ReachExitGoal
from gridlab.observer import Observer
from gridlab.types import Action

game = Game(
    world,
    mechanics=[...],                       # order matters (§6, §7)
    goal=ReachExitGoal(Position(5, 0)),
    seed=0,                                # determinism
    max_world_waves=2,                     # autonomous waves per turn
)

result = game.step(Action.MOVE_EAST)
# result: reward, terminated, success, info
obs = Observer().observe(game.state)     # observation is a separate concern (§5)
```

The action space is exactly: `MOVE_NORTH`, `MOVE_SOUTH`, `MOVE_EAST`,
`MOVE_WEST`, `INTERACT` (acts on the actor's own tile), `WAIT`.

`Game` also tracks `external_action_count`, `invalid_external_action_count`,
`cumulative_reward`, `success`, and keeps a per-turn trace in `game.contexts`.

---

## 4. Goals

A goal is a small object with `evaluate(world, changes, context) -> GoalResult`.
Built-ins (in `gridlab.goals`):

| Goal | Fires |
| --- | --- |
| `ReachExitGoal(exit_position, reward=1.0)` | terminal success when the player is on the tile |
| `EntityAtGoal(entity_id, target, reward=1.0)` | terminal success when a given entity reaches a tile |
| `PlayerDeathFail(penalty=-1.0)` | terminal failure when player `Health` is depleted |
| `CompositeGoal([...])` | rewards sum; first sub-goal (in order) that terminates decides success |

The common "reach the exit, but lose on death" goal:

```python
from gridlab.goals import CompositeGoal, PlayerDeathFail, ReachExitGoal
goal = CompositeGoal([ReachExitGoal(Position(5, 0)), PlayerDeathFail()])
```

Goals are evaluated at **every stable boundary** (after each wave and after
end-of-turn effects), so emit reward only on transitions/terminals — don't emit
a per-step drip from a goal, or it will be counted several times per turn.

---

## 5. What the agent sees

The `Observer` is the boundary that keeps hidden mechanics hidden. Its policy is
explicit data — name exactly which component fields are exposed; anything not
listed is invisible (the agent can't even tell the entity has that component).

The observer is a standalone `state → Observation` view: it is **not** owned by
the `Game`. You apply it to the current world state whenever you want to observe
(`load_game` hands you the level's observer alongside the game — see §8):

```python
from gridlab.mechanics.keydoor import Door
observer = Observer(
    component_fields={Solid: ("enabled",), Door: ("open",)},  # Door.key_type stays hidden
    expose_globals=(),          # which world.globals keys to reveal
    local_radius=None,          # None = full grid; int = square window around player
)
game.step(action)
obs = observer.observe(game.state)   # observe the current state, any time
```

Render with pure functions in `gridlab.render`:

```python
from gridlab.render import render_ascii, render_text
print(render_ascii(obs))   # '@'=player, 'o'=other, '#'=wall (DEFAULT_THEME)
print(render_text(obs))
```

**Themes.** A `Theme` is a reusable palette that picks a `Glyph` by an entity's
*kind* (its `Kind` component, surfaced on the observation as `entity.kind`) and
by terrain kind — so "all doors are `D`" needs no ids. **Appearance is a function
of kind:** if two things should look different they are different kinds (e.g.
`red_door` vs `blue_door`), which is honest because kind is the agent's *visible*
identity. Resolution per entity: `theme.kinds[kind]` → `player_glyph` (kind-less
player) → `default_glyph`. The `DEFAULT_THEME` is pure ASCII and matches the
loader's default legend (§8).

A theme is **independent of any level** — a level file describes gameplay only,
and you choose a theme at render time, so one level restyles across many themes:

```python
from gridlab.render import render_ascii, Theme, Glyph
from gridlab.themes import load_theme

print(render_ascii(obs))                              # DEFAULT_THEME (ascii)
print(render_ascii(obs, theme=load_theme("emoji")))   # a shipped preset
```

A `Glyph` is `{char, color?, background?, bold?}`. Styling only takes effect with
`color=True`, which wraps each cell in ANSI codes; the default `color=False`
emits plain chars. Colors are named (the 8 ANSI colors + `bright_*`); an unknown
name fails immediately.

```python
theme = Theme(kinds={"door": Glyph("D", color="red", bold=True)})
print(render_ascii(obs, theme=theme, color=True))
```

Themes load from a built-in name (`ascii`, `emoji`) or a YAML file path via
`load_theme(...)`. A theme file has `kinds:`/`terrain:` (plus optional
`player:`/`default:`), each value a bare char or a `{char, color, ...}` mapping:

```yaml
# themes/emoji.yaml
kinds:
  door: {char: "🚪", color: red}
  key: "🔑"
terrain:
  wall: "⬛"
```

**State variants.** A kind's glyph can branch on the entity's observed component
state via a `states:` list — an open door or a pressed switch drawn differently.
The top-level glyph is the default; the first matching rule wins and is a
**partial override** (it only changes the fields it names, inheriting the rest):

```yaml
kinds:
  door:
    char: "+"                          # default (closed)
    color: yellow
    states:
      - when: {Door: {open: true}}     # first match wins
        char: "'"                      # inherits color: yellow
  switch:
    char: "_"
    states:
      - when: {Switch: {active: true}}
        char: "*"
        color: green
```

Because rendering is a function of the *observation*, a rule can only branch on
fields the observer exposes (`component_fields`, §5). If a field is hidden, its
rule never matches and the default glyph stands — the agent-facing render won't
reveal state the agent can't see.

Rendering never affects the simulation.

---

## 6. Built-in mechanics reference

Add the mechanic instance to the `mechanics=[...]` list **and** the required
components to your entities. List order is the deterministic execution order
(and matters where noted).

| Mechanic | Components | Behavior / gotchas |
| --- | --- | --- |
| `PushMechanic()` | pusher: `CanPush(allowed_classes)`, block: `Pushable(push_class)`, `Solid` | Push is atomic: if the block can't move, nobody moves. Classes must match. Single block (no chains). |
| `HazardMechanic()` | `Hazard(damage, enabled=True)` (non-solid); victims need `Health` | Damages on *entering* (react) and for *remaining* at end-of-turn — but not twice on the entry turn. |
| `KeyDoorMechanic()` | `Key(key_type)` (non-solid), holder: `Keyring(counts)`, door: `Door(key_type, open=False, consume_key=True)` + `Solid` | Keys collected on step. A matching key unlocks + steps through in one atomic move. `key_type=None` = opens freely. |
| `SwitchMechanic()` | `Switch(activation, targets, active=False, behavior="set")` | `activation`: `"step"` / `"weight"` / `"interact"`. `behavior`: `"set"` (latch) / `"toggle"`. Targets applied on transition. |
| `SwitchGroupMechanic()` | `AllActiveGroup(members, targets)` or `OrderedSwitchGroup(sequence, targets, reset_on_error=True)` | **List after `SwitchMechanic`** so groups read updated members. |
| `PatrolMechanic()` | `Patrol(direction, reverse_on_failure=True, retry_after_reverse=True)`, optional `Schedule(period, phase)`, `Solid` | Moves once/turn (on-phase). On block: reverses + one fallback move. |
| `MirrorMechanic()` | `Mirror(axis, same_direction=False)`, `Solid` | Mirrors the player's committed displacement across `axis` (or copies it). Moves in a later world wave. |

A `SwitchTarget` operates on any component field, so it composes without special
cases — opening a door is two targets:

```python
from gridlab.mechanics.switch import Switch, SwitchTarget
targets = (
    SwitchTarget(door_id, Door, "open", value_when_active=True, value_when_inactive=False),
    SwitchTarget(door_id, Solid, "enabled", value_when_active=False, value_when_inactive=True),
)
plate = Entity(9, Position(2, 0), {Switch: Switch("weight", targets=targets)})
```

---

## 7. Write a new mechanic

Subclass `Mechanic` and override any of four **optional** hooks (all no-ops by
default). All arguments are keyword-only.

```python
from gridlab.mechanic import Mechanic

class MyMechanic(Mechanic):
    def begin_world_update(self, *, view, context, requests): ...
    def expand(self, *, view, context, request, proposal): ...
    def react(self, *, world, context, outcomes, changes, requests): ...
    def end_turn(self, *, world, context, changes): ...
```

**Which hook?**

| Hook | When | Use for |
| --- | --- | --- |
| `begin_world_update` | once per turn, after the external action | queue autonomous requests (patrols, conveyors) into `requests` |
| `expand` | building each proposal, before resolution | shape the atomic action: add movements (push), add proposal-bound effects, add `occupancy_overrides` |
| `react` | after a wave commits | respond to `outcomes`/`changes`: mutate uncontested state via `changes`, or queue follow-up `requests` |
| `end_turn` | after all world waves | effects defined over the whole turn (remain-on-hazard damage, timers) |

**`view` vs `world`.** `expand`/`begin_world_update` get a read-only `WorldView`
(observe only). `react`/`end_turn` get the mutable `WorldState` — but mutate it
through the `changes` helpers so the change is recorded.

**The proposal-bound vs reactive decision** (the most important rule):

> *Must this change happen only if this exact proposal succeeds?* → proposal-bound
> **effect** (added in `expand`, applied on commit).
>
> *Is this change a response to an outcome or a committed change?* → **reaction**
> (in `react`).
>
> Within a reaction: mutate directly if uncontested (damage, open a door, flip a
> switch); queue a **follow-up request** if it could conflict spatially (move an
> enemy, push something).

**Mutating state** — always via the change set, never by hand:

```python
changes.move(entity, destination)                     # + records a CommittedMovement
changes.set_component_field(entity, Health, "current", hp - 1)
changes.disable_solid(entity)                          # for an override companion
changes.spawn(entity) / changes.remove(entity_id)
changes.record("label", key=value)                    # trace only
```

**Atomic solid-through-solid** (the door recipe) — in `expand`, pair an override
with an effect that disables the blocker:

```python
proposal.occupancy_overrides.add(blocker_id)
proposal.effects.append(MyDisableEffect(blocker_id))   # effect.apply() disables/removes it
```

An `Effect` is any object with `validate(view) -> bool` and
`apply(world, changes) -> None`. If you override occupancy but forget the
disable, the §7.3 assertion crashes on commit — by design.

**Per-turn mechanic state** — if a hook needs to remember something within a
turn (e.g. "already reversed this patrol"), key it on the `context` object,
which is unique per turn:

```python
def _reset_if_new_turn(self, context):
    if context is not self._context:
        self._context, self._state = context, set()
```

**Determinism rules** (see [`docs/ENGINE.md`](docs/ENGINE.md) §Determinism):

* Randomness only via `context.rng`. No module-level `random`, time, or hashing.
* Iterate entities in id order (`sorted(world.entities)` / `view.entities()`).
* Don't rely on dict iteration order for anything state-affecting.

**Finally:** add your components to entities, add the mechanic to the game's
list (order = execution order), and write a focused test. You should not need to
touch the kernel — if you do, that's a signal the rule might belong there
(see the extension guidelines in `docs/ENGINE.md`).

---

## 8. Load a level from YAML

`gridlab.config.load_game(path_or_text)` builds a ready-to-run game from a
YAML level: an ASCII `grid`, a `legend` mapping symbols to **recipes** (named
entity templates), plus `mechanics`, `goal`, and an optional `observer`. It
returns a `LoadedGame(game, observer)` — the observer is separate from the game
(§5), but comes from the level because observation policy is part of the task.
See [`examples/demo.yaml`](examples/demo.yaml) for the demo level in this form.

```python
from gridlab.config import load_game
loaded = load_game("examples/demo.yaml")
game, observer = loaded.game, loaded.observer
```

The format is defined by the `LevelConfig` dataclass (with `RecipeConfig`,
`EntityConfig`, `ObserverConfig`) — its fields *are* the schema, so valid keys
are discoverable and typos fail loud on parse. `load_game` does
YAML → `LevelConfig` → `LoadedGame`; you can also skip YAML and build a level in
Python, then `build_game(config)`:

```python
from gridlab.config import LevelConfig, EntityConfig, build_game
config = LevelConfig(
    grid="@..E",
    entities=[EntityConfig(kind="block", position=[1, 0])],
    goal={"ReachExitGoal": {"exit": "exit"}},
)
game = build_game(config).game
```

```yaml
size: [6, 3]  # optional; inferred from the grid if omitted
recipes:      # override/extend the built-in recipes
  door: {components: {Door: {key_type: red}}}
# @ player, b block, D door, x spikes, P patrol,
# # wall, . floor, E an exit *marker* (no entity)
grid: |
  @b.D.E
  k.....
  ..x.P.
mechanics: [PushMechanic, KeyDoorMechanic, HazardMechanic, PatrolMechanic]
goal:
  CompositeGoal:
    - {ReachExitGoal: {exit: exit}}   # 'exit' = the E marker's position
    - {PlayerDeathFail: {}}
observer:
  component_fields: {Health: [current], Door: [open], Keyring: [counts]}
```

* **Default legend & recipes** cover `player`, `block`, `door`, `key`, `spikes`,
  `patrol`, plus `#` wall / `.` floor and an `E` exit marker. The default legend
  is derived from the same kind→char table as `render.DEFAULT_THEME`, so the
  input symbol and the default rendered glyph line up. Override any recipe under
  `recipes:` (e.g. give the door a `key_type`), or add a symbol under `legend:`.
  Note the `legend:` is *input only* — it decides what entity a grid cell places,
  not how it's drawn; appearance lives entirely in the `Theme` (§5).
* **A cell can't hold two symbols**, so **positionless** entities (logical
  controllers, `position: null`), **co-located** entities (two on one tile), and
  entities that **reference each other** (switch targets/groups) go in an
  explicit `entities:` list. Give them a `name` and reference it wherever an
  entity id is expected:

```yaml
entities:
  - name: plate
    kind: switch
    position: [2, 0]
    components:
      Switch:
        activation: weight
        targets:
          - target: gate
            component: Solid
            field: enabled
            value_when_active: false
            value_when_inactive: true
  - name: gate
    kind: door
    position: [3, 0]
  - name: group
    position: null
    components:
      AllActiveGroup:
        members:
          - plate
```

* **Fail-fast:** an unknown symbol, component, mechanic, or goal, an unresolved
  name reference, or zero/multiple players raises immediately.
* Component builders coerce YAML scalars as needed: enums by name
  (`direction: WEST`), lists → `frozenset` (`CanPush.allowed_classes`), `[x, y]`
  → `Position`, and entity names/ids in switch references.
