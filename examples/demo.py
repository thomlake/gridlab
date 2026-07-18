"""Hand-authored level exercising push, key/door, hazard, and patrol together.

Run: uv run python examples/demo.py

Layout (6x3), player '@' starts top-left:

    @ b . D . E      row 0   b=block  D=locked door  E=exit
    k . . . . .      row 1   k=red key
    . . x . P .      row 2   x=spikes  P=patrol (moves west)
"""

from gridlab.engine import Game
from gridlab.entity import Entity, Health, Kind, Solid
from gridlab.goals import CompositeGoal, PlayerDeathFail, ReachExitGoal
from gridlab.mechanics.hazard import Hazard, HazardMechanic
from gridlab.mechanics.keydoor import Door, Key, Keyring, KeyDoorMechanic
from gridlab.mechanics.patrol import Patrol, PatrolMechanic
from gridlab.mechanics.push import CanPush, Pushable, PushMechanic
from gridlab.observer import Observer
from gridlab.render import render_ascii
from gridlab.types import Action, Direction, Position
from gridlab.world import WorldState, make_terrain


def build() -> tuple[Game, Observer]:
    # Each entity carries a Kind so the renderer picks its glyph by type — no
    # hand-maintained per-id glyph map needed (see render.Theme).
    player = Entity(
        1,
        Position(0, 0),
        {
            Kind: Kind("player"),
            Solid: Solid(),
            CanPush: CanPush(frozenset({"normal"})),
            Keyring: Keyring(),
            Health: Health(3, 3),
        },
    )
    block = Entity(2, Position(1, 0), {Kind: Kind("block"), Solid: Solid(), Pushable: Pushable()})
    door = Entity(3, Position(3, 0), {Kind: Kind("door"), Solid: Solid(), Door: Door(key_type="red")})
    key = Entity(4, Position(0, 1), {Kind: Kind("key"), Key: Key("red")})
    spikes = Entity(5, Position(2, 2), {Kind: Kind("spikes"), Hazard: Hazard(damage=1)})
    patrol = Entity(6, Position(4, 2), {Kind: Kind("patrol"), Solid: Solid(), Patrol: Patrol(Direction.WEST)})

    world = WorldState(
        width=6,
        height=3,
        terrain=make_terrain(6, 3),
        entities={e.id: e for e in [player, block, door, key, spikes, patrol]},
        player_id=1,
    )
    game = Game(
        world,
        mechanics=[PushMechanic(), KeyDoorMechanic(), HazardMechanic(), PatrolMechanic()],
        goal=CompositeGoal([ReachExitGoal(Position(5, 0)), PlayerDeathFail()]),
    )
    # The observer is a standalone view over game.state, not owned by the Game.
    observer = Observer(
        component_fields={Health: ("current",), Door: ("open",), Keyring: ("counts",)}
    )
    return game, observer


# Push the block aside, drop to the key row, grab the key, cross under, then
# come up through the locked door and reach the exit.
PLAN = [
    ("push block east", Action.MOVE_EAST),
    ("down to key row", Action.MOVE_SOUTH),
    ("collect red key", Action.MOVE_WEST),
    ("cross east", Action.MOVE_EAST),
    ("cross east", Action.MOVE_EAST),
    ("under the door", Action.MOVE_EAST),
    ("unlock + enter door (north)", Action.MOVE_NORTH),
    ("toward exit", Action.MOVE_EAST),
    ("reach exit", Action.MOVE_EAST),
]


def show(game: Game, observer: Observer, label: str, result=None) -> None:
    obs = observer.observe(game.state)
    print(f"\n== {label} ==")
    print(render_ascii(obs))
    player = next(e for e in obs.entities if e.id == 1)
    print(f"player {player.position} hp={player.components['Health']['current']} keys={player.components['Keyring']['counts']}")
    door = next(e for e in obs.entities if e.id == 3)
    print(f"door open={door.components['Door']['open']}")
    if result is not None:
        print(f"reward={result.reward} terminated={result.terminated} success={result.success}")


def main() -> None:
    game, observer = build()
    show(game, observer, "start")

    for label, action in PLAN:
        result = game.step(action)
        show(game, observer, label, result)
        if result.terminated:
            break

    print(
        f"\nsummary: success={game.success} steps={game.external_action_count} "
        f"invalid={game.invalid_external_action_count} reward={game.cumulative_reward}"
    )


if __name__ == "__main__":
    main()
