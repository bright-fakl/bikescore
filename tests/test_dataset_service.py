"""Dataset service — file-level + combination-level dedup and path resolution."""

from __future__ import annotations

from pathlib import Path

import pytest

from bikescore_app.bna.services.dataset_service import (
    DatasetNotFoundError,
    DatasetService,
)

pytestmark = pytest.mark.unit


def _register(ds: DatasetService, role: str, content_hash: str, path: str) -> object:
    return ds.register_file(
        role=role, origin="auto", vintage_tag="2026",
        local_file_path=path, content_hash=content_hash,
    )


def test_register_file_dedups_on_role_and_hash(tmp_path: Path) -> None:
    ds = DatasetService(tmp_path)
    a = _register(ds, "osm", "hash-1", "datasets/osm-1.pbf")
    b = _register(ds, "osm", "hash-1", "datasets/osm-copy.pbf")
    assert a.file_id == b.file_id  # same (role, content_hash) -> same row
    c = _register(ds, "osm", "hash-2", "datasets/osm-2.pbf")
    assert c.file_id != a.file_id


def test_find_or_create_dataset_dedups_on_combination(tmp_path: Path) -> None:
    ds = DatasetService(tmp_path)
    osm = _register(ds, "osm", "h-osm", "datasets/osm.pbf")
    boundary = _register(ds, "boundary", "h-bnd", "datasets/b.geojson")
    files = {"osm": osm.file_id, "boundary": boundary.file_id}

    d1 = ds.find_or_create_dataset(files)
    d2 = ds.find_or_create_dataset(dict(files))
    assert d1.dataset_id == d2.dataset_id  # identical combination reused

    census = _register(ds, "census", "h-cen", "datasets/c.parquet")
    d3 = ds.find_or_create_dataset({**files, "census": census.file_id})
    assert d3.dataset_id != d1.dataset_id  # a different combination is a new dataset


def test_resolve_dataset_paths_maps_roles_to_absolute_paths(tmp_path: Path) -> None:
    ds = DatasetService(tmp_path)
    osm = _register(ds, "osm", "h-osm", "datasets/osm.pbf")
    dataset = ds.find_or_create_dataset({"osm": osm.file_id})
    paths = ds.resolve_dataset_paths(dataset.dataset_id)
    assert paths == {"osm": tmp_path / "datasets/osm.pbf"}


def test_unknown_dataset_raises(tmp_path: Path) -> None:
    ds = DatasetService(tmp_path)
    with pytest.raises(DatasetNotFoundError):
        ds.get_dataset("nope")
    with pytest.raises(DatasetNotFoundError):
        ds.resolve_dataset_ref("last")  # no completed run
