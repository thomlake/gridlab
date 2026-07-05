"""``play``: drive a scenario interactively at the keyboard.

A human-facing REPL for exploring and testing scenarios. It drives the same
``Environment`` the training/eval code uses, rendering the observation as ASCII
plus a natural-language description after every turn.

    uv run python -m gridlab play                       # bundled switch_door_patrol
    uv run python -m gridlab play --scenario path.yaml  # a scenario file (or bundled name)
    uv run python -m gridlab play --seed 7 --detail exhaustive

Type ``?`` at the prompt for the command list.
"""

from __future__ import annotations

import argparse
import sys

from ..config.loader import load_scenario_file
from ..config.schema import GameInstance
from ..core.actions import Action, ActionType
from ..core.environment import Environment, StepResult
from ..core.errors import GridlabError
from ..render import ascii as ascii_render
from ..render import language as language_render

NAME = "play"
HELP = "play a scenario interactively at the keyboard"

# Movement is the familiar WASD cluster (w=north, a=west, s=south, d=east); the
# arrow keys map to the same actions (see ``_ARROW_TO_KEY``). Every mapped action
# is still gated on the scenario's ``enabled_actions``.
_ACTION_KEYS: dict[str, ActionType] = {
    "w": ActionType.MOVE_NORTH,
    "a": ActionType.MOVE_WEST,
    "s": ActionType.MOVE_SOUTH,
    "d": ActionType.MOVE_EAST,
    "i": ActionType.INTERACT,
    "z": ActionType.WAIT,
}

# Final byte of the ``ESC [ X`` sequences terminals emit for the arrow keys,
# mapped to the equivalent WASD command so the rest of the loop is key-agnostic.
_ARROW_TO_KEY: dict[str, str] = {"A": "w", "B": "s", "C": "d", "D": "a"}

_ACTION_HELP: dict[ActionType, str] = {
    ActionType.MOVE_NORTH: "move north",
    ActionType.MOVE_SOUTH: "move south",
    ActionType.MOVE_WEST: "move west",
    ActionType.MOVE_EAST: "move east",
    ActionType.INTERACT: "interact",
    ActionType.WAIT: "wait",
}


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--scenario",
        default="switch_door_patrol",
        help="scenario file path or bundled scenario name (default: switch_door_patrol)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="episode seed (default: the scenario's configured seed)",
    )
    parser.add_argument(
        "--detail",
        choices=["minimal", "spatial", "exhaustive"],
        default="spatial",
        help="natural-language detail level (default: spatial)",
    )
    parser.add_argument(
        "--no-language",
        action="store_true",
        help="show only the ASCII grid, not the language description",
    )


def run(args: argparse.Namespace) -> int:
    try:
        instance = load_scenario_file(args.scenario)
    except (FileNotFoundError, GridlabError) as exc:
        print(f"error: {exc}")
        return 1
    _play(instance, seed=args.seed, detail=args.detail, show_language=not args.no_language)
    return 0


def _help_text(instance: GameInstance) -> str:
    lines = ["", "Commands (single keypress — no Enter):"]
    moves = [a for a in _ACTION_HELP if a.is_move and a in instance.enabled_actions]
    for key, action in _ACTION_KEYS.items():
        if action in instance.enabled_actions:
            lines.append(f"  {key}   {_ACTION_HELP[action]}")
    if moves:
        lines.append("  arrow keys also move")
    lines.extend(
        [
            "  r   reset the episode",
            "  ?   show this help",
            "  q   quit",
            "",
        ]
    )
    return "\n".join(lines)


def _render(observation, *, previous, detail: str, show_language: bool) -> None:
    print()
    print(ascii_render.render(observation))
    if show_language:
        print()
        print(language_render.render(observation, detail=detail, previous=previous))


def _outcome(env: Environment, result: StepResult) -> None:
    if result.terminated:
        verdict = "SUCCESS" if env.metrics.success else "FAILURE"
        print(f"\n=== episode terminated: {verdict} ===")
    elif result.truncated:
        print("\n=== episode truncated (turn limit reached) ===")
    print(
        f"actions={env.metrics.action_count}  "
        f"cumulative_reward={env.metrics.cumulative_reward}"
    )


def _read_command() -> str:
    """Return the next command key (lowercased), decoding the arrow keys.

    On a TTY this reads a single raw keypress — no Enter needed. When stdin is
    not a TTY (piped or scripted input) or the platform lacks ``termios``, it
    falls back to reading a line and taking its first character, so recorded
    sessions still replay.
    """
    sys.stdout.write("\n> ")
    sys.stdout.flush()
    try:
        import termios
        import tty
    except ImportError:  # non-POSIX platform
        termios = None

    if termios is None or not sys.stdin.isatty():
        line = sys.stdin.readline()
        if not line:  # EOF
            return "q"
        command = line.strip().lower()
        return command[:1]

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        char = sys.stdin.read(1)
        if char == "\x1b":  # escape sequence — arrow keys arrive as ESC [ X
            command = _ARROW_TO_KEY.get(sys.stdin.read(2)[-1:], "")
        elif char in ("\x03", "\x04"):  # Ctrl-C / Ctrl-D
            command = "q"
        elif char in ("\r", "\n"):
            command = ""
        else:
            command = char.lower()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
    # Echo the key so the transcript reads naturally (raw mode suppresses it).
    sys.stdout.write(f"{command}\n" if command else "\n")
    sys.stdout.flush()
    return command


def _play(instance: GameInstance, *, seed, detail: str, show_language: bool) -> None:
    env = Environment(instance)
    result = env.reset(seed=seed)
    previous = result.observation

    def render(observation, *, previous) -> None:
        _render(observation, previous=previous, detail=detail, show_language=show_language)

    print(f"Scenario: {instance.name}")
    print(_help_text(instance))
    render(result.observation, previous=None)

    finished = False
    while True:
        command = _read_command()
        if command == "":
            continue
        if command == "q":
            break
        if command in ("?", "h"):
            print(_help_text(instance))
            continue
        if command == "r":
            result = env.reset(seed=seed)
            previous = result.observation
            finished = False
            print("\n--- episode reset ---")
            render(result.observation, previous=None)
            continue

        action_type = _ACTION_KEYS.get(command)
        if action_type is None:
            print(f"unknown command {command!r}; type ? for help")
            continue
        if action_type not in instance.enabled_actions:
            print(f"action {action_type.value!r} is disabled in this scenario")
            continue
        if finished:
            print("episode is over; press r to reset or q to quit")
            continue

        result = env.step(Action.of(action_type))
        print(f"\n=== {action_type.value}  reward={result.reward} ===")
        render(result.observation, previous=previous)
        previous = result.observation
        if result.terminated or result.truncated:
            _outcome(env, result)
            finished = True
