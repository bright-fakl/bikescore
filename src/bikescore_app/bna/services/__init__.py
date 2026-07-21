"""Workspace service layer — run / stage / dataset / acquire / maintenance / validation.

Each service is a thin, stateless facade over one city's ``metadata.db`` (run store +
dataset store) and the ``engine`` substrate, re-pointed onto the core ``bikescore``
algorithm via the plugin record. Services live under ``bna/`` (the BNA shell); they may
import ``engine/`` and ``bikescore`` but never the reverse.
"""

from bikescore_app.bna.services.acquire_service import AcquireService
from bikescore_app.bna.services.dataset_service import (
    DataFileNotFoundError,
    DatasetInUseError,
    DatasetNotFoundError,
    DatasetProtectedError,
    DatasetService,
)
from bikescore_app.bna.services.maintenance_service import MaintenanceService
from bikescore_app.bna.services.run_service import (
    RunNotFoundError,
    RunProtectedError,
    RunService,
)
from bikescore_app.bna.services.stage_service import StageNotFoundError, StageService
from bikescore_app.bna.services.validation_service import ValidationService

__all__ = [
    "AcquireService",
    "DataFileNotFoundError",
    "DatasetInUseError",
    "DatasetNotFoundError",
    "DatasetProtectedError",
    "DatasetService",
    "MaintenanceService",
    "RunNotFoundError",
    "RunProtectedError",
    "RunService",
    "StageNotFoundError",
    "StageService",
    "ValidationService",
]
