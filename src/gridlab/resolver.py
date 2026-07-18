"""Proposal resolution: validity + conflicts against a single wave snapshot.

The resolver is deliberately game-agnostic. It knows only about solid occupancy,
terrain, movement groups, effect validation, and the two universal conflicts
(same-destination, swap). All game meaning lives in mechanics that shape
proposals before this runs.

Occupancy is one symmetric rule: a movement is blocked only when the mover and
the obstacle are *both* solid. So non-solid movers (projectiles, ghosts) pass
freely, and a solid mover is blocked by solid terrain or a solid entity unless
that entity is (a) vacating the tile within the same proposal, or (b) listed in
the proposal's occupancy_overrides.
"""

from gridlab.entity import Entity, Solid
from gridlab.proposals import ActionProposal, ProposalOutcome
from gridlab.types import FailureReason, ProposalId
from gridlab.world import WorldView


def _is_solid(entity: Entity) -> bool:
    solid = entity.maybe(Solid)
    return solid is not None and solid.enabled


def _structural_validate(
    view: WorldView, proposal: ActionProposal
) -> FailureReason | None:
    """Per-proposal validity that does not depend on other proposals: effects,
    snapshot source match, bounds, terrain, internal group consistency.

    Entity occupancy is intentionally *not* checked here — it is a cross-proposal
    concern (a swap is the case where the blocking solid is itself moving into
    me), so it is resolved alongside the conflicts.
    """

    # Proposal-bound effects gate the whole atomic operation.
    for effect in proposal.effects:
        if not effect.validate(view):
            return FailureReason.INVALID_EFFECT

    # Internal movement-group consistency: no two movers to the same tile.
    destinations: set = set()
    for movement in proposal.movements:
        if movement.destination in destinations:
            return FailureReason.INVALID_PROPOSAL
        destinations.add(movement.destination)

    for movement in proposal.movements:
        entity = view.maybe_entity(movement.entity_id)
        if entity is None or entity.position != movement.source:
            # Stale proposal: the world moved out from under it.
            return FailureReason.INVALID_PROPOSAL

        dest = movement.destination
        if not view.in_bounds(dest):
            # The map edge behaves like an impassable border for everyone;
            # there is no tile to occupy off-map.
            return FailureReason.BLOCKED_BY_TERRAIN

        # Terrain blocks only solid movers (symmetric rule).
        if _is_solid(entity) and view.terrain_at(dest).blocks_movement:
            return FailureReason.BLOCKED_BY_TERRAIN

    return None


def resolve(
    view: WorldView, proposals: list[ActionProposal]
) -> list[ProposalOutcome]:
    """Resolve all proposals against one snapshot into per-proposal outcomes."""

    failures: dict[ProposalId, FailureReason] = {}
    for proposal in proposals:
        reason = _structural_validate(view, proposal)
        if reason is not None:
            failures[proposal.id] = reason

    valid = [p for p in proposals if p.id not in failures]

    # Only solid movements contend for exclusive space, so conflicts and
    # occupancy consider solid movers only. Computed over the fixed set of
    # structurally-valid proposals, so the outcome does not depend on
    # conflict-resolution order.
    solid_moves = [
        (p, movement)
        for p in valid
        for movement in p.movements
        if _is_solid(view.entity(movement.entity_id))
    ]

    # Swap first, so a mutual swap is labelled SWAP_CONFLICT rather than the
    # BLOCKED_BY_ENTITY the occupancy pass would otherwise assign (both movers
    # block each other's snapshot tile). Same outcome, more meaningful reason.
    for i in range(len(solid_moves)):
        p1, m1 = solid_moves[i]
        for j in range(i + 1, len(solid_moves)):
            p2, m2 = solid_moves[j]
            if p1.id == p2.id:
                continue
            if m1.source == m2.destination and m1.destination == m2.source:
                failures.setdefault(p1.id, FailureReason.SWAP_CONFLICT)
                failures.setdefault(p2.id, FailureReason.SWAP_CONFLICT)

    # Same-destination: highest priority wins, ties broken by lowest owner id.
    contenders_by_dest: dict = {}
    for proposal, movement in solid_moves:
        contenders_by_dest.setdefault(movement.destination, {})[proposal.id] = proposal
    for contenders in contenders_by_dest.values():
        if len(contenders) >= 2:
            winner = min(
                contenders.values(), key=lambda p: (-p.priority, p.owner_id)
            )
            for pid in contenders:
                if pid != winner.id:
                    failures.setdefault(pid, FailureReason.DESTINATION_CONFLICT)

    # Occupancy: a solid mover into a tile held by a stationary snapshot solid
    # is blocked, unless that solid vacates within the *same* proposal (a push)
    # or is listed in the proposal's occupancy_overrides. A blocker moving in a
    # *different* proposal still blocks — no train-following (§11.5).
    for proposal, movement in solid_moves:
        occupant = view.solid_at(movement.destination)
        if occupant is None:
            continue

        movers = {mv.entity_id for mv in proposal.movements}
        if occupant in proposal.occupancy_overrides or occupant in movers:
            continue

        failures.setdefault(proposal.id, FailureReason.BLOCKED_BY_ENTITY)

    return [
        ProposalOutcome(
            proposal_id=p.id,
            owner_id=p.owner_id,
            succeeded=p.id not in failures,
            failure_reason=failures.get(p.id),
        )
        for p in proposals
    ]
