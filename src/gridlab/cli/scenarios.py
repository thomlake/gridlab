"""``list``: enumerate the scenarios bundled with the package."""

from __future__ import annotations

import argparse

from ..config.loader import list_bundled_scenarios, load_bundled_scenario

NAME = "list"
HELP = "list the scenarios bundled with the package"


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--details",
        action="store_true",
        help="also load each scenario to show its grid size and turn limit",
    )


def run(args: argparse.Namespace) -> int:
    names = list_bundled_scenarios()
    if not names:
        print("no bundled scenarios found")
        return 0
    for name in names:
        if not args.details:
            print(name)
            continue
        try:
            instance = load_bundled_scenario(name)
        except Exception as exc:  # a broken scenario shouldn't hide the others
            print(f"{name}  (failed to load: {exc})")
            continue
        print(
            f"{name}  "
            f"[{instance.grid.width}x{instance.grid.height}, "
            f"turn_limit={instance.turn_limit}]"
        )
    return 0
