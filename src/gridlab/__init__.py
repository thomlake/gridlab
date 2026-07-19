"""gridlab: a deterministic, transactional grid-game engine.

The engine lives in :mod:`gridlab.simulate` (layered model -> ops -> runtime ->
io) and output helpers in :mod:`gridlab.render`. Both are re-exported here so the
common surface is a flat ``from gridlab import ...``. See
``docs/SIMULATION_DESIGN.md`` for the architecture.
"""

from gridlab.render import render
from gridlab.simulate import *  # noqa: F401,F403 -- re-export the engine facade
from gridlab.simulate import __all__ as _simulate_all

__all__ = [*_simulate_all, "render"]
