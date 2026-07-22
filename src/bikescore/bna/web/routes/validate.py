"""POST /api/validate/{slug}/{stage} — trigger pipeline validation."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()


@router.post("/validate/{slug}/{stage}")
async def validate_stage(slug: str, stage: str, request: Request) -> dict:
    """Validate a city's cached stage output against reference parquets, and return report."""
    from bikescore.bna.services.validation_service import ValidationService

    project_root: Path = request.app.state.project_root

    reference_root: Path | None = getattr(request.app.state, "reference_root", None)
    if reference_root is None:
        # Fall back to tests/reference/ relative to the bna-core package source tree
        import bikescore_bna
        reference_root = Path(bikescore_bna.__file__).parent.parent.parent / "tests" / "reference"
    reference_dir = reference_root / slug

    if not (reference_dir / "stages").exists():
        raise HTTPException(
            status_code=404,
            detail=(
                f"Reference data not found at '{reference_dir / 'stages'}'. "
                f"Generate with: uv run python tools/export_reference.py {slug} --all\n"
                f"To use a custom reference root, set 'reference_root' in "
                f"~/.bikescore/settings.toml or pass --reference-root to bna serve."
            ),
        )

    city_dir = project_root / slug
    svc = ValidationService(city_dir)

    loop = asyncio.get_running_loop()
    try:
        report = await asyncio.wait_for(
            loop.run_in_executor(None, svc.validate_stage, stage, reference_dir),
            timeout=600.0,
        )
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Validation timed out after 10 minutes")
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    return report.to_dict()
