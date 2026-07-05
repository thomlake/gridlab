"""Environment-owned randomness with named substreams (design §20.1).

All randomness flows through here. Plugins receive explicit stream handles via
``hub.stream("plugin.name")`` so that unrelated mechanics do not couple through a
shared global generator. No module-level ``random`` is ever used.
"""

from __future__ import annotations

import hashlib
import random

from .state import RNGState


def _derive_seed(base_seed: int, name: str) -> int:
    digest = hashlib.sha256(f"{base_seed}:{name}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


class RngHub:
    def __init__(self, seed: int) -> None:
        self._seed = seed
        self._streams: dict[str, random.Random] = {}

    def stream(self, name: str) -> random.Random:
        rng = self._streams.get(name)
        if rng is None:
            rng = random.Random(_derive_seed(self._seed, name))
            self._streams[name] = rng
        return rng

    def capture(self) -> RNGState:
        streams = {
            name: list(_jsonify(rng.getstate())) for name, rng in sorted(self._streams.items())
        }
        return RNGState(seed=self._seed, streams=streams)

    @classmethod
    def restore(cls, state: RNGState) -> "RngHub":
        hub = cls(state.seed)
        for name, packed in state.streams.items():
            rng = random.Random()
            rng.setstate(_unjsonify(packed))
            hub._streams[name] = rng
        return hub


def _jsonify(rng_state: tuple) -> list:
    version, internal, gauss = rng_state
    return [version, list(internal), gauss]


def _unjsonify(packed: list) -> tuple:
    version, internal, gauss = packed
    return (version, tuple(internal), gauss)
