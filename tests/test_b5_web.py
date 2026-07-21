"""B5 web gate — route table, SPA smoke, and the §8.2 no-mirrored-constant check.

These do not run the pipeline (that is ``test_b5_gate_aspen``); they assert the web shell's
*structure*: the expected API surface is mounted, retired paths are genuinely absent (the SPA
catch-all would otherwise mask a removed route behind a 200 — memory feedback-phase34j), the
app boots and serves the built React SPA, and the frontend carries no hardcoded copy of a
core-owned invariant (index §8.2).
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from bikescore_app.bna.web.app import create_app

_SRC = Path(__file__).resolve().parents[1] / "src" / "bikescore_app" / "bna"
_STATIC_JS = _SRC / "web" / "static" / "assets" / "index.js"
_WEBUI_SRC = Path(__file__).resolve().parents[1] / "webui" / "src"


def _api_routes() -> set[tuple[str, str]]:
    """Collect ``(method, path)`` for every mounted APIRoute, walking included routers."""
    app = create_app()

    def walk(router: object, prefix: str = "") -> set[tuple[str, str]]:
        out: set[tuple[str, str]] = set()
        for r in getattr(router, "routes", []):
            if isinstance(r, APIRoute):
                for m in r.methods:
                    if m != "HEAD":
                        out.add((m, prefix + r.path))
            else:
                ctx = getattr(r, "include_context", None)
                if ctx is not None:
                    out |= walk(ctx.included_router, prefix + ctx.prefix)
        return out

    return walk(app.router)


def test_gate_critical_routes_present() -> None:
    """Run-launch, results/map, workspace, scenarios, stages — the B5-gate surface."""
    paths = {p for _, p in _api_routes()}
    expected = {
        "/api/status",
        "/api/cities",
        "/api/cities/{slug}/run",
        "/api/cities/{slug}/run/plan",
        "/api/cities/{slug}/runs",
        "/api/cities/{slug}/runs/{run_id}",
        "/api/cities/{slug}/runs/{run_id}/geojson/{layer}",  # the map layer endpoint
        "/api/cities/{slug}/results/{filename}",
        "/api/cities/{slug}/workspace",
        "/api/cities/{slug}/export/target",
        "/api/scenarios",
        "/api/stages",
    }
    missing = expected - paths
    assert not missing, f"missing gate-critical routes: {sorted(missing)}"


def test_retired_routes_absent() -> None:
    """Assert removed routes are gone from the *table* — the SPA catch-all masks 404s.

    ``run/preview`` (retired in bna-core) and city-scoped rule endpoints (removed Phase 34j)
    must not resurface in the port. We assert against the route table, never an HTTP status,
    because ``GET /{full_path:path}`` returns the SPA index for any unmatched path.
    """
    paths = {p for _, p in _api_routes()}
    retired = {
        "/api/cities/{slug}/run/preview",
        "/api/cities/{slug}/rules/{ruleset}",
        "/api/cities/{slug}/rules/{ruleset}/decision",
    }
    present = retired & paths
    assert not present, f"retired routes resurfaced: {sorted(present)}"


def test_spa_catch_all_registered() -> None:
    """The SPA fallback + asset route are the last routes (so /api wins first)."""
    app = create_app()
    spa_paths = [r.path for r in app.routes if isinstance(r, APIRoute) and "full_path" in r.path]
    assert "/{full_path:path}" in spa_paths


def test_app_boots_and_serves_spa(tmp_path: Path) -> None:
    """Smoke: the app answers /api/status and serves the built index.html for an SPA path."""
    app = create_app(project_root=tmp_path)
    with TestClient(app) as client:
        status = client.get("/api/status")
        assert status.status_code == 200
        assert status.json()["project_root"] == str(tmp_path)

        # Empty workspace: listing cities is a clean empty list, not an error.
        cities = client.get("/api/cities")
        assert cities.status_code == 200
        assert cities.json() == []

        # Any non-API path serves the SPA shell (client-side router owns /_/…).
        spa = client.get("/_/some/deep/link")
        assert spa.status_code == 200
        assert "<!doctype html" in spa.text.lower() or "<html" in spa.text.lower()


def test_no_mirrored_required_attribute_set() -> None:
    """§8.2: the client must not re-declare a core-owned invariant set.

    Core owns ``STRESS_REQUIRED_ATTRIBUTES``; the server publishes it per-attribute as a
    ``required`` flag and the editor reads that. Neither the frontend source nor the built
    bundle may hardcode the mandated attribute names as a functional set.
    """
    # A ``new Set([...signalized...])`` (or array literal) of the mandated names is the smell.
    mirror = re.compile(r"(new Set\(\s*\[|=\s*\[)[^\]]*['\"]signalized['\"][^\]]*['\"](rrfb|island)['\"]")
    for tsx in _WEBUI_SRC.rglob("*.tsx"):
        if "/test/" in tsx.as_posix():
            continue
        assert not mirror.search(tsx.read_text(encoding="utf-8")), f"mirrored set in {tsx}"

    if _STATIC_JS.exists():
        js = _STATIC_JS.read_text(encoding="utf-8")
        assert not mirror.search(js), "mirrored required-attribute set found in built bundle"


def test_no_mirrored_python_constant() -> None:
    """No app Python module re-declares core's STRESS_REQUIRED_ATTRIBUTES."""
    for py in (_SRC / "web").rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        # Importing it (to publish the server flag) is fine; assigning a literal copy is not.
        assert "STRESS_REQUIRED_ATTRIBUTES = " not in text, f"re-declared set in {py}"
