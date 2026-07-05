"""YAML scenario loader (design §14, §23).

Parses a hand-authored scenario into a fully-resolved, serializable
``GameInstance``. The map is authored as an ASCII layout plus a legend; entity
placements bind layout glyphs to reusable templates. Entity ids are assigned in
deterministic row-major scan order so instances are reproducible.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ..core.actions import ActionType
from ..core.entities import Entity
from ..core.geometry import Position
from ..core.registry import Registry, default_registry
from ..core.resolution import ConflictPolicy
from ..core.state import Cell, Grid
from ..goals.base import GoalSpec
from ..goals.rewards import RewardConfig
from ..observation.policy import ObservationConfig
from ..rules.base import RuleSpec
from .schema import DEFAULT_ACTIONS, GameInstance, InteractPolicy


SCENARIOS_DIR = Path(__file__).resolve().parent.parent / "scenarios"


def bundled_scenario_path(name: str) -> Path:
    """Path to a scenario shipped with the package (``name`` without extension)."""
    return SCENARIOS_DIR / f"{name}.yaml"


def list_bundled_scenarios() -> list[str]:
    """Names (without extension) of all scenarios shipped with the package."""
    return sorted(p.stem for p in SCENARIOS_DIR.glob("*.yaml"))


def load_bundled_scenario(name: str, *, registry: Registry | None = None) -> GameInstance:
    return load_scenario_file(bundled_scenario_path(name), registry=registry)


def resolve_scenario_path(path: str | Path) -> Path:
    """Resolve a scenario reference to a concrete file path.

    Resolution order: if ``path`` names an existing file, use it as-is;
    otherwise treat it as the name of a scenario bundled with the package
    (with or without a ``.yaml``/``.yml`` suffix); otherwise raise.
    """
    candidate = Path(path)
    if candidate.is_file():
        return candidate
    name = candidate.stem if candidate.suffix in {".yaml", ".yml"} else candidate.name
    bundled = bundled_scenario_path(name)
    if bundled.is_file():
        return bundled
    raise FileNotFoundError(
        f"scenario {str(path)!r} not found as a file or as a bundled scenario "
        f"(searched {SCENARIOS_DIR})"
    )


def load_scenario_file(path: str | Path, *, registry: Registry | None = None) -> GameInstance:
    """Load a scenario from a filesystem path or a bundled scenario name."""
    text = resolve_scenario_path(path).read_text()
    return load_scenario(yaml.safe_load(text), registry=registry)


def load_scenario(data: dict[str, Any], *, registry: Registry | None = None) -> GameInstance:
    registry = registry or default_registry()

    map_cfg = data["map"]
    legend = map_cfg.get("legend", {})
    layout = map_cfg["layout"]
    grid = _build_grid(layout, legend)

    ent_cfg = data.get("entities", {})
    templates = ent_cfg.get("templates", {})
    placements = ent_cfg.get("placements", {})
    entities = _build_entities(layout, placements, templates, registry)

    rules = tuple(RuleSpec.model_validate(r) for r in data.get("rules", []))
    goal = GoalSpec.model_validate(data["goal"])
    reward = RewardConfig.model_validate(data.get("reward", {}))
    observation = ObservationConfig.model_validate(data.get("observation", {}))
    enabled = _enabled_actions(data.get("enabled_actions"))

    return GameInstance(
        version=str(data.get("version", "1")),
        name=data.get("name", "unnamed"),
        grid=grid,
        entities=entities,
        rules=rules,
        goal=goal,
        reward=reward,
        observation=observation,
        turn_limit=int(data.get("turn_limit", 100)),
        enabled_actions=enabled,
        seed=int(data.get("seed", 0)),
        conflict_policy=ConflictPolicy(data.get("conflict_policy", "all_fail")),
        interact_policy=InteractPolicy(data.get("interact_policy", "current_then_facing")),
        player_tag=data.get("player_tag", "player"),
    )


def _build_grid(layout: list[str], legend: dict[str, Any]) -> Grid:
    height = len(layout)
    width = len(layout[0]) if height else 0
    for row in layout:
        if len(row) != width:
            raise ValueError("map layout rows must all be the same width")
    cells: list[Cell] = []
    for row in layout:
        for char in row:
            spec = legend.get(char, {})
            terrain = spec.get("terrain", "floor")
            properties = dict(spec.get("properties", {}))
            cells.append(Cell(terrain_type=terrain, properties=properties))
    return Grid(width=width, height=height, cells=tuple(cells))


def _build_entities(
    layout: list[str],
    placements: dict[str, str],
    templates: dict[str, Any],
    registry: Registry,
) -> list[Entity]:
    entities: list[Entity] = []
    next_id = 1
    for r, row in enumerate(layout):
        for c, char in enumerate(row):
            template_name = placements.get(char)
            if template_name is None:
                continue
            template = templates[template_name]
            entities.append(
                _instantiate(next_id, template_name, template, Position(row=r, col=c), registry)
            )
            next_id += 1
    return entities


def _instantiate(
    entity_id: int,
    kind: str,
    template: dict[str, Any],
    position: Position,
    registry: Registry,
) -> Entity:
    components = {}
    for comp_kind, params in template.get("components", {}).items():
        cls = registry.component_type(comp_kind)
        components[comp_kind] = cls(**(params or {}))
    return Entity(
        id=entity_id,
        kind=template.get("kind", kind),
        position=position,
        components=components,
        tags=frozenset(template.get("tags", [])),
        glyph=template.get("glyph"),
    )


def _enabled_actions(value: list[str] | None) -> tuple[ActionType, ...]:
    if value is None:
        return DEFAULT_ACTIONS
    return tuple(ActionType(v) for v in value)
