"""RunManager: shared background executor for server-initiated pipeline runs.

Per Phase 28b (Decision 3), run progress is read from `run_manifests`/
`run_stages` (SQLite, updated by `PipelineEngine.execute_run`) and the
frontend polls `GET /runs/{run_id}` — there is no live SSE session state
to track here anymore. `RunManager` is now just a small shared thread pool
used to run `PipelineEngine.execute_run` without blocking the event loop,
plus the stage-progress helpers used by `cities.py`'s legacy manifest view.
"""

from __future__ import annotations

import asyncio
import logging
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path


class _SSELogHandler(logging.Handler):
    """Forwards bna logger records to a run's SSE queue and to a log file."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        queue: asyncio.Queue,
        log_file: Path | None = None,
    ) -> None:
        super().__init__()
        self._loop = loop
        self._queue = queue
        self.current_stage: str | None = None
        self._log_file = log_file
        self._file_handle = None
        if log_file is not None:
            try:
                self._file_handle = open(log_file, "a", encoding="utf-8")
            except Exception:
                self._file_handle = None

    def emit(self, record: logging.LogRecord) -> None:
        try:
            import json as _json
            msg = self.format(record)
            self._loop.call_soon_threadsafe(
                self._queue.put_nowait,
                {"type": "log", "level": record.levelname, "msg": msg, "stage": self.current_stage},
            )
            if self._file_handle is not None:
                try:
                    line = _json.dumps(
                        {"level": record.levelname, "msg": msg, "stage": self.current_stage}
                    )
                    self._file_handle.write(line + "\n")
                    self._file_handle.flush()
                except Exception:
                    pass
        except Exception:
            pass

    def close(self) -> None:
        if self._file_handle is not None:
            try:
                self._file_handle.close()
            except Exception:
                pass
            self._file_handle = None
        super().close()


# Stage weights for progress bar — connectivity gets ~48% since it takes ~10 min.
_STAGE_WEIGHTS: dict[str, float] = {
    "parse": 1,
    "clip": 1,
    "attributes": 1,
    "segment": 1,
    "stress": 1,
    "graph": 1,
    "connectivity": 10,
    "destinations": 1,
    "jobs": 1,
    "scores": 1,
    "neighborhood": 1,
    "export": 1,
}
_TOTAL_WEIGHT: float = sum(_STAGE_WEIGHTS.values())


def _compute_progress(stage_statuses: dict) -> float:
    """Weighted progress 0.0-1.0 based on completed stage weights."""
    done = sum(
        _STAGE_WEIGHTS.get(name, 1)
        for name, info in stage_statuses.items()
        if info.status in ("completed", "cache_hit")
    )
    return min(1.0, done / _TOTAL_WEIGHT)


class RunManager:
    """Shared background thread pool for executing pipeline runs."""

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers)

    def submit(self, fn, *args, **kwargs) -> Future:
        """Run `fn(*args, **kwargs)` in the background thread pool."""
        return self._executor.submit(fn, *args, **kwargs)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)
