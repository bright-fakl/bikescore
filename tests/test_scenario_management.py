"""Scenario management — user scenarios over bundled, apply/write/delete guards."""

from __future__ import annotations

from pathlib import Path

import pytest

from bikescore_app.bna.city_config import CityConfig, load_city_config, save_city_config
from bikescore_app.bna.scenarios import (
    apply_scenario,
    delete_scenario,
    get_scenario,
    get_scenario_ruleset,
    list_scenarios,
    set_scenario_ruleset,
    write_scenario,
)

pytestmark = pytest.mark.unit


def test_bundled_default_is_listed_and_readable(tmp_path: Path) -> None:
    names = {s["name"]: s for s in list_scenarios(tmp_path)}
    assert "default" in names
    assert names["default"]["source"] == "builtin"
    assert get_scenario(tmp_path, "default") is not None


def test_user_scenario_shadows_and_is_written(tmp_path: Path) -> None:
    write_scenario(tmp_path, "custom", {"type": "sparse", "city": {"default_speed": 33}})
    text = get_scenario(tmp_path, "custom")
    assert text is not None and "33" in text
    sources = {s["name"]: s["source"] for s in list_scenarios(tmp_path)}
    assert sources["custom"] == "user"


def test_cannot_overwrite_or_delete_bundled(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        write_scenario(tmp_path, "default", {"type": "sparse"})
    with pytest.raises(ValueError):
        delete_scenario(tmp_path, "default")


def test_apply_scenario_sets_city_base(tmp_path: Path) -> None:
    city = tmp_path / "town"
    city.mkdir()
    save_city_config(city, CityConfig())
    write_scenario(tmp_path, "custom", {"type": "sparse"})
    apply_scenario(tmp_path, "custom", city)
    assert load_city_config(city).base == "custom"


def test_set_and_get_scenario_ruleset(tmp_path: Path) -> None:
    write_scenario(tmp_path, "custom", {"type": "sparse"})
    decision = {"name": "stress_segment", "passes": []}
    set_scenario_ruleset(tmp_path, "custom", "stress_segment", decision)
    assert get_scenario_ruleset(tmp_path, "custom", "stress_segment") == decision
    with pytest.raises(ValueError):
        set_scenario_ruleset(tmp_path, "custom", "bogus", decision)
