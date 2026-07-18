# Gridlab Engine Architecture

How the kernel is put together and why. This is the internals companion to
[`DESIGN.md`](DESIGN.md) (the spec) and [`../USER_GUIDE.md`](../USER_GUIDE.md)
(how to build things). Section references like §11 point into `DESIGN.md`.

---

## 1. Philosophy

One idea drives everything: **the kernel understands only universal state and
conflict semantics; all game meaning lives in mechanics.** The kernel knows what
a solid is, how to resolve two things wanting the same tile, and how to run a
turn. It does not know what a door, key, patrol, or switch is.

Consequences that keep the codebase small:

* No rule DSL, event bus, plugin registry, or configurable phase scheduler.
* Mechanics are ordinary objects with up to four hooks; adding one never edits
  the kernel.
* A little duplication is preferred over speculative abstraction.

The central abstraction is the **atomic action proposal**: every attempted
action (player, enemy, or reactive follow-up) is expanded into a complete
`ActionProposal` and resolved through one shared pipeline. The player is special
only in that the first request of a turn comes from outside.

---

## 2. Module map

`src/gridlab/`, layered so imports form a DAG (each layer depends only on the
ones above it):

```
types.py         Position, Direction, Axis, Action, WorldAction (Move/Interact/Wait),
                 FailureReason, id aliases, JsonValue
entity.py        Entity (has/get/maybe/set); core components Solid, Health, Kind
world.py         WorldState, TerrainCell, make_terrain, WorldView (read-only),
                 rebuild_indices + §7.3 SolidOccupancyError
proposals.py     ActionRequest, RequestQueue, Movement, ActionProposal
                 (+ occupancy_overrides), Effect (Protocol), ProposalOutcome
changeset.py     ChangeSet (bound to a world; mutate + record), ComponentChange,
                 CommittedMovement, TraceRecord
context.py       TurnContext (external_action, rng, wave_index, trace), WaveRecord
resolver.py      resolve(view, proposals) -> outcomes
expand.py        default_proposal_for, expand_request
mechanic.py      Mechanic base (four no-op hooks)
goals.py         Goal, GoalResult, ReachExitGoal, EntityAtGoal, PlayerDeathFail, CompositeGoal
engine.py        Game, StepResult, WaveResult; the wave function and turn loop
observer.py      Observer, Observation, ObservedEntity (incl. kind)
render.py        render_ascii, render_text, Glyph, Theme, DEFAULT_THEME
themes.py        load_theme, theme_from_dict — reusable themes, level-independent
config.py        LevelConfig (+ RecipeConfig/EntityConfig/ObserverConfig) — the
                 authoritative, validated level schema; load_game / build_game /
                 load_world; component/mechanic/goal registries, recipes + legend
mechanics/       push, hazard, keydoor, switch, patrol, mirror
```

`config.py` sits at the top of the DAG: it imports the whole kernel plus every
mechanic to populate its name registries, and depends on `render.py` for the
shared kind→glyph table so its default legend matches `DEFAULT_THEME`. Nothing
imports it.

`proposals`, `context`, and `goals` reference higher-level types only under
`TYPE_CHECKING` (string annotations), which is what keeps the layering acyclic
without `from __future__ import annotations`.

---

## 3. Core data types

**State**

* `Entity(id, position, components: dict[type, object])` — identity + optional
  `Position` + typed components. `Solid(enabled)` is the only component the
  kernel interprets; `Health(current, maximum)` is shared by mechanics/goals;
  `Kind(name)` is a descriptive type label the kernel ignores (used only by the
  loader/renderer) and is surfaced directly on observations (§11).
* `WorldState(width, height, terrain, entities, player_id, globals, turn)` plus
  two **derived** indices, `solid_at: {Position: EntityId}` and
  `entities_at: {Position: [EntityId]}`, rebuilt by `rebuild_indices()`.
* `WorldView(state)` — a thin read-only proxy handed to expansion and the
  resolver. No copy: safe because all expansion + resolution finish before any
  commit mutates the state.

**Actions**

* `ActionRequest(actor_id, action: WorldAction, origin, attempt)` — an attempt.
* `WorldAction` = `Move(direction)` | `Interact()` | `Wait()`. The external
  `Action` enum maps to these via `to_world_action`.
* `ActionProposal(id, owner_id, movements, effects, priority, origin, occupancy_overrides)`
  — the complete atomic operation. `Movement(entity_id, source, destination)`.
* `Effect` (Protocol): `validate(view) -> bool`, `apply(world, changes) -> None`.
  Proposal-bound; commits only if the proposal wins.
* `ProposalOutcome(proposal_id, owner_id, succeeded, failure_reason)`.

**Results & recording**

* `ChangeSet` — bound to a world for one mutation batch; its helpers (`move`,
  `set_component_field`, `disable_solid`, `spawn`, `remove`, `record`) mutate
  *and* append a record (`CommittedMovement`, `ComponentChange`, spawned/removed
  ids, `TraceRecord`). It is not an event bus — consumers read the lists after
  the batch. Per-wave change records are retained on the turn's `context.trace`.
