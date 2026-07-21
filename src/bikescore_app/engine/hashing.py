"""Content-addressed hashing — the reuse key machinery.

The engine turns each stage into a stable hash of *(name, version, sorted input
hashes, config-slice)*; a cache hit on that hash is what lets a re-run reuse a prior
stage's output instead of recomputing it. This is a pure reuse/run concern — the core
``score_city`` never hashes. Core exposes only the *contract* the app hashes over: a
stage's ``version`` and the injected ``slice_config(config, stage) -> serializable``
hook (index §6, the core↔app coupling). Everything here operates on plain values —
strings, file bytes, JSON-serializable dicts — and knows nothing about BNA.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

_METADATA_KEYS = frozenset({"description", "tags", "source_file"})


def file_content_hash(file_path: Path) -> str:
    """SHA-256 of file bytes, hex digest."""
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def canonical_param_snapshot(params: dict) -> str:
    """Key-sorted, whitespace-stripped JSON with metadata keys stripped at every level.

    Args:
        params: Parameter dict. Must be JSON-serializable.

    Returns:
        Canonical JSON string, e.g. '{"a":1,"b":2}'.

    Raises:
        ValueError: If params is not JSON-serializable.
    """

    def _strip(obj: object) -> object:
        if isinstance(obj, dict):
            return {k: _strip(v) for k, v in obj.items() if k not in _METADATA_KEYS}
        if isinstance(obj, list):
            return [_strip(i) for i in obj]
        return obj

    try:
        return json.dumps(_strip(params), sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"params is not JSON-serializable: {exc}") from exc


def compute_stage_hash(
    stage_name: str,
    stage_version: str,
    input_hashes: list[str],
    param_snapshot: dict,
) -> str:
    """Compute a 12-char hex stage hash.

    SHA256(stage_name + stage_version + sorted(input_hashes) + canonical(param_snapshot))
    truncated to first 12 hex characters. input_hashes is sorted for stability.

    Args:
        stage_name: The stage's ``StageSpec.name``.
        stage_version: The stage's ``StageSpec.version``.
        input_hashes: Upstream stage hashes + dataset content hashes.
        param_snapshot: The stage's config-slice (from the algorithm's ``slice_config``).
    """
    data = (
        stage_name
        + stage_version
        + json.dumps(sorted(input_hashes))
        + canonical_param_snapshot(param_snapshot)
    )
    return hashlib.sha256(data.encode()).hexdigest()[:12]
