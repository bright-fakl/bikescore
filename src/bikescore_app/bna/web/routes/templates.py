"""Templates endpoints: /api/templates, /api/templates/{slug}."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from bikescore_app.bna.templates import get_template, list_templates
from bikescore_app.bna.web.schemas import ConfigText

router = APIRouter()


@router.get("/templates")
async def list_city_templates() -> list[dict]:
    """List all bundled city templates."""
    return list_templates()


@router.get("/templates/{slug}", response_model=ConfigText)
async def get_city_template(slug: str) -> ConfigText:
    """Return the raw city.toml text for a bundled template."""
    text = get_template(slug)
    if text is None:
        raise HTTPException(status_code=404, detail=f"Template '{slug}' not found")
    return ConfigText(text=text)
