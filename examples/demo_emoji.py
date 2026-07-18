"""The demo level re-skinned with a reusable theme — no changes to the level.

Run: uv run python examples/demo_emoji.py

Loads the exact same examples/demo.yaml as demo_yaml.py, but renders it through
standalone themes. A theme is independent of the level, so restyling — including
state-dependent glyphs (an open vs closed door) — is purely a render-time choice.
"""

from pathlib import Path

from gridlab.config import load_game
from gridlab.render import render_ascii
from gridlab.themes import load_theme, theme_from_dict
from gridlab.types import Action

LEVEL = Path(__file__).with_name("demo.yaml")

# A colored ASCII theme. The door recolors and changes char when opened; the
# variant only names `char`/`color`, so it inherits nothing else from the base.
# This works because demo.yaml's observer exposes Door.open.
COLORED = theme_from_dict(
    {
        "kinds": {
            "player": {"char": "@", "color": "bright_green", "bold": True},
            "block": {"char": "b", "color": "yellow"},
            "door": {
                "char": "D",
                "color": "red",
                "states": [{"when": {"Door": {"open": True}}, "char": "/", "color": "green"}],
            },
            "key": {"char": "k", "color": "bright_yellow"},
            "spikes": {"char": "x", "color": "magenta"},
            "patrol": {"char": "P", "color": "cyan"},
        },
        "terrain": {"wall": {"char": "#", "color": "bright_black"}, "floor": "."},
    }
)

# Grab the key, open the door, then step off it so the opened door is visible
# (the player is drawn on top of a tile it shares). See demo.py for the plan.
OPEN_THE_DOOR = [
    Action.MOVE_EAST,
    Action.MOVE_SOUTH,
    Action.MOVE_WEST,
    Action.MOVE_EAST,
    Action.MOVE_EAST,
    Action.MOVE_EAST,
    Action.MOVE_NORTH,
    Action.MOVE_EAST,
]


def render(game, observer, theme, color=False):
    obs = observer.observe(game.state)
    return render_ascii(obs, theme=theme, color=color)


def main() -> None:
    loaded = load_game(LEVEL)
    game, observer = loaded.game, loaded.observer

    print("== ascii (default theme) ==")
    print(render(game, observer, load_theme("ascii")))
    print("\n== emoji theme (loaded from themes/emoji.yaml) ==")
    print(render(game, observer, load_theme("emoji")))
    print("\n== colored ascii, door closed ==")
    print(render(game, observer, COLORED, color=True))

    for action in OPEN_THE_DOOR:
        game.step(action)

    print("\n== colored ascii, door open (state variant) ==")
    print(render(game, observer, COLORED, color=True))


if __name__ == "__main__":
    main()
