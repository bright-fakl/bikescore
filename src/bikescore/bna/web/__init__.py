"""bikescore web package — FastAPI API server + built React frontend.

FastAPI/uvicorn are hard dependencies of ``bikescore`` (declared in
``pyproject.toml``), so importing this package does not require an optional extra.
"""

from __future__ import annotations

from bikescore.bna.web.app import create_app

__all__ = ["create_app"]
