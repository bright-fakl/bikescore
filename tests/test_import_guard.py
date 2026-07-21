"""Import-direction guards — the load-bearing architecture rules of the Phase 38 split.

Two guards, both load-bearing:

1. **Cross-repo (app -> core, one-way).** The app *may* import ``bikescore``; the
   scoring core must *never* import ``bikescore_app``. The core-side guard already lives
   in the core repo; this asserts the same direction from the app side by statically
   scanning the installed core's source for any app import.

2. **Intra-app (``engine`` -> ``bna`` forbidden).** The domain-free ``engine`` substrate
   must never import the BNA-specific ``bna`` shell. This keeps a future
   ``bikescore-runner`` extraction a *move, not a refactor* (index §7/§8 seam-now
   discipline). ``bna`` importing ``engine`` is fine (the plugin's app-side).

These scan source statically (AST), so they fail even if a package is not importable in
the current environment.
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC = _REPO_ROOT / "src"
_ENGINE = _SRC / "bikescore_app" / "engine"


def _python_files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*.py") if "__pycache__" not in p.parts]


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            # Skip relative imports (node.level > 0) — they can't cross a package root.
            if node.level == 0:
                names.append(node.module or "")
    return names


def _core_src_root() -> Path | None:
    """Locate the installed ``bikescore`` package source, if importable."""
    spec = importlib.util.find_spec("bikescore")
    if spec is None or spec.origin is None:
        return None
    return Path(spec.origin).resolve().parent


def test_engine_never_imports_bna() -> None:
    """The domain-free engine substrate must not import the BNA shell."""
    violations: dict[str, list[str]] = {}
    for path in _python_files(_ENGINE):
        hits = [
            name
            for name in _imports(path)
            if name == "bikescore_app.bna" or name.startswith("bikescore_app.bna.")
        ]
        if hits:
            violations[str(path.relative_to(_REPO_ROOT))] = hits
    assert not violations, (
        "bikescore_app.engine (domain-free substrate) must not import "
        f"bikescore_app.bna (BNA shell); found: {violations}"
    )


def test_app_imports_core() -> None:
    """The app depends on the core: the public contract surface must be importable."""
    from bikescore import PIPELINE, InputProvider, StageSpec, build_config  # noqa: F401

    assert isinstance(PIPELINE, list)


def test_core_never_imports_app() -> None:
    """The scoring core must never import the orchestration layer (app -> core, one-way)."""
    core_root = _core_src_root()
    if core_root is None:
        # Core not installed (e.g. a docs-only environment) — the core repo's own guard
        # still covers this direction; nothing to scan here.
        return
    violations: dict[str, list[str]] = {}
    for path in _python_files(core_root):
        hits = [
            name
            for name in _imports(path)
            if name == "bikescore_app" or name.startswith("bikescore_app.")
        ]
        if hits:
            violations[str(path)] = hits
    assert not violations, (
        f"bikescore (core) must not import the orchestration layer; found: {violations}"
    )
