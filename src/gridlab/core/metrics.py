"""Per-step and per-episode metrics (design §18.3)."""

from __future__ import annotations

from pydantic import BaseModel


class StepMetrics(BaseModel):
    invalid_action: bool = False
    interaction: bool = False
    wait: bool = False
    rules_fired: int = 0
    events_emitted: int = 0


class EpisodeMetrics(BaseModel):
    success: bool = False
    action_count: int = 0
    invalid_action_count: int = 0
    interaction_count: int = 0
    wait_count: int = 0
    cumulative_reward: float = 0.0

    def accumulate(self, step: StepMetrics, reward: float) -> None:
        self.action_count += 1
        self.invalid_action_count += int(step.invalid_action)
        self.interaction_count += int(step.interaction)
        self.wait_count += int(step.wait)
        self.cumulative_reward += reward
