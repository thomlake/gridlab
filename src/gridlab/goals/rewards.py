"""Reward configuration (design §18.2).

The default research configuration prefers sparse rewards: a terminal success
reward, an optional terminal failure penalty, and an optional per-action cost.
Shaping is opt-in.
"""

from __future__ import annotations

from pydantic import BaseModel


class RewardConfig(BaseModel):
    success_reward: float = 1.0
    failure_penalty: float = 0.0
    step_cost: float = 0.0
