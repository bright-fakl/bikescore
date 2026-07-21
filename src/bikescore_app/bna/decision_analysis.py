"""Centralized access to core's rule/config static-analysis surface, with a fallback.

Index §2 assigns the DSL analysis (``bikescore.decision.analysis`` — trace, coverage,
shadowing/exhaustiveness, unreachable-rule and variable checks) to the **core** library.
The current core release does not yet ship it (spec-issue ``OPEN-38k-decision-analysis``),
so importing it directly would 500 the config editors and the rules-analysis endpoints.

This module is the single seam every app import of that surface goes through:

* When core ships ``bikescore.decision.analysis``, its functions are re-exported verbatim
  and the app runs at full fidelity — no other code changes.
* Until then, the **advisory** checks (variable declarations, orphan overrides) degrade to
  empty results so the structured config editors stay fully functional, and the **dedicated
  analysis** entrypoints raise :class:`AnalysisUnavailable` (mapped to HTTP 503 / a clean CLI
  error) instead of an opaque ``ImportError``.
"""

from __future__ import annotations

from typing import Any


class AnalysisUnavailable(RuntimeError):
    """Raised when a rules-analysis feature is used but core ships no ``decision.analysis``."""


try:
    from bikescore.decision.analysis import (  # type: ignore
        check_exhaustive,
        coverage,
        find_unreachable,
        simulate,
        trace,
        unique_contexts,
        validate_decision,
    )
    from bikescore.decision.analysis.variables import (  # type: ignore
        null_variables,
        orphan_overrides,
        undeclared_variables,
    )

    AVAILABLE = True
except Exception:
    AVAILABLE = False

    _MESSAGE = (
        "rule/config static analysis requires bikescore.decision.analysis, which the "
        "installed bikescore core does not ship yet (spec-issue OPEN-38k-decision-analysis)."
    )

    def _unavailable(*_args: Any, **_kwargs: Any) -> Any:
        raise AnalysisUnavailable(_MESSAGE)

    # Dedicated analysis entrypoints — hard-fail with a clear message.
    check_exhaustive = _unavailable
    coverage = _unavailable
    find_unreachable = _unavailable
    simulate = _unavailable
    trace = _unavailable
    unique_contexts = _unavailable
    validate_decision = _unavailable

    # Advisory variable checks — degrade to neutral so editors keep working.
    def undeclared_variables(*_args: Any, **_kwargs: Any) -> list[str]:
        return []

    def null_variables(*_args: Any, **_kwargs: Any) -> list[str]:
        return []

    def orphan_overrides(*_args: Any, **_kwargs: Any) -> list[str]:
        return []
