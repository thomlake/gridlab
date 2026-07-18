"""Deterministic renderers over an Observation. Pure functions; rendering never
affects simulation.

A ``Theme`` maps entity *kind* and terrain kind to ``Glyph``s, so a level is
drawn by entity type ("all doors are D") rather than by raw entity id. A theme
is a standalone, reusable palette over the shared *kind* vocabulary — it belongs
with the ruleset, not with any one level, so the same level can be re-skinned by
swapping themes (see ``gridlab.themes``). Appearance is a pure function of kind:
if two things should look different they are different kinds (and the agent then
observes that distinction too).

The default theme is pure ASCII and is derived from the same kind→char table that
the YAML loader uses for its default legend (see ``gridlab.config``), so the input
legend and the default output glyphs cannot drift apart.
"""

from dataclasses import dataclass, field

from gridlab.observer import Observation
from gridlab.types import JsonValue

# Single source of truth for default glyphs, kept as plain chars. The loader
# imports these to build its default legend, guaranteeing "the default theme
# matches the legend"; ``DEFAULT_THEME`` below builds Glyphs from the same table.
DEFAULT_KIND_GLYPHS: dict[str, str] = {
    "player": "@",
    "block": "b",
    "door": "D",
    "key": "k",
    "spikes": "x",
    "patrol": "P",
}
DEFAULT_TERRAIN_GLYPHS: dict[str, str] = {"wall": "#", "floor": "."}

# Named ANSI colors → SGR foreground code. Backgrounds add 10, bright variants
# use the 90/100 ranges. Restricting to names keeps themes portable and lets us
# reject typos immediately rather than emitting garbage escapes.
_ANSI_COLORS: dict[str, int] = {
    "black": 30,
    "red": 31,
    "green": 32,
    "yellow": 33,
    "blue": 34,
    "magenta": 35,
    "cyan": 36,
    "white": 37,
    "bright_black": 90,
    "bright_red": 91,
    "bright_green": 92,
    "bright_yellow": 93,
    "bright_blue": 94,
    "bright_magenta": 95,
    "bright_cyan": 96,
    "bright_white": 97,
}
_RESET = "\x1b[0m"


@dataclass(frozen=True)
class Glyph:
    """How a single kind (or terrain kind) is drawn.

    ``char`` is what appears in the grid; the styling fields only take effect
    when a renderer is asked for color output. ``char`` is not length-restricted
    so emoji are allowed, but note a non-single-width glyph will misalign the
    fixed-width grid.
    """

    char: str
    color: str | None = None
    background: str | None = None
    bold: bool = False

    def __post_init__(self) -> None:
        # Fail loud on an unknown color name so a mistyped theme surfaces at
        # construction/load time, not as a silent no-op during rendering.
        if self.color is not None and self.color not in _ANSI_COLORS:
            raise ValueError(f"unknown color {self.color!r}; valid colors: {sorted(_ANSI_COLORS)}")

        if self.background is not None and self.background not in _ANSI_COLORS:
            raise ValueError(f"unknown background {self.background!r}; valid colors: {sorted(_ANSI_COLORS)}")


def to_glyph(spec: object) -> Glyph:
    """Normalize a glyph spec into a ``Glyph``.

    Accepts a bare string (the char, unstyled) or a dict of ``Glyph`` fields, so
    simple themes stay simple (``door: D``) while styled ones stay explicit
    (``door: {char: D, color: red}``).
    """
    if isinstance(spec, Glyph):
        return spec

    if isinstance(spec, str):
        return Glyph(spec)

    if isinstance(spec, dict):
        return Glyph(**spec)

    raise ValueError(f"invalid glyph spec {spec!r}; expected a string or a mapping")


@dataclass
class StateRule:
    """A conditional glyph for a kind.

    When an entity's *observed* component fields match every condition in
    ``when`` (``{component_name: {field: value}}``), the entity is drawn with
    ``glyph`` instead of the kind's base glyph. ``glyph`` is pre-resolved against
    the base at load time, so a partial override (e.g. only recoloring an open
    door) already carries the base's other fields.

    Matching reads the observation, so a rule can only branch on fields the
    observer exposes; a hidden field never matches and the base glyph stands.
    """

    when: dict[str, dict[str, JsonValue]]
    glyph: Glyph


