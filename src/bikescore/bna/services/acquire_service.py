"""Acquire service — wrap core ``acquire_city`` and register the result as a Dataset.

Core's ``acquire_city`` is the DB-free downloader: it writes content-addressed role
files (``{role}-{hash}{ext}``) into a directory and returns ``{role: path}``. The SQLite
``DataFile`` / ``Dataset`` registration (the "system of record" half) was deliberately
left out of the core (index §2 / §4-B4) and lives here: each returned file is registered
(with file-level dedup on ``(role, content_hash)``) and combined into a ``Dataset``.

``base_dataset=None`` means "continue from the most recent dataset if one exists, else
start fresh" — never pass the literal ``"last"`` (that raises on a city with no prior
dataset; memory ``feedback-phase27b``).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from bikescore.bna.dataset_store import sha256_file
from bikescore.bna.services.dataset_service import DatasetNotFoundError, DatasetService

if TYPE_CHECKING:
    from bikescore_bna import InputProvider

    from bikescore.bna.models import Dataset


class AcquireService:
    """Download regional/city data (core ``acquire_city``) and register it as a Dataset."""

    def __init__(self, city_dir: Path, pbf_cache_dir: Path | None = None) -> None:
        self.city_dir = Path(city_dir)
        self._pbf_cache_dir = pbf_cache_dir

    def acquire(
        self,
        base_dataset: str | None = None,
        name: str | None = None,
        description: str | None = None,
        force: bool = False,
        provider: InputProvider | None = None,
    ) -> Dataset:
        """Acquire all inputs for this city and register them as a new Dataset.

        Wraps core ``acquire_city`` (US census/LODES provider by default; a custom
        ``provider`` overrides it), registers each returned file as a ``DataFile`` (file-
        level dedup), then builds a dataset combination on top of ``base_dataset`` (or
        the most recent dataset when ``base_dataset is None``).
        """
        from bikescore_bna import acquire_city
        from bikescore_bna.city import load_city

        city = load_city(self.city_dir)
        datasets_dir = self.city_dir / "datasets"
        datasets_dir.mkdir(parents=True, exist_ok=True)

        paths = acquire_city(
            city,
            out_dir=datasets_dir,
            pbf_cache_dir=self._pbf_cache_dir,
            force=force,
            provider=provider,
        )

        ds_service = DatasetService(self.city_dir)
        vintage = datetime.now(tz=UTC).date().isoformat()
        new_files: dict[str, str] = {}
        for role, path in paths.items():
            path = Path(path)
            content_hash = sha256_file(path)
            size_mb = round(path.stat().st_size / 1e6, 3)
            data_file = ds_service.register_file(
                role=role,
                origin="auto",
                vintage_tag=vintage,
                local_file_path=str(path.relative_to(self.city_dir)),
                content_hash=content_hash,
                size_mb=size_mb,
            )
            new_files[role] = data_file.file_id

        if base_dataset is not None:
            base_files = ds_service.resolve_dataset_ref(base_dataset).files
        else:
            try:
                base_files = ds_service.resolve_dataset_ref("last").files
            except DatasetNotFoundError:
                base_files = {}

        combined_files = {**base_files, **new_files}
        return ds_service.find_or_create_dataset(
            combined_files, name=name, description=description
        )
