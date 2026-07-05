"""Package entry point: ``python -m gridlab <command>``.

See :mod:`gridlab.cli` for the available commands and how to add more.
"""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