@dataclass
class Theme:
    """A reusable palette mapping entity kinds and terrain kinds to ``Glyph``s.

    Resolution for an entity is: ``kinds[kind]`` (then the first matching
    ``kind_states[kind]`` rule, if any), then ``player_glyph`` for a kind-less
    player, then ``default_glyph``. Terrain resolves through ``terrain[kind]``,
    falling back to floor for unknown terrain.
    """

    kinds: dict[str, Glyph] = field(default_factory=dict)
    terrain: dict[str, Glyph] = field(default_factory=lambda: {"floor": Glyph(".")})
    player_glyph: Glyph = field(default_factory=lambda: Glyph("@"))
    default_glyph: Glyph = field(default_factory=lambda: Glyph("o"))
    # Optional per-kind state variants, tried in order; first match wins.
    kind_states: dict[str, tuple[StateRule, ...]] = field(default_factory=dict)


DEFAULT_THEME = Theme(
    kinds={kind: Glyph(char) for kind, char in DEFAULT_KIND_GLYPHS.items()},
    terrain={kind: Glyph(char) for kind, char in DEFAULT_TERRAIN_GLYPHS.items()},
)


def _state_matches(when: dict[str, dict[str, JsonValue]], components: dict[str, dict[str, JsonValue]]) -> bool:
    """True if every (component, field, value) condition holds in the observed
    components. A condition on a field the observation doesn't carry never
    matches, so hidden state falls through to the base glyph."""
    for component_name, fields in when.items():
        observed = components.get(component_name)
        if observed is None:
            return False

        for field_name, expected in fields.items():
            if field_name not in observed or observed[field_name] != expected:
                return False

    return True


def _ansi(glyph: Glyph) -> str:
    """Wrap a glyph's char in an SGR sequence, or return it plain if unstyled."""
    codes: list[int] = []
    if glyph.bold:
        codes.append(1)

    if glyph.color is not None:
        codes.append(_ANSI_COLORS[glyph.color])

    if glyph.background is not None:
        codes.append(_ANSI_COLORS[glyph.background] + 10)

    if not codes:
        return glyph.char

    return f"\x1b[{';'.join(str(c) for c in codes)}m{glyph.char}{_RESET}"


def render_ascii(observation: Observation, *, theme: Theme | None = None, color: bool = False) -> str:
    """Render the grid as text.

    The ``theme`` picks a glyph by the entity's kind, falling back to the
    player/other defaults; terrain glyphs also come from the theme (unknown
    terrain kinds fall back to open floor). Later entities in id order win a
    shared tile, and the player is always drawn last so it stays visible.

    With ``color=False`` (default) only each glyph's ``char`` is emitted, so the
    output is plain ASCII. With ``color=True`` each cell is wrapped in ANSI SGR
    codes derived from the glyph's color/background/bold.
    """
    theme = theme or DEFAULT_THEME
    floor = theme.terrain.get("floor", Glyph("."))
    grid: list[list[Glyph]] = [
        [theme.terrain.get(observation.terrain[y][x], floor) for x in range(observation.width)]
        for y in range(observation.height)
    ]

    # Draw the player last so it stays visible when sharing a tile (e.g. an
    # opened door it is standing on).
    ordered = sorted(observation.entities, key=lambda e: (e.id == observation.player_id, e.id))
    for entity in ordered:
        if not entity.position:
            continue

        if entity.kind in theme.kinds:
            glyph = theme.kinds[entity.kind]
            for rule in theme.kind_states.get(entity.kind, ()):
                if _state_matches(rule.when, entity.components):
                    glyph = rule.glyph
                    break

        elif entity.id == observation.player_id:
            glyph = theme.player_glyph
        else:
            glyph = theme.default_glyph

        grid[entity.position.y][entity.position.x] = glyph

    render_cell = _ansi if color else (lambda g: g.char)
    return "\n".join("".join(render_cell(g) for g in row) for row in grid)


def render_text(observation: Observation) -> str:
    """Render a compact prose summary of the observation."""
    lines = [
        f"Turn {observation.turn} — {observation.width}x{observation.height} grid",
    ]
    for entity in observation.entities:
        marker = " (player)" if entity.id == observation.player_id else ""
        kind = f" [{entity.kind}]" if entity.kind else ""
        detail = f" {entity.components}" if entity.components else ""
        lines.append(f"  entity {entity.id}{marker}{kind} at {entity.position}{detail}")

    if observation.globals:
        lines.append(f"  globals: {observation.globals}")

    return "\n".join(lines)
