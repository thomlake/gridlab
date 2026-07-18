"""Load a runnable ``Game`` from a YAML level description.

A level is authored as an ASCII ``grid`` plus a ``legend`` mapping symbols to
*recipes* (named entity templates). Common types have built-in recipes and a
default legend that matches the renderer's ``DEFAULT_THEME``. Anything a single
grid cell can't express — positionless (logical) entities, two entities sharing
a tile, or entities that reference each other (switch targets/groups) — is
written in an explicit ``entities`` list.

The loader deliberately fails loud: an unknown symbol, component, mechanic, or
goal, an unresolved entity reference, or a malformed grid raises immediately
rather than producing a half-built world.
"""

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from gridlab.engine import Game
from gridlab.entity import Entity, Health, Kind, Solid
from gridlab.goals import (
    CompositeGoal,
    EntityAtGoal,
    Goal,
    PlayerDeathFail,
    ReachExitGoal,
)
from gridlab.mechanics.hazard import Hazard, HazardMechanic
from gridlab.mechanics.keydoor import Door, Key, Keyring, KeyDoorMechanic
from gridlab.mechanics.mirror import Mirror, MirrorMechanic
from gridlab.mechanics.patrol import Patrol, PatrolMechanic, Schedule
from gridlab.mechanics.push import CanPush, Pushable, PushMechanic
from gridlab.mechanics.switch import (
    AllActiveGroup,
    OrderedSwitchGroup,
    Switch,
    SwitchGroupMechanic,
    SwitchMechanic,
    SwitchTarget,
)
from gridlab.observer import Observer
from gridlab.render import DEFAULT_KIND_GLYPHS, DEFAULT_TERRAIN_GLYPHS
from gridlab.types import Axis, Direction, EntityId, Position
from gridlab.world import WorldState, make_terrain


# --- Config schema ----------------------------------------------------------
#
# These dataclasses ARE the authoritative level format: their fields enumerate
# every valid key, so the schema is discoverable and typo-safe rather than being
# implied by string lookups scattered through the loader. A YAML file is parsed
# into a plain dict and then validated into a LevelConfig; a level can equally be
# built directly in Python (LevelConfig(grid="@.E", goal=...)).
#
# The inherently open/recursive parts stay as plain structured data, documented
# on each field: per-component kwargs (`components`), the `{Name: args}` mechanic
# and goal specs, and polymorphic legend values. Their names are validated
# against the registries at build time, so a bad name still fails loud.


def _reject_unknown_keys(data: object, allowed: set[str], label: str) -> dict:
    if not isinstance(data, dict):
        raise ValueError(f"{label} config must be a mapping, got {type(data).__name__}")
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"unknown {label} config key(s): {sorted(unknown)}")
    return data


@dataclass
class RecipeConfig:
    """A named entity template: an identity ``kind`` plus default components."""

    kind: str | None = None
    # component name -> kwargs (e.g. {"Door": {"key_type": "red"}}).
    components: dict[str, dict] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: object) -> "RecipeConfig":
        data = _reject_unknown_keys(data, {"kind", "components"}, "recipe")
        return cls(kind=data.get("kind"), components=data.get("components") or {})


@dataclass
class EntityConfig:
    """An explicit entity (positionless, co-located, named, or custom-arg)."""

    kind: str | None = None
    recipe: str | None = None
    name: str | None = None  # referenceable by switch targets/groups
    position: list[int] | str | None = None  # [x, y], a marker, or None/omitted (no position)
    components: dict[str, dict] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: object) -> "EntityConfig":
        data = _reject_unknown_keys(
            data, {"kind", "recipe", "name", "position", "components"}, "entity"
        )
        return cls(
            kind=data.get("kind"),
            recipe=data.get("recipe"),
            name=data.get("name"),
            position=data.get("position"),
            components=data.get("components") or {},
        )


@dataclass
class ObserverConfig:
    """What the agent is allowed to see (mirrors Observer's constructor)."""

    component_fields: dict[str, list[str]] = field(default_factory=dict)
    expose_globals: list[str] = field(default_factory=list)
    local_radius: int | None = None

    @classmethod
    def from_dict(cls, data: object) -> "ObserverConfig":
        data = _reject_unknown_keys(
            data, {"component_fields", "expose_globals", "local_radius"}, "observer"
        )
        return cls(
            component_fields=data.get("component_fields") or {},
            expose_globals=data.get("expose_globals") or [],
            local_radius=data.get("local_radius"),
        )


