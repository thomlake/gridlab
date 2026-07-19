"""Turns, controllers, scheduling, and the top-level `Game`.

A turn is a player-facing unit made of scheduled activations. The scheduler
decides who acts; controllers decide what each actor attempts; `TurnContext`
records what has happened so later actors (e.g. a scheduled mirror enemy) can
inspect earlier history (design Part VIII).
"""

from dataclasses import dataclass, field
from typing import Callable

from gridlab.simulate.runtime.activation import ActivationResult, Engine, run_activation
from gridlab.simulate.model.components import Actor, TurnNumber
from gridlab.simulate.ops.change import SetComponent
from gridlab.simulate.model.geometry import reflect
from gridlab.simulate.model.ids import WORLD, EntityId
from gridlab.simulate.runtime.outcome import Outcome
from gridlab.simulate.ops.request import Move, Request, Wait
from gridlab.simulate.model.state import State, StateView
from gridlab.simulate.ops.transaction import Cause, Transaction

# The player supplies a fully-formed request describing their chosen action.
PlayerInput = Request

# A controller turns an actor's situation into the request it attempts.
Controller = Callable[[EntityId, StateView, "TurnContext"], Request]


@dataclass
class ActorActivation:
    """One actor's request and its result within a turn."""

    actor: EntityId
    request: Request
    result: ActivationResult


@dataclass
class TurnContext:
    """Transient history of the current turn."""

    player_input: PlayerInput
    activations: list[ActorActivation] = field(default_factory=list)
    transactions: list[Transaction] = field(default_factory=list)
    rejections: list = field(default_factory=list)

    def record_activation(
        self, actor: EntityId, request: Request, result: ActivationResult
    ) -> None:
        self.activations.append(
            ActorActivation(actor=actor, request=request, result=result)
        )
        self.transactions.extend(result.transactions)
        self.rejections.extend(result.rejections)


@dataclass
class TurnResult:
    """The outcome of advancing one whole turn."""

    context: TurnContext
    outcome: Outcome | None = None


class ControllerRegistry:
    """Maps controller names (from the `Actor` component) to controllers."""

    def __init__(self) -> None:
        self._controllers: dict[str, Controller] = {}

    def register(self, name: str, controller: Controller) -> None:
        if name in self._controllers:
            raise ValueError(f"controller already registered: {name}")

        self._controllers[name] = controller

    def get(self, name: str) -> Controller:
        controller = self._controllers.get(name)

        if controller is None:
            raise KeyError(f"no controller registered: {name}")

        return controller


def player_controller(
    actor: EntityId, state: StateView, turn: TurnContext
) -> Request:
    """Return the request the player supplied for this turn."""

    return turn.player_input


# Names used by the `Actor.controller` field for the built-in controllers.
PLAYER = "player"
PATROL = "patrol"
MIRROR_ENEMY = "mirror_enemy"


def build_default_controllers() -> ControllerRegistry:
    """A registry wired with the built-in controllers."""

    registry = ControllerRegistry()
    registry.register(PLAYER, player_controller)
    registry.register(PATROL, patrol_controller)
    registry.register(MIRROR_ENEMY, mirror_enemy_controller)

    return registry


def patrol_controller(
    actor: EntityId, state: StateView, turn: TurnContext
) -> Request:
    """Step an actor to the next tile on its cyclic patrol path.

    The next tile is derived from the actor's current position within the path,
    so no mutable index needs threading through state; a patroller knocked off
    its path heads back to the start.
    """

    from gridlab.simulate.model.components import Patrol

    patrol = state.get_component(actor, Patrol)
    position = state.position_of(actor)

    if patrol is None or not patrol.path or position is None:
        return Wait(entity=actor)

    if position in patrol.path:
        index = patrol.path.index(position)
        target = patrol.path[(index + 1) % len(patrol.path)]

    else:
        target = patrol.path[0]

    return Move(entity=actor, destination=target)


def mirror_enemy_controller(
    actor: EntityId, state: StateView, turn: TurnContext
) -> Request:
    """Mirror the player's move made earlier this turn (reflected).

    Unlike the immediate mirror *object* (a reaction), this enemy is scheduled
    and therefore inspects turn history rather than the current transaction.
    """

    relocation = _find_player_relocation(state, turn)
    position = state.position_of(actor)

    if relocation is None or position is None:
        return Wait(entity=actor)

    displacement = relocation.destination - relocation.source

    return Move(entity=actor, destination=position + reflect(displacement))


def _find_player_relocation(state: StateView, turn: TurnContext):
    from gridlab.simulate.ops.change import Relocate
    from gridlab.simulate.model.components import Player

    for transaction in turn.transactions:
        for change in transaction.changes:
            if isinstance(change, Relocate) and state.has_component(
                change.entity, Player
            ):
                return change

    return None


def scheduled_actors(state: State) -> list[tuple[EntityId, Actor]]:
    """Actors to activate this turn, ordered by (initiative, id).

    Computed as a snapshot at turn start; the loop re-checks existence so an
    actor destroyed mid-turn is simply skipped.
    """

    actors = [
        (entity_id, entity.get(Actor))
        for entity_id, entity in state.entities.items()
        if entity.has(Actor)
    ]
    actors.sort(key=lambda pair: (pair[1].initiative, pair[0]))

    return actors  # type: ignore[return-value]


class Game:
    """A running game: authoritative state plus the rules that drive it."""

    def __init__(
        self,
        state: State,
        engine: Engine,
        controllers: ControllerRegistry,
    ):
        self.state = state
        self.engine = engine
        self.controllers = controllers

    def step(self, player_input: PlayerInput) -> TurnResult:
        """Advance one full turn and return its result."""

        context = TurnContext(player_input=player_input)

        # Advance the world turn counter through the normal pipeline so it is
        # just another committed change, not out-of-band bookkeeping.
        system_outcome = self._advance_turn_number(context)

        if system_outcome is not None:
            return TurnResult(context=context, outcome=system_outcome)

        for actor, actor_component in scheduled_actors(self.state):
            if not self.state.exists(actor):
                continue

            controller = self.controllers.get(actor_component.controller)
            request = controller(actor, self.state, context)
            result = run_activation(
                self.engine,
                self.state,
                request,
                cause=Cause(kind="actor_activation", actor=actor),
            )
            context.record_activation(actor, request, result)

            if result.outcome is not None:
                return TurnResult(context=context, outcome=result.outcome)

        return TurnResult(context=context, outcome=None)

    def _advance_turn_number(self, context: TurnContext) -> Outcome | None:
        current = self.state.get_component(WORLD, TurnNumber)

        if current is None:
            return None

        request = SetComponent(
            entity=WORLD, component=TurnNumber(value=current.value + 1)
        )
        result = run_activation(
            self.engine,
            self.state,
            request,
            cause=Cause(kind="system", rule="advance_turn"),
        )
        context.record_activation(WORLD, request, result)

        return result.outcome
