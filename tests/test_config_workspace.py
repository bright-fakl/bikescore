"""Config workspace — city-config layering, provenance, sparse diff, stage params."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from bikescore_app.bna.city_config import CityConfig, save_city_config
from bikescore_app.bna.config_resolver import (
    effective_stage_params,
    resolve_config,
    serialize_complete_config,
    sparse_config_diff,
)

pytestmark = pytest.mark.unit


def _city_with_scenario(root: Path, scenario_body: dict) -> Path:
    """Create a city pointing at a user scenario ``custom``."""
    city = root / "testville"
    city.mkdir()
    scenarios = root / "scenarios"
    scenarios.mkdir()
    (scenarios / "custom.yaml").write_text(yaml.safe_dump(scenario_body), encoding="utf-8")
    save_city_config(city, CityConfig(base="custom"))
    return city


def test_resolve_config_applies_scenario_and_records_provenance(tmp_path: Path) -> None:
    city = _city_with_scenario(tmp_path, {"type": "sparse", "city": {"default_speed": 40}})
    config, provenance = resolve_config(city)
    assert config.city.default_speed == 40
    assert provenance["city.default_speed"] == "scenario:custom"


def test_city_overrides_layer_over_scenario(tmp_path: Path) -> None:
    city = _city_with_scenario(tmp_path, {"type": "sparse", "city": {"default_speed": 40}})
    save_city_config(city, CityConfig(base="custom", overrides={"city": {"default_speed": 25}}))
    config, provenance = resolve_config(city)
    assert config.city.default_speed == 25  # city override wins over scenario
    assert provenance["city.default_speed"] == "city"


def test_run_set_overrides_win_and_are_coerced(tmp_path: Path) -> None:
    city = _city_with_scenario(tmp_path, {"type": "sparse", "city": {"default_speed": 40}})
    config, provenance = resolve_config(city, run_set={"city.default_speed": "55"})
    assert config.city.default_speed == 55  # "--set" string coerced to int
    assert provenance["city.default_speed"] == "--set"


def test_run_scenario_replaces_city_scenario(tmp_path: Path) -> None:
    root = tmp_path
    city = _city_with_scenario(root, {"type": "sparse", "city": {"default_speed": 40}})
    (root / "scenarios" / "other.yaml").write_text(
        yaml.safe_dump({"type": "sparse", "city": {"default_speed": 15}}), encoding="utf-8"
    )
    config, _ = resolve_config(city, run_scenarios=["other"])
    assert config.city.default_speed == 15


def test_sparse_diff_round_trips_through_resolve(tmp_path: Path) -> None:
    city = _city_with_scenario(tmp_path, {"type": "sparse", "city": {"default_speed": 40}})
    config, _ = resolve_config(city)
    diff = sparse_config_diff(config)
    # the one non-default scalar shows up in the sparse delta
    assert diff.get("city", {}).get("default_speed") == 40


def test_effective_stage_params_covers_requested_stages(tmp_path: Path) -> None:
    city = _city_with_scenario(tmp_path, {"type": "sparse"})
    config, _ = resolve_config(city)
    params = effective_stage_params(config, ["parse", "stress"])
    assert set(params) == {"parse", "stress"}


def test_serialize_complete_config_is_reexported_from_core(tmp_path: Path) -> None:
    from bikescore.config import BNAConfig

    body = serialize_complete_config(BNAConfig.with_defaults())
    assert "config" in body and "rule_sets" in body