@dataclass
class LevelConfig:
    """The full level format. Every valid top-level key is a field here."""

    grid: str = ""
    size: list[int] | None = None  # [width, height]; inferred from grid if None
    # symbol -> recipe name (str) or {terrain|marker|recipe|kind: ...}.
    legend: dict[str, object] = field(default_factory=dict)
    recipes: dict[str, RecipeConfig] = field(default_factory=dict)
    entities: list[EntityConfig] = field(default_factory=list)
    mechanics: list[object] = field(default_factory=list)  # "Name" or {Name: {args}}
    goal: object | None = None  # {GoalName: {args}} ({CompositeGoal: [sub-goals]})
    observer: ObserverConfig | None = None
    seed: int | None = None
    max_world_waves: int | None = None
    globals: dict[str, object] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: object) -> "LevelConfig":
        data = _reject_unknown_keys(
            data,
            {
                "grid", "size", "legend", "recipes", "entities", "mechanics",
                "goal", "observer", "seed", "max_world_waves", "globals",
            },
            "level",
        )
        observer = data.get("observer")
        return cls(
            grid=data.get("grid", ""),
            size=data.get("size"),
            legend=data.get("legend") or {},
            recipes={
                name: RecipeConfig.from_dict(r) for name, r in (data.get("recipes") or {}).items()
            },
            entities=[EntityConfig.from_dict(e) for e in (data.get("entities") or [])],
            mechanics=data.get("mechanics") or [],
            goal=data.get("goal"),
            observer=ObserverConfig.from_dict(observer) if observer is not None else None,
            seed=data.get("seed"),
            max_world_waves=data.get("max_world_waves"),
            globals=data.get("globals") or {},
        )


# --- Registries -------------------------------------------------------------

# Name → component class. Used to resolve component names in recipes, in the
# observer policy, and in switch targets (SwitchTarget.component).
COMPONENT_TYPES: dict[str, type] = {
    "Kind": Kind,
    "Solid": Solid,
    "Health": Health,
    "Pushable": Pushable,
    "CanPush": CanPush,
    "Key": Key,
    "Keyring": Keyring,
    "Door": Door,
    "Hazard": Hazard,
    "Patrol": Patrol,
    "Schedule": Schedule,
    "Mirror": Mirror,
    "Switch": Switch,
    "AllActiveGroup": AllActiveGroup,
    "OrderedSwitchGroup": OrderedSwitchGroup,
}


@dataclass
class _ResolveContext:
    """Entity name → id map, available once all ids are assigned (pass two)."""

    names: dict[str, EntityId]

    def resolve_id(self, ref: object) -> EntityId:
        if isinstance(ref, bool):  # bool is an int subclass; reject it explicitly
            raise ValueError(f"invalid entity reference {ref!r}")
        if isinstance(ref, int):
            return ref
        if isinstance(ref, str):
            if ref not in self.names:
                raise ValueError(f"unknown entity reference {ref!r}")
            return self.names[ref]

        raise ValueError(f"invalid entity reference {ref!r}")


def _component_type(name: str) -> type:
    if name not in COMPONENT_TYPES:
        raise ValueError(f"unknown component {name!r}")
    return COMPONENT_TYPES[name]


def _build_switch_target(spec: dict, ctx: _ResolveContext) -> SwitchTarget:
    return SwitchTarget(
        target_id=ctx.resolve_id(spec["target"]),
        component=_component_type(spec["component"]),
        field=spec["field"],
        value_when_active=spec["value_when_active"],
        value_when_inactive=spec["value_when_inactive"],
    )


def _build_targets(specs: object, ctx: _ResolveContext) -> tuple[SwitchTarget, ...]:
    return tuple(_build_switch_target(s, ctx) for s in specs)


def _simple(cls: type) -> Callable[[dict, _ResolveContext], object]:
    """Builder for components whose YAML kwargs map straight onto the dataclass."""
    return lambda spec, ctx: cls(**spec)


def _build_can_push(spec: dict, ctx: _ResolveContext) -> CanPush:
    return CanPush(allowed_classes=frozenset(spec["allowed_classes"]))


def _build_patrol(spec: dict, ctx: _ResolveContext) -> Patrol:
    kwargs = dict(spec)
    kwargs["direction"] = Direction[kwargs["direction"]]
    return Patrol(**kwargs)


def _build_mirror(spec: dict, ctx: _ResolveContext) -> Mirror:
    kwargs = dict(spec)
    kwargs["axis"] = Axis[kwargs["axis"]]
    return Mirror(**kwargs)


