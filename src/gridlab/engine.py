"""The simulation kernel: one readable wave function and one turn loop.

Every wave — external, autonomous, reactive, end-of-turn — runs through the
same expand → resolve → commit → react → evaluate machinery. The player is
special only in that the first request of each turn comes from outside.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from random import Random

from gridlab.changeset import ChangeSet
from gridlab.context import TurnContext
from gridlab.expand import expand_request
from gridlab.goals import Goal
from gridlab.mechanic import Mechanic
from gridlab.proposals import ActionProposal, ActionRequest, ProposalOutcome, RequestQueue
from gridlab.resolver import resolve
from gridlab.types import Action, to_world_action
from gridlab.world import WorldState, WorldView


@dataclass
class WaveResult:
    changes: ChangeSet
    next_requests: RequestQueue
    reward: float
    terminated: bool
    success: bool


@dataclass
class StepResult:
    reward: float
    terminated: bool
    success: bool
    info: dict = field(default_factory=dict)


class Game:
    def __init__(
        self,
        initial_state: WorldState,
        mechanics: Sequence[Mechanic],
        goal: Goal,
        *,
        seed: int = 0,
        max_world_waves: int = 2,
    ) -> None:
        self.state = initial_state
        self.mechanics = list(mechanics)
        self.goal = goal
        self.max_world_waves = max_world_waves
        self._rng = Random(seed)

        # Efficiency/telemetry counters (§19.2). Internal follow-up requests are
        # never counted as external agent actions.
        self.external_action_count = 0
        self.invalid_external_action_count = 0
        self.cumulative_reward = 0.0
        self.terminated = False
        self.success = False

        # Per-turn contexts, retained for debugging and replay verification.
        self.contexts: list[TurnContext] = []

    def step(self, action: Action) -> StepResult:
        assert not self.terminated, "step() called on a terminated episode"

        context = TurnContext(external_action=action, rng=self._rng)
        self.contexts.append(context)
        total_reward = 0.0
        self.external_action_count += 1

        # 1. External-action wave.
        result = self._run_wave(
            [
                ActionRequest(
                    actor_id=self.state.player_id,
                    action=to_world_action(action),
                    origin="external",
                )
            ],
            context,
        )
        self._note_external_validity(context)
        total_reward += result.reward

        if result.terminated:
            return self._finish_step(total_reward, True, result.success)

        # 2. Seed autonomous requests that occur once per turn.
        requests = RequestQueue()
        requests.extend(result.next_requests)
        view = WorldView(self.state)
        for mechanic in self.mechanics:
            mechanic.begin_world_update(view=view, context=context, requests=requests)

        # 3. Bounded world waves.
        for wave_index in range(self.max_world_waves):
            if not requests:
                break

            context.wave_index = wave_index
            result = self._run_wave(requests.take_all(), context)
            total_reward += result.reward

            if result.terminated:
                return self._finish_step(total_reward, True, result.success)

            requests = result.next_requests

        # 4. End-of-turn effects, then a final goal evaluation over them.
        end_turn_changes = ChangeSet(self.state)
        for mechanic in self.mechanics:
            mechanic.end_turn(world=self.state, context=context, changes=end_turn_changes)

        self.state.rebuild_indices()

        end_goal = self.goal.evaluate(
            world=self.state, changes=end_turn_changes, context=context
        )
        total_reward += end_goal.reward
        self.state.turn += 1

        return self._finish_step(total_reward, end_goal.terminated, end_goal.success)

    def _run_wave(
        self, requests: Sequence[ActionRequest], context: TurnContext
    ) -> WaveResult:
        view = WorldView(self.state)

        proposals = [
            expand_request(view, request, self.mechanics, context, proposal_id=index)
            for index, request in enumerate(requests)
        ]

        outcomes = resolve(view, proposals)
        changes = self._commit(proposals, outcomes)

        # Immediate reactions observe the fully committed wave. They may mutate
        # uncontested state directly (recorded in `changes`) or queue follow-ups.
        # Indices are rebuilt after each reaction so a later mechanic sees a
        # world consistent with earlier reactions' removals and solid changes
        # (e.g. a collected key removed before the hazard mechanic runs).
        next_requests = RequestQueue()
        for mechanic in self.mechanics:
            mechanic.react(
                world=self.state,
                context=context,
                outcomes=outcomes,
                changes=changes,
                requests=next_requests,
            )
            self.state.rebuild_indices()

        goal_result = self.goal.evaluate(
            world=self.state, changes=changes, context=context
        )
        context.record_wave(list(requests), proposals, outcomes, changes, goal_result)

        # A terminated episode discards any queued follow-up requests.
        if goal_result.terminated:
            next_requests.clear()

        return WaveResult(
            changes=changes,
            next_requests=next_requests,
            reward=goal_result.reward,
            terminated=goal_result.terminated,
            success=goal_result.success,
        )

    def _commit(
        self, proposals: Sequence[ActionProposal], outcomes: Sequence[ProposalOutcome]
    ) -> ChangeSet:
        changes = ChangeSet(self.state)
        succeeded = {o.proposal_id for o in outcomes if o.succeeded}

        # Movements first, then proposal-bound effects (§14). Indices are rebuilt
        # once after the whole batch, so a mover landing on a soon-to-be-disabled
        # solid (an unlocked door) never trips the §7.3 assertion mid-commit.
        for proposal in proposals:
            if proposal.id in succeeded:
                for movement in proposal.movements:
                    changes.move(self.state.entities[movement.entity_id], movement.destination)

        for proposal in proposals:
            if proposal.id in succeeded:
                for effect in proposal.effects:
                    effect.apply(self.state, changes)

        self.state.rebuild_indices()
        return changes

    def _note_external_validity(self, context: TurnContext) -> None:
        # The external request is proposal 0 of the just-recorded external wave.
        external_outcome = context.trace[-1].outcomes[0]
        if not external_outcome.succeeded:
            self.invalid_external_action_count += 1

    def _finish_step(self, reward: float, terminated: bool, success: bool) -> StepResult:
        self.cumulative_reward += reward
        if terminated:
            self.terminated = True
            self.success = success

        return StepResult(
            reward=reward,
            terminated=terminated,
            success=success,
            info={
                "turn": self.state.turn,
                "external_action_count": self.external_action_count,
                "invalid_external_action_count": self.invalid_external_action_count,
                "cumulative_reward": self.cumulative_reward,
            },
        )
