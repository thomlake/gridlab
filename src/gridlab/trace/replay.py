"""Replay modes (design §19.1).

- Action replay: re-run recorded actions and verify state hashes match.
- Snapshot replay: restore recorded state without re-executing rules.
- Branch replay: restore a snapshot at turn ``t`` and test alternative actions.
"""

from __future__ import annotations

from ..core.actions import Action
from ..core.environment import Environment, StepResult, WorldSnapshot
from ..core.errors import ReplayMismatchError
from .recorder import EpisodeTrace


def verify_action_replay(trace: EpisodeTrace, *, registry=None) -> None:
    """Re-execute the trace's actions and confirm every state hash matches."""
    env = Environment(trace.instance, registry=registry)
    reset = env.reset(seed=trace.metadata.seed)
    if reset.state_hash != trace.metadata.initial_state_hash:
        raise ReplayMismatchError(
            f"initial hash mismatch: {reset.state_hash} != {trace.metadata.initial_state_hash}"
        )
    for step in trace.steps:
        result = env.step(step.action)
        if result.state_hash != step.state_hash:
            raise ReplayMismatchError(
                f"turn {step.turn} hash mismatch: {result.state_hash} != {step.state_hash}"
            )


def branch_from(
    env: Environment, snapshot: WorldSnapshot, actions: list[Action]
) -> list[StepResult]:
    """Restore ``snapshot`` then apply ``actions``, returning each step result."""
    env.restore(snapshot)
    results: list[StepResult] = []
    for action in actions:
        result = env.step(action)
        results.append(result)
        if result.terminated or result.truncated:
            break
    return results
