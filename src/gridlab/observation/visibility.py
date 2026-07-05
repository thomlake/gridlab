"""Field-level visibility classes (design §15).

For the vertical slice, components declare privileged fields directly (see
``components.PeriodicActor``); this enum documents the fuller policy space that
later phases can wire into per-scenario observation configuration.
"""

from __future__ import annotations

from enum import Enum


class Visibility(str, Enum):
    PUBLIC = "public"
    VISIBLE_WHEN_OBSERVED = "visible_when_observed"
    REVEALED_AFTER_TRIGGER = "revealed_after_trigger"
    PRIVILEGED_ONLY = "privileged_only"
