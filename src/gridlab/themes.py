"""Load a reusable render ``Theme`` from YAML (or a built-in name).

A theme is a standalone palette over the shared *kind* vocabulary, deliberately
independent of any level: a level file describes gameplay only, and the caller
picks a theme at render time (``render_ascii(obs, theme=load_theme("emoji"))``).
This module is kept separate from the level loader (``gridlab.config``) to keep
that separation honest.

A theme file has up to four top-level keys — ``kinds``, ``terrain``, ``player``,
``default`` — where every value is a glyph spec: a bare char, or a mapping of
``Glyph`` fields (``char``/``color``/``background``/``bold``). Unknown keys and
bad specs fail loud rather than being silently ignored.
"""

from dataclasses import replace
from pathlib import Path

import yaml

from gridlab.render import DEFAULT_THEME, Glyph, StateRule, Theme, to_glyph

# Built-in preset theme files ship alongside the source tree. "ascii" is the
# in-code DEFAULT_THEME (no file needed); anything else is a <name>.yaml here.
_PRESET_DIR = Path(__file__).resolve().parents[2] / "themes"

_TOP_LEVEL_KEYS = {"kinds", "terrain", "player", "default"}


def _parse_kind(spec: object) -> tuple[Glyph, tuple[StateRule, ...]]:
    """Parse a kind entry into its base glyph and (optional) state variants.

    A bare char or a plain glyph mapping has no states. A mapping with a
    ``states`` list carries conditional variants; each is pre-resolved against
    the base so a partial override inherits the base's unspecified fields (and
    its colors are validated now rather than at render time)."""
    if not isinstance(spec, dict) or "states" not in spec:
        return to_glyph(spec), ()

    spec = dict(spec)
    raw_states = spec.pop("states")
    base = to_glyph(spec)
    rules: list[StateRule] = []
    for raw in raw_states:
        raw = dict(raw)
        if "when" not in raw:
            raise ValueError(f"theme state rule missing 'when': {raw!r}")

        when = raw.pop("when")
        rules.append(StateRule(when=when, glyph=replace(base, **raw)))

    return base, tuple(rules)


def theme_from_dict(data: dict[str, object]) -> Theme:
    """Build a ``Theme`` from a parsed theme mapping."""
    unknown = set(data) - _TOP_LEVEL_KEYS
    if unknown:
        raise ValueError(f"unknown theme keys: {sorted(unknown)}; valid keys: {sorted(_TOP_LEVEL_KEYS)}")

    kinds: dict[str, Glyph] = {}
    kind_states: dict[str, tuple[StateRule, ...]] = {}
    for kind, spec in data.get("kinds", {}).items():
        base, rules = _parse_kind(spec)
        kinds[kind] = base
        if rules:
            kind_states[kind] = rules

    terrain = {kind: to_glyph(spec) for kind, spec in data.get("terrain", {}).items()}
    theme = Theme(kinds=kinds, terrain=terrain, kind_states=kind_states)
    # Fall back to the default glyphs so a partial theme still renders sanely.
    if "player" in data:
        theme.player_glyph = to_glyph(data["player"])

    if "default" in data:
        theme.default_glyph = to_glyph(data["default"])

    if "floor" not in terrain:
        terrain["floor"] = Glyph(".")

    return theme


def load_theme(name_or_path: str | Path | None = None) -> Theme:
    """Resolve a theme by built-in name or from a YAML file path.

    ``None`` or ``"ascii"`` returns the built-in ``DEFAULT_THEME``. A bare name
    resolves to a shipped preset (``themes/<name>.yaml``); anything else is
    treated as a filesystem path.
    """
    if name_or_path is None or name_or_path == "ascii":
        return DEFAULT_THEME

    preset = _PRESET_DIR / f"{name_or_path}.yaml"
    path = preset if preset.exists() else Path(name_or_path)
    if not path.exists():
        raise FileNotFoundError(f"no theme named {name_or_path!r} and no file at that path")

    data = yaml.safe_load(path.read_text()) or {}
    return theme_from_dict(data)
