"""A tiny Sokoban-style demo: push a crate onto a plate, then reach the goal.

Run with:  uv run python -m examples.sokoban
"""

from gridlab import (
    Actor,
    CanPush,
    Entity,
    EntityId,
    Game,
    Goal,
    Health,
    Move,
    PLAYER,
    Player,
    Position,
    PressurePlate,
    Pushable,
    Solid,
    State,
    TurnNumber,
    WORLD,
    build_default_controllers,
    default_engine,
    rule_defeat_without_player,
    rule_player_reaches_goal,
)
from gridlab.render import render


def build_sokoban_demo() -> tuple[Game, EntityId, EntityId]:
    """Build the level and return the game, the player id, and the plate id."""

    state = State()
    state.add_entity(Entity.create(WORLD, TurnNumber(0)))

    player = EntityId("player")
    crate = EntityId("crate")
    plate = EntityId("plate")
    goal = EntityId("goal")

    state.add_entity(
        Entity.create(
            player,
            Position(1, 1),
            Solid(),
            CanPush(),
            Player(),
            Health(3, 3),
            Actor(controller=PLAYER, initiative=0),
        )
    )
    state.add_entity(Entity.create(crate, Position(2, 1), Solid(), Pushable()))
    state.add_entity(Entity.create(plate, Position(3, 1), PressurePlate(False)))
    state.add_entity(Entity.create(goal, Position(1, 3), Goal()))

    engine = default_engine(
        [rule_defeat_without_player(), rule_player_reaches_goal()]
    )
    game = Game(state, engine, build_default_controllers())

    return game, player, plate


def demo() -> None:
    game, player, plate = build_sokoban_demo()
    moves = [
        Position(2, 1),  # push crate onto the plate (player ends at 2,1)
        Position(2, 2),  # step down
        Position(2, 3),  # step down
        Position(1, 3),  # step onto the goal -> victory
    ]

    print("initial:")
    print(render(game.state, width=5, height=5))

    for destination in moves:
        result = game.step(Move(player, destination))
        active = game.state.get_component(plate, PressurePlate)
        print(
            f"\nmove -> ({destination.x},{destination.y})  "
            f"plate={active.active if active else '?'}  "
            f"outcome={result.outcome}"
        )
        print(render(game.state, width=5, height=5))

        if result.outcome is not None:
            break


if __name__ == "__main__":
    demo()
