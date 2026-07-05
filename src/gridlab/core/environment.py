"""The simulation kernel and turn loop (design §6, §9, §10).

The kernel stores state, validates and resolves the primitive player action,
runs the staged turn (player action -> consequences -> autonomous actors ->
consequences -> timers -> goals -> observation), records events, and evaluates
termination. It knows nothing about specific mechanics; those live in rules.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..config.schema import GameInstance, InteractPolicy
from ..goals.base import Goal, build_goal
from ..goals.predicates import goal_target_positions
from ..observation.observation import Observation
from ..observation.policy import ObservationPolicy
from ..rules.base import RuleContext
from ..rules.engine import RuleEngine
from ..rules.mutation import Mutator
from .actions import Action, ActionType
from .components import Direction
from .entities import Entity, SpatialIndex
from .errors import GridlabError
from .events import Event, EventBus, EventType, Stage
from .geometry import CardinalDirection, Position
from .hashing import hash_state
from .metrics import EpisodeMetrics, StepMetrics
from .registry import Registry, default_registry
from .resolution import MoveIntent, resolve_intents
from .rng import RngHub
from .state import EpisodeStatus, GlobalState, RNGState, WorldState


class StepResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    observation: Observation
    reward: float
    terminated: bool
    truncated: bool
    events: tuple[Event, ...]
    metrics: StepMetrics
    state_hash: str


class WorldSnapshot(BaseModel):
    """A restorable point-in-time capture (design §6, §19.1)."""

    world: WorldState
    metrics: EpisodeMetrics


class Environment:
    def __init__(
        self, instance: GameInstance | None = None, *, registry: Registry | None = None
    ) -> None:
        self.instance = instance
        self.registry = registry or default_registry()
        self.world: WorldState | None = None
        self.metrics = EpisodeMetrics()
        self._rng: RngHub | None = None
        self._engine: RuleEngine | None = None
        self._policy: ObservationPolicy | None = None
        self._goal: Goal | None = None
        self._goal_positions: tuple[Position, ...] = ()

    # -- lifecycle --

    def reset(
        self, *, seed: int | None = None, instance: GameInstance | None = None
    ) -> StepResult:
        if instance is not None:
            self.instance = instance
        if self.instance is None:
            raise GridlabError("reset requires a GameInstance")
        inst = self.instance
        effective_seed = seed if seed is not None else inst.seed

        self.world = WorldState(
            grid=inst.grid,
            entities={e.id: e.model_copy(deep=True) for e in inst.entities},
            globals=GlobalState(),
            turn=0,
            rng_state=RNGState(seed=effective_seed),
            status=EpisodeStatus.RUNNING,
        )
        # Validate the initial occupancy invariant.
        SpatialIndex.build(self.world.entities.values(), validate=True)

        self._rng = RngHub(effective_seed)
        self._engine = RuleEngine(list(inst.rules), self.registry)
        self._policy = ObservationPolicy(inst.observation)
        self._goal = build_goal(inst.goal, self.registry)
        self._goal_positions = goal_target_positions(self._goal)
        self.metrics = EpisodeMetrics()

        observation = self._observe(events=())
        return StepResult(
            observation=observation,
            reward=0.0,
            terminated=False,
            truncated=False,
            events=(),
            metrics=StepMetrics(),
            state_hash=hash_state(self.world),
        )

    # -- observation --

    def observe(self, observer_id: int | None = None, mode: str = "default") -> Observation:
        return self._observe(events=(), observer_id=observer_id)

    def _observe(self, *, events, observer_id: int | None = None) -> Observation:
        assert self.world is not None and self._policy is not None and self.instance is not None
        return self._policy.observe(
            self.world,
            observer_id=observer_id,
            events=events,
            available_actions=self.instance.enabled_actions,
            goal_positions=self._goal_positions,
        )

    # -- snapshot / restore --

    def snapshot(self) -> WorldSnapshot:
        assert self.world is not None and self._rng is not None
        self.world.rng_state = self._rng.capture()
        return WorldSnapshot(world=self.world.deep_copy(), metrics=self.metrics.model_copy(deep=True))

    def restore(self, snapshot: WorldSnapshot) -> None:
        self.world = snapshot.world.deep_copy()
        self.metrics = snapshot.metrics.model_copy(deep=True)
        self._rng = RngHub.restore(self.world.rng_state)

    # -- step --

    def step(self, action: Action) -> StepResult:
        assert self.world is not None and self.instance is not None
        assert self._engine is not None and self._rng is not None and self._goal is not None
        if self.world.status is not EpisodeStatus.RUNNING:
            raise GridlabError("cannot step a finished episode")

        world = self.world
        inst = self.instance
        before = world.deep_copy()
        step_metrics = StepMetrics(wait=action.type is ActionType.WAIT)

        # Stage 1: begin turn.
        world.turn += 1
        bus = EventBus(world.turn)
        mutator = Mutator(world, bus, self._rng)
        player = world.first_with_tag(inst.player_tag)
        bus.emit(
            Stage.BEGIN_TURN,
            EventType.ACTION_ATTEMPTED,
            source_id=player.id if player else None,
            data={"action": action.type.value},
        )
        self._engine.run_stage(world, bus, self._rng, mutator, Stage.BEGIN_TURN)

        # Stage 2 & 3: validate and resolve the player action.
        valid = self._resolve_player_action(world, bus, mutator, action, player, step_metrics)

        # Stage 4: immediate consequences of the player action.
        mutator.stage = Stage.IMMEDIATE_CONSEQUENCES
        self._engine.run_event_cascade(world, bus, self._rng, mutator)

        # Stages 5-8: autonomous actors.
        self._run_autonomous(world, bus, mutator)

        # Stage 9: advance timers.
        mutator.stage = Stage.ADVANCE_TIMERS
        self._engine.run_stage(world, bus, self._rng, mutator, Stage.ADVANCE_TIMERS)
        self._engine.run_event_cascade(world, bus, self._rng, mutator)

        # Stage 10: goals, rewards, termination.
        reward, terminated, truncated = self._evaluate_termination(
            world, bus, mutator, before
        )

        # Stage 11: observation.
        step_metrics.rules_fired = 0
        step_metrics.events_emitted = len(bus.events)
        observation = self._observe(events=bus.events, observer_id=player.id if player else None)
        self.metrics.accumulate(step_metrics, reward)
        if terminated:
            self.metrics.success = mutator.success is True

        return StepResult(
            observation=observation,
            reward=reward,
            terminated=terminated,
            truncated=truncated,
            events=tuple(bus.events),
            metrics=step_metrics,
            state_hash=hash_state(world),
        )

    # -- player action --

    def _resolve_player_action(
        self, world, bus, mutator, action, player, step_metrics
    ) -> bool:
        inst = self.instance
        if action.type not in inst.enabled_actions:
            self._reject(bus, player, "action_disabled", step_metrics)
            return False
        if action.type is ActionType.WAIT:
            return True
        if action.type is ActionType.INTERACT:
            return self._resolve_interact(world, bus, mutator, player, step_metrics)
        # Movement.
        if player is None or player.position is None:
            self._reject(bus, player, "no_player", step_metrics)
            return False
        direction = action.type.direction
        target = player.position.step(direction)
        reason = self._move_blocked_reason(world, target, player.id)
        if reason is not None:
            self._reject(bus, player, reason, step_metrics, position=target)
            return False
        mutator.stage = Stage.RESOLVE_PLAYER_ACTION
        mutator.move_entity(player.id, target)
        if isinstance(player.get("Direction"), Direction):
            mutator.set_component_field(player.id, "Direction", "value", direction)
        mutator.flush()
        return True

    def _resolve_interact(self, world, bus, mutator, player, step_metrics) -> bool:
        if player is None or player.position is None:
            self._reject(bus, player, "no_player", step_metrics)
            return False
        candidate = self._interact_candidate(world, player)
        if candidate is None:
            self._reject(bus, player, "nothing_to_interact", step_metrics)
            return False
        step_metrics.interaction = True
        mutator.stage = Stage.RESOLVE_PLAYER_ACTION
        mutator.emit_event(
            EventType.INTERACTION,
            source_id=player.id,
            target_id=candidate.id,
            position=candidate.position,
        )
        mutator.flush()
        return True

    def _interact_candidate(self, world, player) -> Entity | None:
        policy = self.instance.interact_policy
        positions: list[Position] = []
        facing = player.get("Direction")
        facing_pos = (
            player.position.step(facing.value)
            if isinstance(facing, Direction)
            else None
        )
        if policy in (InteractPolicy.CURRENT, InteractPolicy.CURRENT_THEN_FACING):
            positions.append(player.position)
        if facing_pos is not None and policy in (
            InteractPolicy.FACING,
            InteractPolicy.CURRENT_THEN_FACING,
        ):
            positions.append(facing_pos)
        if policy is InteractPolicy.FACING_THEN_CURRENT:
            if facing_pos is not None:
                positions.append(facing_pos)
            positions.append(player.position)
        for position in positions:
            for entity in world.entities_sorted():
                if entity.id == player.id or entity.position != position:
                    continue
                interactable = entity.get("Interactable")
                if interactable is not None and getattr(interactable, "enabled", False):
                    return entity
        return None

    def _move_blocked_reason(self, world, target: Position, mover_id: int) -> str | None:
        if not world.grid.in_bounds(target):
            return "out_of_bounds"
        if world.grid.cell_at(target).blocks_movement:
            return "terrain"
        index = SpatialIndex.build(world.entities.values())
        occupant = index.solid_at(target)
        if occupant is not None and occupant != mover_id:
            return "blocked_by_solid"
        return None

    def _reject(self, bus, entity, reason: str, step_metrics, position=None) -> None:
        step_metrics.invalid_action = True
        bus.emit(
            Stage.VALIDATE_PLAYER_ACTION,
            EventType.ACTION_REJECTED,
            source_id=entity.id if entity else None,
            position=position,
            data={"reason": reason},
        )

    # -- autonomous actors --

    def _run_autonomous(self, world, bus, mutator) -> None:
        # Stage 5: collect intents against the pre-update snapshot.
        mutator.stage = Stage.COLLECT_AUTONOMOUS_INTENTS
        mutator.intents = []
        self._engine.run_stage(
            world, bus, self._rng, mutator, Stage.COLLECT_AUTONOMOUS_INTENTS
        )
        intents = list(mutator.intents)

        # Terrain / bounds pre-filter.
        candidates: list[MoveIntent] = []
        blocked: list[MoveIntent] = []
        for intent in intents:
            if not world.grid.in_bounds(intent.destination) or world.grid.cell_at(
                intent.destination
            ).blocks_movement:
                blocked.append(intent)
            else:
                candidates.append(intent)

        # Stage 6: resolve conflicts among the remaining candidates.
        resolution = resolve_intents(world, candidates, self.instance.conflict_policy)
        blocked.extend(resolution.blocked)

        # Stage 7: commit. Emit movement_blocked first so reversal rules can react.
        mutator.stage = Stage.RESOLVE_AUTONOMOUS_CONFLICTS
        for intent in sorted(blocked, key=lambda i: i.actor_id):
            bus.emit(
                Stage.RESOLVE_AUTONOMOUS_CONFLICTS,
                EventType.MOVEMENT_BLOCKED,
                source_id=intent.actor_id,
                position=intent.destination,
            )
        mutator.stage = Stage.COMMIT_AUTONOMOUS
        for intent in resolution.committed:
            mutator.move_entity(intent.actor_id, intent.destination)
        mutator.flush()

        # Stage 8: resulting consequences (entry triggers, reversals).
        mutator.stage = Stage.RESULTING_CONSEQUENCES
        self._engine.run_event_cascade(world, bus, self._rng, mutator)

    # -- termination --

    def _evaluate_termination(self, world, bus, mutator, before):
        inst = self.instance
        reward = mutator.reward - inst.reward.step_cost
        terminated = mutator.terminated
        success = mutator.success

        result = self._goal.evaluate(before, world, bus.events)
        if not terminated:
            if result.completed:
                terminated, success = True, True
            elif result.failed:
                terminated, success = True, False

        if result.completed:
            bus.emit(Stage.EVALUATE_GOALS, EventType.GOAL_COMPLETED)
        elif result.progress > 0:
            bus.emit(
                Stage.EVALUATE_GOALS,
                EventType.GOAL_PROGRESSED,
                data={"progress": result.progress},
            )

        if terminated:
            if success:
                reward += inst.reward.success_reward
            else:
                reward += inst.reward.failure_penalty
            world.status = EpisodeStatus.TERMINATED
            mutator.success = bool(success)
            bus.emit(
                Stage.EVALUATE_GOALS,
                EventType.EPISODE_TERMINATED,
                data={"success": bool(success)},
            )
            return reward, True, False

        truncated = world.turn >= inst.turn_limit
        if truncated:
            world.status = EpisodeStatus.TRUNCATED
            bus.emit(
                Stage.EVALUATE_GOALS,
                EventType.EPISODE_TERMINATED,
                data={"success": False, "truncated": True},
            )
        return reward, False, truncated