* `GoalResult(reward, terminated, success)`.
* `StepResult(reward, terminated, success, info)`.
* `TurnContext(external_action, rng, wave_index, trace)` — threaded through
  every hook; carries the seeded RNG and records a `WaveRecord` per wave.

---

## 4. Execution: turns and waves

### Turn (`Game.step`)

```
1. External-action wave (the one agent action)          -> goal eval
2. Seed once-per-turn autonomous requests (begin_world_update)
3. Up to max_world_waves bounded world waves            -> goal eval each
4. End-of-turn effects (end_turn)                        -> final goal eval
```

Termination at any stable boundary stops the turn immediately, discards queued
follow-up requests, and returns a `StepResult` for the terminating state.
Rewards accumulate across every boundary; `turn` increments only on a
non-terminating end of turn. Observation is not part of the step: apply an
`Observer` to the resulting `game.state` when a view is wanted (§11).

### Wave (`Game._run_wave`) — the single shared pipeline

```
1. view = WorldView(state)
2. proposals = [expand_request(view, req, mechanics, ctx, id=i) for i, req in requests]
3. outcomes  = resolve(view, proposals)
4. commit successful movements, then successful effects
5. rebuild_indices()          # asserts §7.3
6. for mechanic in mechanics:  mechanic.react(...); rebuild_indices()
7. goal_result = goal.evaluate(state, changes, ctx)
8. ctx.record_wave(...)
9. if terminated: clear next_requests
```

Every wave — external, autonomous, reactive, end-of-turn — uses this exact
function. That uniformity is the point: a reactive follow-up move goes through
the same expansion (so it can push, open doors, etc.) as a player move.

---

## 5. Expansion (`expand.py`)

`default_proposal_for` builds the base proposal: a `Move` contributes the
ordinary one-tile movement; `Interact`/`Wait` contribute nothing. Then each
mechanic's `expand` shapes it, **in mechanic-list order**:

```python
proposal = default_proposal_for(view, request, proposal_id)
for mechanic in mechanics:
    mechanic.expand(view=view, context=context, request=request, proposal=proposal)
```

Mechanics add movements (push), proposal-bound effects (door open/consume), or
occupancy overrides. There is one expansion path; there is no separate API for
player vs autonomous actions.

---

## 6. The resolver (`resolver.py`)

Game-agnostic. Two stages, producing one outcome per proposal, committing
nothing.

**Stage 1 — structural validation** (per proposal, independent of others):
effect validation, internal group consistency (no two movers to one tile),
snapshot source match, in-bounds, and — for **solid** movers only — blocking
terrain. Entity occupancy is *not* checked here.

**Stage 2 — occupancy & conflicts** over the structurally-valid set, considering
**solid movers only**:

1. **Swap** — two solids in different proposals moving into each other's source
   tiles: both fail `SWAP_CONFLICT` (checked first so the reason is meaningful
   rather than the `BLOCKED_BY_ENTITY` it would otherwise get).
2. **Same-destination** — solids from ≥2 proposals to one tile: winner by
   highest `priority` then lowest `owner_id`; losers `DESTINATION_CONFLICT`.
3. **Occupancy** — a solid mover into a tile held by a snapshot solid is blocked
   `BLOCKED_BY_ENTITY`, unless that solid vacates within the *same* proposal (a
   push) or is in the proposal's `occupancy_overrides`.

Two properties fall out of this structure:

* **The symmetric occupancy rule** (§11.2): non-solid movers never appear in the
  solid-movers set, so they pass terrain and entities freely; solid movers are
  blocked by solid obstacles unless vacated/overridden.
* **No train-following, order-independent conflicts** (§11.7): conflicts are
  computed over the *fixed* structurally-valid set against the snapshot, so a
  blocker moving in a different proposal still blocks, and the outcome doesn't
  depend on the order conflicts are examined.

---

## 7. Commit, indices, and the §7.3 invariant

`Game._commit` applies, for successful proposals, all movements first and then
all effects — mutating entity fields via the `ChangeSet`, touching no indices.
Then `rebuild_indices()` runs once, recomputing `solid_at`/`entities_at` and
raising `SolidOccupancyError` if two enabled solids share a tile.

Why movements-then-effects with a single trailing rebuild: a door-unlock
proposal moves the actor onto the still-solid door tile *and* disables the
door's solid. Deferring the rebuild until after the whole batch means that
transient overlap is never observed, and the assertion sees the correct
end-state (door disabled → one solid on the tile).

**Indices are derived state.** They are rebuilt after commit, after *each*
reaction, and after end-of-turn effects. Rebuilding between reactions is what
lets one mechanic's reaction (e.g. `KeyDoorMechanic` removing a collected key)
be consistently visible to a later mechanic's reaction (e.g. `HazardMechanic`
scanning the tile) within the same wave. Rebuild-from-scratch is O(n) and,
for these grid sizes, far cheaper than the class of bugs incremental patching
invites.

---

## 8. Reactions and bounded waves

A `react` hook sees the fully committed wave (`outcomes` + `changes`) and may:

