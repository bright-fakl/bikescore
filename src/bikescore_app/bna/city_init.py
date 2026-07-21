"""Scaffold a new city directory with all required structure."""

from __future__ import annotations

from pathlib import Path

from bikescore.city import CityIdentity, save_city

from bikescore_app.bna.city_config import CityConfig, save_city_config
from bikescore_app.bna.state_speeds import default_speeds_for_region
from bikescore_app.engine.db import create_schema

_SCHEMA_VERSION_MARKER = "1\n"


def scaffold_city(
    project_root: Path,
    name: str,
    slug: str,
    region: str,
    country: str,
    fips_code: str | None = None,
    timezone: str | None = None,
) -> Path:
    """Create the city directory structure under project_root.

    Layout created:
      <project_root>/<slug>/
        city.toml          (pure identity: name/region/FIPS)
        bikescore.yaml      (scenario, dataset, scalar overrides)
        .bikescore/metadata.db
        datasets/
        outputs/

    Also ensures <project_root>/.bikescore/schema_version exists.

    bikescore.yaml is seeded to point at the bundled ``default`` scenario, an empty
    dataset (set later via 'bikescore dataset set' / --dataset), and city/state
    default speeds derived from the city's region (a locale fact, design-review §2.4).

    Returns the city directory path.
    Raises FileExistsError if slug directory already exists.
    """
    project_bikescore_dir = project_root / ".bikescore"
    if project_bikescore_dir.is_file():
        raise FileExistsError(
            f"{project_bikescore_dir} exists as a file, not a directory. "
            "Remove or rename it and retry."
        )

    city_dir = project_root / slug
    if city_dir.exists():
        raise FileExistsError(f"City directory already exists: {city_dir}")

    city_dir.mkdir(parents=True)

    # Write city.toml (identity only)
    city = CityIdentity(
        name=name,
        slug=slug,
        region=region,
        country=country,
        fips_code=fips_code,
        timezone=timezone,
    )
    save_city(city_dir, city)

    # Create SQLite metadata DB with schema
    db_path = city_dir / ".bikescore" / "metadata.db"
    create_schema(db_path)

    # Seed bikescore.yaml: foundation + locale speed defaults
    city_default_speed, state_default_speed = default_speeds_for_region(region)
    save_city_config(
        city_dir,
        CityConfig(
            base="default",
            dataset=None,
            overrides={
                "city": {
                    "default_speed": city_default_speed,
                    "state_default_speed": state_default_speed,
                }
            },
        ),
    )

    # Empty standard directories
    (city_dir / "datasets").mkdir()
    (city_dir / "outputs").mkdir()

    # Project-level schema version marker
    project_bikescore_dir.mkdir(exist_ok=True)
    version_file = project_bikescore_dir / "schema_version"
    if not version_file.exists():
        version_file.write_text(_SCHEMA_VERSION_MARKER, encoding="utf-8")

    return city_dir
