"""Proposal expansion: the single path from a request to an atomic proposal.

Every actor — the external agent, autonomous enemies, reactive follow-ups —
goes through this one function. The kernel builds the default proposal (the
ordinary one-tile move implied by a Move request); mechanics then augment it
(push, door unlock, portal, ...) or leave it alone.
"""

from collections.abc import Sequence
from typing import TYPE_CHECKING

from gridlab.proposals import ActionProposal, ActionRequest, Movement
from gridlab.types import Move, ProposalId
from gridlab.world import WorldView

if TYPE_CHECKING:
    from gridlab.context import TurnContext
    from gridlab.mechanic import Mechanic


def default_proposal_for(
    view: WorldView, request: ActionRequest, proposal_id: ProposalId
) -> ActionProposal:
    """Build the base proposal for a request before mechanics shape it.

    A Move contributes the ordinary one-tile movement. Interact and Wait
    contribute nothing by default — mechanics attach effects/movements.
    """
    proposal = ActionProposal(id=proposal_id, owner_id=request.actor_id)

    if isinstance(request.action, Move):
        actor = view.entity(request.actor_id)
        assert actor.position is not None, "moving actor has no position"
        destination = actor.position.step(request.action.direction)
        proposal.movements.append(
            Movement(request.actor_id, actor.position, destination)
        )

    return proposal


def expand_request(
    view: WorldView,
    request: ActionRequest,
    mechanics: "Sequence[Mechanic]",
    context: "TurnContext",
    proposal_id: ProposalId,
) -> ActionProposal:
    proposal = default_proposal_for(view, request, proposal_id)

    for mechanic in mechanics:
        mechanic.expand(
            view=view,
            context=context,
            request=request,
            proposal=proposal,
        )

    return proposal
