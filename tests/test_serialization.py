from __future__ import annotations

from gridlab.config.schema import GameInstance
from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment
from gridlab.core.hashing import canonical_json, hash_state
from gridlab.core.state import WorldState
from gridlab.trace.recorder import EpisodeTrace, record_episode


def test_instance_json_round_trip(patrol_instance):
    text = patrol_instance.model_dump_json()
    restored = GameInstance.model_validate_json(text)
    assert restored == patrol_instance


def test_worldstate_round_trip_preserves_hash(patrol_env):
    patrol_env.step(Action.of(ActionType.MOVE_EAST))
    original = patrol_env.world
    text = original.model_dump_json()
    restored = WorldState.model_validate_json(text)
    assert hash_state(restored) == hash_state(original)


def test_canonical_json_is_stable(patrol_env):
    a = canonical_json(patrol_env.world)
    b = canonical_json(patrol_env.world.deep_copy())
    assert a == b


def test_trace_round_trip(patrol_instance):
    actions = [Action.of(ActionType.MOVE_EAST)] * 5
    trace = record_episode(patrol_instance, actions)
    text = trace.model_dump_json()
    restored = EpisodeTrace.model_validate_json(text)
    assert restored.metadata.final_state_hash == trace.metadata.final_state_hash
    assert len(restored.steps) == len(trace.steps)
