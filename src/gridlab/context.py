"""Per-turn context threaded through every wave and hook.

Carries the external action, the current wave index, the environment-owned
seeded RNG (the *only* sanctioned source of randomness for mechanics), and the
recorded wave-by-wave trace used for debugging and replay verification.
"""

from dataclasses import dataclass, field
from random import Random
from typing import TYPE_CHECKING

from gridlab.types import Action

if TYPE_CHECKING:
    from gridlab.changeset import ChangeSet
    from gridlab.goals import GoalResult
    from gridlab.proposals import ActionProposal, ActionRequest, ProposalOutcome


@dataclass(frozen=True)
class WaveRecord:
    requests: "list[ActionRequest]"
    proposals: "list[ActionProposal]"
    outcomes: "list[ProposalOutcome]"
    changes: "ChangeSet"
    goal_result: "GoalResult"


@dataclass
class TurnContext:
    external_action: Action
    rng: Random
    wave_index: int = 0
    trace: list[WaveRecord] = field(default_factory=list)

    def record_wave(
        self,
        requests: "list[ActionRequest]",
        proposals: "list[ActionProposal]",
        outcomes: "list[ProposalOutcome]",
        changes: "ChangeSet",
        goal_result: "GoalResult",
    ) -> None:
        self.trace.append(
            WaveRecord(list(requests), list(proposals), list(outcomes), changes, goal_result)
        )
