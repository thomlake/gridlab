"""Tests for themed ASCII rendering, glyph styling, and theme loading."""

from pathlib import Path

import pytest

from gridlab.entity import Entity, Kind, Solid
from gridlab.mechanics.keydoor import Door
from gridlab.observer import Observer
from gridlab.render import DEFAULT_THEME, Glyph, Theme, render_ascii, to_glyph
from gridlab.themes import load_theme, theme_from_dict
from gridlab.types import Position
from tests.support import solid, world


def _observe(entities, width, height, walls=()):
    w = world(width, height, entities, walls=walls, player_id=1)
    return Observer().observe(w)


def test_default_theme_matches_legacy_output():
    # Entities without a Kind fall through to the '@'/'o' defaults, so the
    # historical "@.o#" rendering is preserved.
    player = solid(1, Position(0, 0))
    other = solid(2, Position(2, 0))
    obs = _observe([player, other], 4, 1, walls=[Position(3, 0)])
    assert render_ascii(obs) == "@.o#"


def test_theme_renders_by_kind():
    player = Entity(1, Position(0, 0), {Solid: Solid(), Kind: Kind("player")})
    door = Entity(2, Position(2, 0), {Solid: Solid(), Door: Door(key_type=None), Kind: Kind("door")})
    obs = _observe([player, door], 4, 1)
    # Default theme maps kind 'door' -> 'D' and 'player' -> '@'.
    assert render_ascii(obs) == "@.D."


def test_custom_theme():
    player = Entity(1, Position(0, 0), {Solid: Solid(), Kind: Kind("player")})
    rock = Entity(2, Position(1, 0), {Solid: Solid(), Kind: Kind("rock")})
    obs = _observe([player, rock], 3, 1, walls=[Position(2, 0)])
    theme = Theme(
        kinds={"player": Glyph("P"), "rock": Glyph("O")},
        terrain={"wall": Glyph("X"), "floor": Glyph("_")},
    )
    assert render_ascii(obs, theme=theme) == "POX"


def test_observed_entity_exposes_kind():
    door = Entity(1, Position(0, 0), {Kind: Kind("door")})
    obs = _observe([door], 1, 1)
    assert obs.entities[0].kind == "door"


def test_kind_absent_is_none():
    obs = _observe([solid(1, Position(0, 0))], 1, 1)
    assert obs.entities[0].kind is None
    assert DEFAULT_THEME.kinds["player"].char == "@"


# --- Glyph / styling --------------------------------------------------------


def test_to_glyph_shorthand():
    assert to_glyph("D") == Glyph("D")
    assert to_glyph({"char": "D", "color": "red"}) == Glyph("D", color="red")
    assert to_glyph(Glyph("D")) == Glyph("D")


def test_invalid_color_fails():
    with pytest.raises(ValueError, match="unknown color"):
        Glyph("D", color="borgle")


def test_color_output_wraps_in_ansi():
    player = Entity(1, Position(0, 0), {Kind: Kind("player")})
    obs = _observe([player], 2, 1)
    theme = Theme(kinds={"player": Glyph("@", color="red", bold=True)})
    out = render_ascii(obs, theme=theme, color=True)
    assert out == "\x1b[1;31m@\x1b[0m."


def test_background_and_bright_color():
    player = Entity(1, Position(0, 0), {Kind: Kind("player")})
    obs = _observe([player], 1, 1)
    theme = Theme(kinds={"player": Glyph("@", color="bright_blue", background="white")})
    out = render_ascii(obs, theme=theme, color=True)
    # fg bright_blue = 94, bg white = 37 + 10 = 47.
    assert out == "\x1b[94;47m@\x1b[0m"


def test_color_false_is_plain():
    player = Entity(1, Position(0, 0), {Kind: Kind("player")})
    obs = _observe([player], 2, 1)
    theme = Theme(kinds={"player": Glyph("@", color="red")})
    # Styling is ignored without color=True, so output stays plain ASCII.
    assert render_ascii(obs, theme=theme) == "@."


# --- Theme loading ----------------------------------------------------------


def test_theme_from_dict():
    theme = theme_from_dict({"kinds": {"door": {"char": "D", "color": "red"}, "key": "k"}})
    assert theme.kinds["door"] == Glyph("D", color="red")
    assert theme.kinds["key"] == Glyph("k")
    # A partial theme still gets a floor glyph so it renders.
    assert theme.terrain["floor"] == Glyph(".")


def test_theme_from_dict_rejects_unknown_keys():
    with pytest.raises(ValueError, match="unknown theme keys"):
        theme_from_dict({"kindz": {}})


def test_load_theme_builtin_ascii_is_default():
    assert load_theme("ascii") is DEFAULT_THEME
    assert load_theme(None) is DEFAULT_THEME


def test_load_theme_emoji_preset():
    theme = load_theme("emoji")
    assert theme.kinds["door"].char == "🚪"
    assert theme.terrain["wall"].char == "⬛"


def test_load_theme_from_path(tmp_path: Path):
    path = tmp_path / "mono.yaml"
    path.write_text("kinds:\n  player: {char: '@', color: green}\n")
    theme = load_theme(path)
    assert theme.kinds["player"] == Glyph("@", color="green")


def test_load_theme_missing_fails():
    with pytest.raises(FileNotFoundError):
        load_theme("no_such_theme")


# --- State variants ---------------------------------------------------------


def _door_theme():
    # Open doors recolor to green and change char; the color override is partial
    # for the closed base (base is yellow), full for open.
    return theme_from_dict(
        {
            "kinds": {
                "player": "@",
                "door": {
                    "char": "+",
                    "color": "yellow",
                    "states": [{"when": {"Door": {"open": True}}, "char": "'"}],
                },
            }
        }
    )


def test_state_rule_partial_override_inherits_base():
    theme = _door_theme()
    # The open variant only set char, so it inherits the base's yellow color.
    assert theme.kind_states["door"][0].glyph == Glyph("'", color="yellow")


def test_state_variant_renders_by_component_state():
    theme = _door_theme()
    player = Entity(1, Position(0, 0), {Kind: Kind("player")})
    closed = Entity(2, Position(1, 0), {Kind: Kind("door"), Door: Door(key_type=None, open=False)})
    opened = Entity(3, Position(2, 0), {Kind: Kind("door"), Door: Door(key_type=None, open=True)})
    w = world(4, 1, [player, closed, opened], player_id=1)
    obs = Observer(component_fields={Door: ("open",)}).observe(w)
    # Closed door -> base '+', open door -> variant "'".
    assert render_ascii(obs, theme=theme) == "@+'."


def test_state_variant_falls_back_when_field_hidden():
    theme = _door_theme()
    player = Entity(1, Position(0, 0), {Kind: Kind("player")})
    opened = Entity(2, Position(1, 0), {Kind: Kind("door"), Door: Door(key_type=None, open=True)})
    w = world(3, 1, [player, opened], player_id=1)
    # The observer does not expose Door.open, so the (real) open state is not
    # visible and the door renders with its base glyph.
    obs = Observer().observe(w)
    assert render_ascii(obs, theme=theme) == "@+."


def test_state_rule_requires_when():
    with pytest.raises(ValueError, match="missing 'when'"):
        theme_from_dict({"kinds": {"door": {"char": "+", "states": [{"char": "'"}]}}})
