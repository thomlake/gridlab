from __future__ import annotations

import pytest

from gridlab.config.loader import (
    bundled_scenario_path,
    load_scenario_file,
    resolve_scenario_path,
)

BUNDLED = "switch_door_patrol"


def test_resolves_bundled_by_name():
    assert resolve_scenario_path(BUNDLED) == bundled_scenario_path(BUNDLED)


def test_resolves_bundled_by_name_with_extension():
    assert resolve_scenario_path(f"{BUNDLED}.yaml") == bundled_scenario_path(BUNDLED)


def test_prefers_existing_file_over_bundled_name(tmp_path):
    path = tmp_path / f"{BUNDLED}.yaml"
    path.write_text(bundled_scenario_path(BUNDLED).read_text())
    assert resolve_scenario_path(path) == path


def test_missing_reference_raises():
    with pytest.raises(FileNotFoundError):
        resolve_scenario_path("no_such_scenario")


def test_load_scenario_file_accepts_bundled_name():
    assert load_scenario_file(BUNDLED).name == load_scenario_file(bundled_scenario_path(BUNDLED)).name