def _build_switch(spec: dict, ctx: _ResolveContext) -> Switch:
    kwargs = dict(spec)
    if "targets" in kwargs:
        kwargs["targets"] = _build_targets(kwargs["targets"], ctx)
    return Switch(**kwargs)


def _build_all_active(spec: dict, ctx: _ResolveContext) -> AllActiveGroup:
    kwargs = dict(spec)
    kwargs["members"] = tuple(ctx.resolve_id(m) for m in kwargs["members"])
    if "targets" in kwargs:
        kwargs["targets"] = _build_targets(kwargs["targets"], ctx)
    return AllActiveGroup(**kwargs)


def _build_ordered_group(spec: dict, ctx: _ResolveContext) -> OrderedSwitchGroup:
    kwargs = dict(spec)
    kwargs["sequence"] = tuple(ctx.resolve_id(s) for s in kwargs["sequence"])
    if "targets" in kwargs:
        kwargs["targets"] = _build_targets(kwargs["targets"], ctx)
    return OrderedSwitchGroup(**kwargs)


# Name → builder(spec, ctx) → component instance. Most pass kwargs straight
# through; the rest coerce enums, frozensets, or entity references.
COMPONENT_BUILDERS: dict[str, Callable[[dict, _ResolveContext], object]] = {
    "Kind": _simple(Kind),
    "Solid": _simple(Solid),
    "Health": _simple(Health),
    "Pushable": _simple(Pushable),
    "CanPush": _build_can_push,
    "Key": _simple(Key),
    "Keyring": _simple(Keyring),
    "Door": _simple(Door),
    "Hazard": _simple(Hazard),
    "Patrol": _build_patrol,
    "Schedule": _simple(Schedule),
    "Mirror": _build_mirror,
    "Switch": _build_switch,
    "AllActiveGroup": _build_all_active,
    "OrderedSwitchGroup": _build_ordered_group,
}

# Name → mechanic class. All built-ins take no constructor arguments today, but
# ``{Name: {args}}`` is accepted so a future mechanic can be parameterized.
MECHANIC_REGISTRY: dict[str, type] = {
    "PushMechanic": PushMechanic,
    "HazardMechanic": HazardMechanic,
    "KeyDoorMechanic": KeyDoorMechanic,
    "SwitchMechanic": SwitchMechanic,
    "SwitchGroupMechanic": SwitchGroupMechanic,
    "PatrolMechanic": PatrolMechanic,
    "MirrorMechanic": MirrorMechanic,
}


# --- Default recipes and legend --------------------------------------------
#
# Recipes are named entity templates: a ``kind`` (its identity, stamped as a
# Kind component) plus default component specs. Component specs use the same
# shape as YAML overrides (plain scalars), so recipe defaults and level
# overrides merge uniformly and every builder does its own coercion.

DEFAULT_RECIPES: dict[str, dict] = {
    "player": {"kind": "player", "components": {"Solid": {}}},
    "block": {"kind": "block", "components": {"Solid": {}, "Pushable": {}}},
    # A default door opens freely (key_type None); typed doors override key_type.
    "door": {"kind": "door", "components": {"Solid": {}, "Door": {"key_type": None}}},
    "key": {"kind": "key", "components": {"Key": {"key_type": "key"}}},
    "spikes": {"kind": "spikes", "components": {"Hazard": {"damage": 1}}},
    "patrol": {
        "kind": "patrol",
        "components": {"Solid": {}, "Patrol": {"direction": "WEST"}},
    },
}

# Derived from the same tables the renderer uses, so the default legend and
# DEFAULT_THEME cannot drift. Recipe names equal their kind names.
DEFAULT_LEGEND: dict[str, object] = {
    DEFAULT_TERRAIN_GLYPHS["wall"]: {"terrain": "wall"},
    DEFAULT_TERRAIN_GLYPHS["floor"]: {"terrain": "floor"},
    "E": {"marker": "exit"},
}
for _kind, _glyph in DEFAULT_KIND_GLYPHS.items():
    DEFAULT_LEGEND[_glyph] = _kind


# --- Spec helpers -----------------------------------------------------------

def _merge_components(base: dict, override: dict) -> dict:
    """Merge component specs one level deep: matching components merge kwargs."""
    result = {name: dict(spec or {}) for name, spec in base.items()}
    for name, spec in override.items():
        if name in result:
            result[name].update(spec or {})
        else:
            result[name] = dict(spec or {})

    return result


def _resolve_recipe(name: str, recipes: dict[str, dict]) -> dict:
    if name not in recipes:
        raise ValueError(f"unknown recipe {name!r}")
    return recipes[name]


