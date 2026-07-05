"""Command-line entry points for Gridlab.

Invoked as ``python -m gridlab <command>``. Each command lives in its own
module exposing three attributes:

- ``NAME`` — the subcommand name,
- ``HELP`` — a one-line description,
- ``configure(parser)`` — add the command's arguments to its subparser,
- ``run(args) -> int`` — execute and return a process exit code.

To add a command, write such a module and append it to ``_COMMANDS``.
"""

from __future__ import annotations

import argparse
import sys

from . import play, scenarios

_COMMANDS = (play, scenarios)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m gridlab",
        description="Gridlab command-line tools.",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="<command>", required=True)
    for module in _COMMANDS:
        subparser = subparsers.add_parser(
            module.NAME, help=module.HELP, description=module.HELP
        )
        module.configure(subparser)
        subparser.set_defaults(_run=module.run)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv if argv is not None else sys.argv[1:])
    return args._run(args)
