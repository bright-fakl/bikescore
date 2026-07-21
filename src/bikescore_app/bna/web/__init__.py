"""bikescore-app web package — FastAPI API server + built React frontend.

FastAPI/uvicorn are hard dependencies of ``bikescore-app`` (declared in
``pyproject.toml``), so importing this package does not require an optional extra.
"""

from __future__ import annotations

from bikescore_app.bna.web.app import create_app

__all__ = ["create_app"]
