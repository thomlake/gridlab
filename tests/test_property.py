from __future__ import annotations

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

_SETTINGS = dict(deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])

from gridlab.core.actions import Action, ActionType
from gridlab.core.entities import SpatialIndex
from gridlab.core.environment import Environment

_ACTIONS = list(ActionType)


@settings(max_examples=60, **_SETTINGS)
@given(st.lists(st.sampled_from(_ACTIONS), min_size=0, max_size=25))
def test_never_two_solids_on_a_tile(patrol_instance, actions):
    env = Environment(patrol_instance)
    env.reset()
    for a in actions:
        if env.world.status.value != "running":
            break
        env.step(Action.of(a))
        # SpatialIndex.build validates the committed occupancy invariant.
        SpatialIndex.build(env.world.entities.values(), validate=True)


@settings(max_examples=40, **_SETTINGS)
@given(st.lists(st.sampled_from(_ACTIONS), min_size=0, max_size=20))
def test_observation_never_leaks_privileged_fields(patrol_instance, actions):
    env = Environment(patrol_instance)
    env.reset()
    for a in actions:
        if env.world.status.value != "running":
            break
        result = env.step(Action.of(a))
        for cell in result.observation.cells:
            for entity in cell.occupants:
                for comp in entity.components:
                    if comp.kind == "PeriodicActor":
                        assert "period" not in comp.fields
                        assert "offset" not in comp.fields


@settings(max_examples=30, **_SETTINGS)
@given(st.lists(st.sampled_from(_ACTIONS), min_size=0, max_size=20))
def test_replaying_actions_reproduces_hashes(patrol_instance, actions):
    def run():
        env = Environment(patrol_instance)
        env.reset()
        hashes = []
        for a in actions:
            if env.world.status.value != "running":
                break
            hashes.append(env.step(Action.of(a)).state_hash)
        return hashes

    assert run() == run()