def _single_item(spec: object) -> tuple[str, object]:
    """Unwrap the ``{Name: args}`` form used for mechanics and goals."""
    if isinstance(spec, str):
        return spec, {}
    if isinstance(spec, dict) and len(spec) == 1:
        name, args = next(iter(spec.items()))
        return name, args

    raise ValueError(f"expected a single-key mapping or a name, got {spec!r}")


def _resolve_position(value: object, markers: dict[str, Position]) -> Position:
    """A position arg is either ``[x, y]`` coordinates or a named grid marker."""
    if isinstance(value, str):
        if value not in markers:
            raise ValueError(f"unknown marker {value!r}")
        return markers[value]
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return Position(int(value[0]), int(value[1]))

    raise ValueError(f"invalid position {value!r}")


# --- World assembly ---------------------------------------------------------

@dataclass
class _Blueprint:
    position: Position | None
    kind: str | None
    components: dict[str, dict]
    name: str | None


@dataclass
class LoadedWorld:
    world: WorldState
    markers: dict[str, Position]
    names: dict[str, EntityId]


@dataclass
class LoadedGame:
    """A built game plus the observer its level config specified. The observer
    is separate from the Game (the caller applies it to ``game.state``); it is
    returned here because observation policy is part of the level."""

    game: Game
    observer: Observer | None


def _grid_dimensions(size: list[int] | None, rows: list[str]) -> tuple[int, int]:
    if size is not None:
        width, height = int(size[0]), int(size[1])
        if len(rows) != height:
            raise ValueError(f"grid has {len(rows)} rows but size height is {height}")
        return width, height

    return max((len(r) for r in rows), default=0), len(rows)


def _normalize_legend_value(value: object, recipes: dict[str, dict]) -> tuple[str, object]:
    """Return a tagged entry: ('terrain', kind) / ('marker', name) / ('recipe', def)."""
    if isinstance(value, str):
        return "recipe", _resolve_recipe(value, recipes)
    if isinstance(value, dict):
        if "terrain" in value:
            return "terrain", value["terrain"]
        if "marker" in value:
            return "marker", value["marker"]
        if "recipe" in value:
            base = _resolve_recipe(value["recipe"], recipes)
            merged = _merge_components(base["components"], value.get("components", {}))
            return "recipe", {"kind": base["kind"], "components": merged}
        if "kind" in value:
            return "recipe", {"kind": value["kind"], "components": value.get("components", {})}

    raise ValueError(f"invalid legend entry {value!r}")


def load_world(config: LevelConfig) -> LoadedWorld:
    """Build a ``WorldState`` from a config, plus its markers and names."""
    legend: dict[str, object] = dict(DEFAULT_LEGEND)
    legend.update(config.legend)

    recipes = copy.deepcopy(DEFAULT_RECIPES)
    for name, override in config.recipes.items():
        base = recipes.get(name, {"kind": name, "components": {}})
        recipes[name] = {
            "kind": override.kind or base["kind"],
            "components": _merge_components(base.get("components", {}), override.components),
        }

    rows = config.grid.split("\n")
    while rows and rows[-1] == "":
        rows.pop()
    width, height = _grid_dimensions(config.size, rows)

    walls: list[Position] = []
    markers: dict[str, Position] = {}
    blueprints: list[_Blueprint] = []

    for y, row in enumerate(rows):
        for x, char in enumerate(row):
            if char == " ":
                continue  # blank cell = open floor
            if x >= width:
                raise ValueError(f"grid row {y} is wider than {width}")

            if char not in legend:
                raise ValueError(f"grid symbol {char!r} at ({x}, {y}) is not in the legend")

            tag, payload = _normalize_legend_value(legend[char], recipes)
            if tag == "terrain":
                if payload == "wall":
                    walls.append(Position(x, y))
                elif payload != "floor":
                    raise ValueError(f"unsupported terrain kind {payload!r}")
            elif tag == "marker":
                markers[payload] = Position(x, y)
            else:  # recipe
                blueprints.append(
                    _Blueprint(Position(x, y), payload["kind"], dict(payload["components"]), None)
                )

    for spec in config.entities:
        recipe_name = spec.recipe or (spec.kind if spec.kind in recipes else None)
        if recipe_name is not None:
            base = _resolve_recipe(recipe_name, recipes)
            kind = spec.kind or base["kind"]
            components = _merge_components(base["components"], spec.components)
        else:
            kind = spec.kind
            components = dict(spec.components)

        position = _resolve_position(spec.position, markers) if spec.position is not None else None
        blueprints.append(_Blueprint(position, kind, components, spec.name))

    # Pass one: assign ids (grid entities first, in row order, then the list)
    # and build the name → id map so references can resolve in pass two.
    names: dict[str, EntityId] = {}
    for eid, bp in enumerate(blueprints, start=1):
        if bp.name is not None:
            if bp.name in names:
                raise ValueError(f"duplicate entity name {bp.name!r}")
            names[bp.name] = eid

    ctx = _ResolveContext(names)

    # Pass two: build components (entity references now resolvable).
    entities: dict[EntityId, Entity] = {}
    player_ids: list[EntityId] = []
    for eid, bp in enumerate(blueprints, start=1):
        components: dict[type, object] = {}
        if bp.kind is not None and "Kind" not in bp.components:
            components[Kind] = Kind(bp.kind)

        for cname, cspec in bp.components.items():
            if cname not in COMPONENT_BUILDERS:
                raise ValueError(f"unknown component {cname!r}")
            components[_component_type(cname)] = COMPONENT_BUILDERS[cname](cspec or {}, ctx)

        entities[eid] = Entity(eid, bp.position, components)
        if bp.kind == "player":
            player_ids.append(eid)

    if len(player_ids) != 1:
        raise ValueError(f"expected exactly one 'player' entity, found {len(player_ids)}")

    world = WorldState(
        width=width,
        height=height,
        terrain=make_terrain(width, height, walls),
        entities=entities,
        player_id=player_ids[0],
        globals=dict(config.globals),
    )
    return LoadedWorld(world, markers, names)


