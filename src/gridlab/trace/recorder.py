"""Episode traces (design §19).

A trace lets an external evaluator reconstruct exactly what happened. The
*privileged* trace holds complete state (snapshots) and all events, including
hidden-mechanic events. The *public* trace exposes only agent-visible
information. Both are derived from one recording pass.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..config.schema import GameInstance
from ..core.actions import Action
from ..core.environment import Environment, WorldSnapshot
from ..core.events import Event
from ..core.metrics import EpisodeMetrics
from ..observation.observation import Observation


class TraceMetadata(BaseModel):
    name: str
    version: str = "1"
    seed: int
    initial_state_hash: str
    final_state_hash: str


class TraceStep(BaseModel):
    turn: int
    action: Action
    events: tuple[Event, ...]
    reward: float
    terminated: bool
    truncated: bool
    observation: Observation | None = None
    state_hash: str


class EpisodeTrace(BaseModel):
    metadata: TraceMetadata
    # Included so the trace is self-contained for action replay.
    instance: GameInstance
    initial_snapshot: WorldSnapshot | None
    initial_observation: Observation
    steps: tuple[TraceStep, ...] = ()
    final_metrics: EpisodeMetrics = Field(default_factory=EpisodeMetrics)

    def to_public(self) -> "EpisodeTrace":
        """Derive a trace containing only agent-visible information."""
        public_steps = tuple(
            step.model_copy(update={"events": tuple(e for e in step.events if e.public)})
            for step in self.steps
        )
        # Drop the privileged initial snapshot's entities to observation only.
        return self.model_copy(
            update={
                "steps": public_steps,
                "initial_snapshot": None,
            }
        )


def record_episode(
    instance: GameInstance,
    actions: list[Action],
    *,
    seed: int | None = None,
    registry=None,
    keep_observations: bool = True,
) -> EpisodeTrace:
    env = Environment(instance, registry=registry)
    reset = env.reset(seed=seed)
    initial_snapshot = env.snapshot()
    initial_hash = reset.state_hash

    steps: list[TraceStep] = []
    final_hash = initial_hash
    for action in actions:
        result = env.step(action)
        steps.append(
            TraceStep(
                turn=env.world.turn,
                action=action,
                events=result.events,
                reward=result.reward,
                terminated=result.terminated,
                truncated=result.truncated,
                observation=result.observation if keep_observations else None,
                state_hash=result.state_hash,
            )
        )
        final_hash = result.state_hash
        if result.terminated or result.truncated:
            break

    metadata = TraceMetadata(
        name=instance.name,
        seed=seed if seed is not None else instance.seed,
        initial_state_hash=initial_hash,
        final_state_hash=final_hash,
    )
    return EpisodeTrace(
        metadata=metadata,
        instance=instance,
        initial_snapshot=initial_snapshot,
        initial_observation=reset.observation,
        steps=tuple(steps),
        final_metrics=env.metrics.model_copy(deep=True),
    )