* **Directly mutate** uncontested state through `changes` — damage, open a door,
  flip a switch, collect a key, reverse a patrol's facing.
* **Queue a follow-up `ActionRequest`** when the consequence could conflict
  spatially — move an enemy, push something. These run in the next world wave
  through the same pipeline.

World waves are bounded by `max_world_waves` (default 2). Mechanics that carry
per-turn state (patrol single-reversal, hazard entry tracking) key it on the
`context` object, which is fresh each turn — deterministic and self-resetting.

Reactions run in mechanic-list order, and that order is a real, intended part of
the model (e.g. `SwitchMechanic` must precede `SwitchGroupMechanic` so groups
read updated member states).

---

## 9. Goals, reward, termination

`goal.evaluate(world, changes, context) -> GoalResult` runs at every stable
boundary. Rewards from all boundaries in a step accumulate into the
`StepResult.reward`; the first `terminated` result ends the turn and fixes
`success`. Goals should emit reward only on transitions/terminals, since they
are evaluated multiple times per turn. `CompositeGoal` sums sub-rewards and lets
the first terminating sub-goal (in order) decide the verdict.

Efficiency telemetry lives on `Game`: `external_action_count`,
`invalid_external_action_count` (external proposal failed), `cumulative_reward`.
Internal follow-up requests are never counted as external actions.

---

## 10. Determinism

Same initial state + seed + action sequence ⇒ identical requests, proposals,
outcomes, goal evaluations, rewards, and final state. This is enforced by making
all state-affecting order explicit:

* Mechanics run in game-definition order (expand, react).
* Proposal expansion follows mechanic order; proposal ids are assigned by
  enumeration; requests keep insertion order.
* Conflict tie-break is explicit: priority, then owner id.
* Index rebuilds iterate entities in id order (so a conflict reports a stable
  pair), and mechanics iterate entities in id order.
* Goal evaluation happens at fixed boundaries; changes are recorded in
  commit/mutation order.
* The only randomness source is `context.rng` (a seeded `random.Random` owned by
  `Game`, persistent across turns). No module-level randomness, wall-clock time,
  object identity/hashing, or unordered iteration may affect behavior.

`Game.contexts` retains each turn's `TurnContext` (and its per-wave
`WaveRecord`s), giving a full episode trace for debugging and replay
verification (see `tests/test_determinism.py`).

---

## 11. The observation boundary

`Observer.observe(world)` is the only place privileged state becomes
agent-visible, and it is deliberately a *whitelist*: `component_fields` names
exactly which component fields are emitted; an unlisted component is entirely
invisible. The observer is a standalone `state → Observation` function — **not**
owned by `Game` — so the caller applies it to `game.state` whenever a view is
wanted; `load_game`/`build_game` return the level's observer alongside the game
(`LoadedGame`). (`observe` also accepts optional `changes`/`context` params,
reserved for a future perceptible-deltas feature and currently ignored.) This
is how an object stays visible while its causal properties (switch targets, door
key types, patrol periods) remain hidden — the core requirement for the causal
inference tasks. It also controls full-grid vs local (`local_radius`) visibility
and which globals are exposed. An entity's `Kind` is the one exception to the
whitelist: it is visible identity (not a hidden causal property), so it is
surfaced directly as `ObservedEntity.kind` regardless of `component_fields` —
which lets a render `Theme` pick glyphs by type without wiring `Kind` into the
policy. `Observation` is a frozen, serializable snapshot; `render_ascii` /
`render_text` are pure functions over it and never touch the simulation. A
`Theme` is a reusable, level-independent palette mapping kind/terrain → `Glyph`
(`{char, color?, background?, bold?}`); appearance is a pure function of kind, so
a visual distinction is by definition a kind distinction the agent also observes.
A kind's glyph may carry `states` — conditional variants keyed on observed
component fields (open door, pressed switch), so appearance is really
`f(kind, observed-state)`; a rule can only branch on fields the observer exposes.
`render_ascii(..., color=True)` emits ANSI styling; themes load from a name or a
YAML file via `gridlab.themes.load_theme`.

---

## 12. Extending the kernel (rarely)

Add a mechanic by: defining its components, implementing the hooks it needs,
adding it to the game's mechanic list, and writing focused tests. It should not
require touching the turn loop, the resolver, or when goals are evaluated.

A concept belongs in the **kernel** only when it: protects a universal invariant,
requires centralized conflict resolution, is shared by several unrelated
mechanics, is necessary for determinism, or cannot safely live in an external
mechanic. `occupancy_overrides` earned its place by all of these — it is the one
channel through which a mechanic can tell the resolver "this solid doesn't block
me right now," and the §7.3 assertion keeps that channel honest. When in doubt,
prefer a simpler, more symmetric rule in the kernel over a special case in a
mechanic — the occupancy model is the worked example.

---

## 13. Non-goals

No real-time execution, continuous physics, networked or simultaneous play, rule
DSL, generic event dispatch, dynamic plugin discovery, configurable phase
scheduler, general inventory/effect framework, full ECS, or built-in
hypothesis-tracking / RL infrastructure. The system is reusable and externally
extensible, but it is not a general-purpose game engine.