# --- Mechanics, goals, observer ---------------------------------------------

def _build_mechanic(spec: object):
    name, args = _single_item(spec)
    if name not in MECHANIC_REGISTRY:
        raise ValueError(f"unknown mechanic {name!r}")
    return MECHANIC_REGISTRY[name](**(args or {}))


def _build_goal(spec: object, loaded: LoadedWorld) -> Goal:
    name, args = _single_item(spec)
    if name == "CompositeGoal":
        # CompositeGoal's argument is a list of sub-goal specs.
        return CompositeGoal([_build_goal(g, loaded) for g in args])

    args = args or {}
    if name == "ReachExitGoal":
        return ReachExitGoal(
            _resolve_position(args["exit"], loaded.markers), reward=args.get("reward", 1.0)
        )
    if name == "EntityAtGoal":
        return EntityAtGoal(
            _ResolveContext(loaded.names).resolve_id(args["entity"]),
            _resolve_position(args["target"], loaded.markers),
            reward=args.get("reward", 1.0),
        )
    if name == "PlayerDeathFail":
        return PlayerDeathFail(penalty=args.get("penalty", -1.0))

    raise ValueError(f"unknown goal {name!r}")


def _build_observer(config: ObserverConfig) -> Observer:
    component_fields = {
        _component_type(name): tuple(fields) for name, fields in config.component_fields.items()
    }
    return Observer(
        component_fields=component_fields,
        expose_globals=tuple(config.expose_globals),
        local_radius=config.local_radius,
    )


def parse_config(source: str | Path) -> LevelConfig:
    """Parse a YAML level file or string into a validated ``LevelConfig``."""
    if isinstance(source, Path):
        text = source.read_text()
    elif isinstance(source, str):
        # A single-line string that names an existing file is read as a path;
        # anything else is treated as YAML text directly.
        text = Path(source).read_text() if "\n" not in source and Path(source).is_file() else source
    else:
        raise TypeError(f"source must be a path or YAML string, got {type(source)}")

    return LevelConfig.from_dict(yaml.safe_load(text))


def build_game(config: LevelConfig) -> LoadedGame:
    """Build a game (plus its observer) from a ``LevelConfig`` (no YAML involved)."""
    loaded = load_world(config)

    mechanics = [_build_mechanic(m) for m in config.mechanics]

    if config.goal is None:
        raise ValueError("level config must define a 'goal'")
    goal = _build_goal(config.goal, loaded)

    observer = _build_observer(config.observer) if config.observer is not None else None

    kwargs: dict[str, object] = {}
    if config.seed is not None:
        kwargs["seed"] = config.seed
    if config.max_world_waves is not None:
        kwargs["max_world_waves"] = config.max_world_waves

    game = Game(loaded.world, mechanics=mechanics, goal=goal, **kwargs)
    return LoadedGame(game=game, observer=observer)


def load_game(source: str | Path) -> LoadedGame:
    """Load a game (plus its observer) from a YAML level file or string."""
    return build_game(parse_config(source))
