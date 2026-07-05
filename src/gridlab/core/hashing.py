"""Canonical world-state hashing (design §20.3).

A canonical serialization is hashed after reset and every step to support replay
verification, regression testing, and detection of nondeterministic plugins.
"""

from __future__ import annotations

import hashlib
import json

from .state import WorldState


def canonical_json(state: WorldState) -> str:
    """Deterministic JSON string for a world state.

    ``sort_keys`` gives a stable key order; ``field_serializer`` hooks (e.g. on
    ``Entity.tags``) ensure set-like fields serialize in sorted order.
    """
    payload = state.model_dump(mode="json")
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def hash_state(state: WorldState) -> str:
    return hashlib.sha256(canonical_json(state).encode()).hexdigest()
