"""The demo level loaded from YAML instead of hand-built Python.

Run: uv run python examples/demo_yaml.py

Equivalent to examples/demo.py, but the level comes from examples/demo.yaml and
rendering uses the default theme — glyphs come from each entity's Kind, so no
hand-maintained per-id glyph map is needed.
"""

from pathlib import Path

from gridlab.config import load_game
from gridlab.engine import Game
from gridlab.render import render_ascii
from gridlab.types import Action

LEVEL = Path(__file__).with_name("demo.yaml")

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


def show(game: Game, observer, label: str, result=None) -> None:
    obs = observer.observe(game.state)
    print(f"\n== {label} ==")
    print(render_ascii(obs))
    player = next(e for e in obs.entities if e.id == game.state.player_id)
    print(f"player {player.position} hp={player.components['Health']['current']} keys={player.components['Keyring']['counts']}")
    door = next(e for e in obs.entities if e.kind == "door")
    print(f"door open={door.components['Door']['open']}")
    if result is not None:
        print(f"reward={result.reward} terminated={result.terminated} success={result.success}")


def main() -> None:
    loaded = load_game(LEVEL)
    game, observer = loaded.game, loaded.observer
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
