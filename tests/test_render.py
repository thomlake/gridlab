from __future__ import annotations

from gridlab.core.actions import Action, ActionType
from gridlab.render import ascii as ascii_render
from gridlab.render import language as language_render


def test_ascii_render_is_deterministic(patrol_env):
    obs = patrol_env.observe()
    a = ascii_render.render(obs)
    b = ascii_render.render(obs)
    assert a == b
    assert "@" in a and "E" in a
    assert "player" in a  # legend


def test_ascii_door_reflects_state(patrol_env):
    before = ascii_render.render(patrol_env.observe())
    assert "D" in before  # closed door glyph
    patrol_env.step(Action.of(ActionType.MOVE_EAST))
    patrol_env.step(Action.of(ActionType.MOVE_EAST))  # onto switch, opens door
    after = ascii_render.render(patrol_env.observe())
    assert "D" not in after  # door now open, no closed-door glyph


def test_ascii_render_marks_goal(patrol_env):
    text = ascii_render.render(patrol_env.observe())
    assert "*" in text  # goal tile glyph
    assert "goal" in text  # legend entry


def test_language_render_reports_goal(patrol_env):
    text = language_render.render(patrol_env.observe(), detail="spatial")
    assert "The goal is" in text


def test_language_render_is_deterministic(patrol_env):
    obs = patrol_env.observe()
    a = language_render.render(obs, detail="spatial")
    b = language_render.render(obs, detail="spatial")
    assert a == b
    assert a.startswith("You are at row")


def test_language_reports_movement_deltas(patrol_env):
    first = patrol_env.observe()
    patrol_env.step(Action.of(ActionType.WAIT))
    patrol_env.step(Action.of(ActionType.WAIT))  # enemy moves on turn 2
    second = patrol_env.observe()
    text = language_render.render(second, previous=first)
    assert "Since the previous turn" in text
