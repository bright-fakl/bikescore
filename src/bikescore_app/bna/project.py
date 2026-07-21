"""City project creation and project-level helpers.

Shared by CLI, web API, and any other consumer — nothing in this module
depends on CLI or web frameworks.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# ── Errors ────────────────────────────────────────────────────────────────────

class CityProjectError(Exception):
    """Base for all city-project-creation errors."""

class ProjectExistsError(CityProjectError):
    """A project with this slug already exists on disk."""

class CityNotFoundError(CityProjectError):
    """Nominatim returned no results for the given city/region/country."""

class AmbiguousPlaceError(CityProjectError):
    """Multiple distinct places matched; caller should supply a region."""

    def __init__(self, message: str, candidates: list[str]) -> None:
        super().__init__(message)
        self.candidates = candidates

# ── Result ────────────────────────────────────────────────────────────────────

@dataclass
class CityProjectResult:
    slug: str
    project_dir: Path
    name: str
    region: str | None
    country: str
    fips: str | None
    geofabrik_region: str | None
    # "nominatim" | "template" | "manual" (skip_geo_validation)
    geo_source: str

# ── Slug utilities ────────────────────────────────────────────────────────────

_US_NAMES = frozenset({
    "united states", "us", "usa", "united states of america",
})

def _is_us(country: str) -> bool:
    return country.lower().strip() in _US_NAMES

def _slugify(s: str) -> str:
    """Convert a human-readable string to a URL-safe slug segment."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")

def build_slug(
    name: str,
    region: str | None,
    country: str,
    tag: str | None = None,
) -> str:
    """Derive the canonical project slug from city identity fields.

    US cities: ``{name}-{state}`` (country omitted — implicit).
    Non-US cities: ``{name}-{region}-{country}`` (region omitted if None).
    Tag is always appended last when provided.
    """
    parts = [_slugify(name)]
    if region:
        parts.append(_slugify(region))
    if not _is_us(country):
        parts.append(_slugify(country))
    if tag:
        parts.append(_slugify(tag))
    slug = "-".join(p for p in parts if p)
    return re.sub(r"-{2,}", "-", slug)

# ── Geofabrik region suggestion ───────────────────────────────────────────────

# Maps normalised country name → Geofabrik path prefix.
# For US: prefix + "/" + slugified state name gives the full path.
# For other countries with regional breakdowns (Canada, Germany…) the same
# pattern applies.  For countries without Geofabrik subdirectories the prefix
# itself is a complete (country-level) path.
_COUNTRY_TO_GEOFABRIK: dict[str, str] = {
    "united states": "north-america/us",
    "us": "north-america/us",
    "usa": "north-america/us",
    "united states of america": "north-america/us",
    "canada": "north-america/canada",
    "mexico": "north-america/mexico",
    "great britain": "europe/great-britain",
    "united kingdom": "europe/great-britain",
    "ireland": "europe/ireland",
    "germany": "europe/germany",
    "france": "europe/france",
    "netherlands": "europe/netherlands",
    "belgium": "europe/belgium",
    "austria": "europe/austria",
    "switzerland": "europe/switzerland",
    "denmark": "europe/denmark",
    "sweden": "europe/sweden",
    "norway": "europe/norway",
    "finland": "europe/finland",
    "spain": "europe/spain",
    "portugal": "europe/portugal",
    "italy": "europe/italy",
    "poland": "europe/poland",
    "czech republic": "europe/czech-republic",
    "czechia": "europe/czech-republic",
    "hungary": "europe/hungary",
    "romania": "europe/romania",
    "greece": "europe/greece",
    "croatia": "europe/croatia",
    "serbia": "europe/serbia",
    "ukraine": "europe/ukraine",
    "russia": "europe/russia",
    "australia": "australia-oceania/australia",
    "new zealand": "australia-oceania/new-zealand",
    "brazil": "south-america/brazil",
    "argentina": "south-america/argentina",
    "colombia": "south-america/colombia",
    "chile": "south-america/chile",
    "peru": "south-america/peru",
    "japan": "asia/japan",
    "china": "asia/china",
    "india": "asia/india",
    "south korea": "asia/south-korea",
    "taiwan": "asia/taiwan",
    "thailand": "asia/thailand",
    "indonesia": "asia/indonesia",
    "malaysia": "asia/malaysia",
    "philippines": "asia/philippines",
    "vietnam": "asia/vietnam",
}

def _geofabrik_region(country: str, region: str | None) -> str | None:
    """Return the best-guess Geofabrik path for a given country/region pair."""
    prefix = _COUNTRY_TO_GEOFABRIK.get(country.lower().strip())
    if prefix is None:
        return None
    if region:
        return f"{prefix}/{_slugify(region)}"
    return prefix

# ── Nominatim validation ──────────────────────────────────────────────────────

def _nominatim_validate(name: str, region: str | None, country: str) -> None:
    """Raise CityNotFoundError or AmbiguousPlaceError if the place cannot be confirmed.

    Uses the Nominatim structured search API (single lightweight JSON request).
    """
    import requests

    params: dict[str, str] = {
        "format": "json",
        "addressdetails": "1",
        "limit": "5",
        "city": name,
        "country": country,
    }
    if region:
        params["state"] = region

    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params=params,
            headers={"User-Agent": "bna-core/1.0 bicycle-network-analysis"},
            timeout=10,
        )
        resp.raise_for_status()
        results: list[dict] = resp.json()
    except requests.RequestException as exc:
        raise CityNotFoundError(
            f"Nominatim lookup failed ({exc}). Use --skip-validation to bypass."
        ) from exc

    if not results:
        detail = name
        if region:
            detail += f", {region}"
        detail += f", {country}"
        raise CityNotFoundError(
            f"Place not found: '{detail}'. "
            "Check spelling or use --skip-validation to skip geo lookup."
        )

    # If no region was given and results are geographically scattered, the name
    # is ambiguous — ask the caller to provide a region.
    if not region and len(results) > 1:
        lats = [float(r["lat"]) for r in results]
        lons = [float(r["lon"]) for r in results]
        if max(lats) - min(lats) > 1.0 or max(lons) - min(lons) > 1.0:
            candidates = [r["display_name"] for r in results[:4]]
            raise AmbiguousPlaceError(
                f"Multiple places named '{name}' found. "
                "Provide a region/state to disambiguate.",
                candidates=candidates,
            )

# ── FIPS lookup via pygris ────────────────────────────────────────────────────

# Maps US state/territory full name and 2-letter abbreviation → abbreviation.
_STATE_ABBREVS: dict[str, str] = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "district of columbia": "DC", "florida": "FL", "georgia": "GA", "hawaii": "HI",
    "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME",
    "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE",
    "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH",
    "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI",
    "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "puerto rico": "PR", "guam": "GU", "virgin islands": "VI",
    # Accept 2-letter abbreviations too (normalised to uppercase via .upper())
    "al": "AL", "ak": "AK", "az": "AZ", "ar": "AR", "ca": "CA", "co": "CO",
    "ct": "CT", "de": "DE", "dc": "DC", "fl": "FL", "ga": "GA", "hi": "HI",
    "id": "ID", "il": "IL", "in": "IN", "ia": "IA", "ks": "KS", "ky": "KY",
    "la": "LA", "me": "ME", "md": "MD", "ma": "MA", "mi": "MI", "mn": "MN",
    "ms": "MS", "mo": "MO", "mt": "MT", "ne": "NE", "nv": "NV", "nh": "NH",
    "nj": "NJ", "nm": "NM", "ny": "NY", "nc": "NC", "nd": "ND", "oh": "OH",
    "ok": "OK", "or": "OR", "pa": "PA", "ri": "RI", "sc": "SC", "sd": "SD",
    "tn": "TN", "tx": "TX", "ut": "UT", "vt": "VT", "va": "VA", "wa": "WA",
    "wv": "WV", "wi": "WI", "wy": "WY", "pr": "PR", "gu": "GU", "vi": "VI",
}

def _lookup_fips(name: str, region: str | None) -> str | None:
    """Return 7-digit US Census place FIPS via pygris, or None if not found.

    Downloads the state TIGER/Line places shapefile on the first call per state;
    pygris caches the result locally so subsequent calls are instant.
    """
    if region is None:
        return None

    state_abbr = _STATE_ABBREVS.get(region.lower())
    if state_abbr is None:
        return None

    try:
        import pygris
        places_gdf = pygris.places(state=state_abbr)
    except Exception:
        return None

    # Column names vary by vintage year (e.g. NAME20 vs NAME).
    cols_upper = {c.upper(): c for c in places_gdf.columns}
    name_col = (
        cols_upper.get("NAME20")
        or cols_upper.get("NAME")
    )
    geoid_col = (
        cols_upper.get("GEOID20")
        or cols_upper.get("GEOID")
    )
    if name_col is None or geoid_col is None:
        return None

    target = name.strip().lower()
    mask = places_gdf[name_col].str.strip().str.lower() == target
    matches = places_gdf.loc[mask]
    if matches.empty:
        return None
    return str(matches.iloc[0][geoid_col])

# ── city.toml builder ─────────────────────────────────────────────────────────

def _build_city_toml(
    *,
    name: str,
    slug: str,
    country: str,
    region: str | None,
    fips: str | None,
    tag: str | None,
    geofabrik_region: str | None,
) -> str:
    lines = [
        "[city]",
        f"name = {name!r}",
        f"slug = {slug!r}",
        f"country = {country!r}",
    ]
    if region:
        lines.append(f"region = {region!r}")
    if fips:
        lines.append(f"fips = {fips!r}")
    if tag:
        lines.append(f"tag = {tag!r}")
    if geofabrik_region:
        lines += ["", "[acquire]", f"geofabrik_region = {geofabrik_region!r}"]
    return "\n".join(lines) + "\n"

# ── Main entry point ──────────────────────────────────────────────────────────

def create_city_project(
    name: str,
    country: str = "united states",
    region: str | None = None,
    tag: str | None = None,
    fips: str | None = None,
    template_slug: str | None = None,
    project_root: Path | None = None,
    skip_geo_validation: bool = False,
) -> CityProjectResult:
    """Scaffold a new city project directory.

    Steps:
      1. Normalize inputs (title-case, strip).
      2. If *template_slug* is given, load identity fields from the template
         and skip geo validation (the template data is trusted).
      3. Derive the project slug from name + region + country + tag.
      4. Reject if the slug directory already exists.
      5. Validate the place via Nominatim (unless skipped).
      6. Look up FIPS via pygris for US cities (unless *fips* is provided
         explicitly or geo validation is skipped).
      7. Suggest a Geofabrik region path.
      8. Create directories, write city.toml, copy default rule files.

    Raises:
        ProjectExistsError: Slug directory already exists.
        CityNotFoundError: Nominatim found no results.
        AmbiguousPlaceError: Multiple scattered results and no region given.
        ValueError: *template_slug* was given but not found.
    """
    from bikescore_app.bna.templates import copy_default_rules, get_template

    _root = (project_root or (Path.home() / ".bikescore" / "projects")).resolve()
    _root.mkdir(parents=True, exist_ok=True)

    # ── 1. Normalise ──────────────────────────────────────────────────────────
    name = name.strip().title()
    country = country.strip().lower()
    region = region.strip().title() if region else None
    tag = tag.strip() if tag else None

    # ── 2. Template (trusted — skip validation) ───────────────────────────────
    template_acquire: dict = {}
    geo_source: str

    if template_slug:
        toml_text = get_template(template_slug)
        if toml_text is None:
            raise ValueError(f"Template '{template_slug}' not found")
        try:
            import tomllib
        except ImportError:
            import tomli as tomllib  # type: ignore[no-redef]

        t_data = tomllib.loads(toml_text)
        t_city = t_data.get("city", {})
        # Template fields are used only where the caller didn't supply a value.
        if not name or name == "":
            name = t_city.get("name", name)
        region = region or t_city.get("region")
        country = country or t_city.get("country", country)
        fips = fips or t_city.get("fips")
        template_acquire = t_data.get("acquire", {})
        skip_geo_validation = True
        geo_source = "template"
    elif skip_geo_validation:
        geo_source = "manual"
    else:
        geo_source = "nominatim"

    # ── 3. Slug ───────────────────────────────────────────────────────────────
    slug = build_slug(name, region, country, tag)

    # ── 4. Conflict check ─────────────────────────────────────────────────────
    project_dir = _root / slug
    if project_dir.exists():
        raise ProjectExistsError(
            f"A project named '{slug}' already exists at {project_dir}. "
            "Use a tag (e.g. --tag 2024) to create a separate project for the same city."
        )

    # ── 5. Geo validation ─────────────────────────────────────────────────────
    if not skip_geo_validation:
        _nominatim_validate(name, region, country)

    # ── 6. FIPS lookup ────────────────────────────────────────────────────────
    if _is_us(country) and fips is None and not skip_geo_validation:
        fips = _lookup_fips(name, region)

    # ── 7. Geofabrik suggestion ───────────────────────────────────────────────
    geofabrik_region: str | None = (
        template_acquire.get("geofabrik_region")
        or _geofabrik_region(country, region)
    )

    # ── 8. Scaffold ───────────────────────────────────────────────────────────
    # Clean up on ANY failure (including KeyboardInterrupt) so that a partially-
    # created directory does not block a subsequent bna init attempt.
    project_dir.mkdir(parents=True)
    try:
        for subdir in ("rules", "data", "stages", "runs", "exports"):
            (project_dir / subdir).mkdir()
        copy_default_rules(project_dir / "rules")

        toml_text = _build_city_toml(
            name=name,
            slug=slug,
            country=country,
            region=region,
            fips=fips,
            tag=tag,
            geofabrik_region=geofabrik_region,
        )
        (project_dir / "city.toml").write_text(toml_text, encoding="utf-8")
    except BaseException:
        import shutil
        shutil.rmtree(project_dir, ignore_errors=True)
        raise

    return CityProjectResult(
        slug=slug,
        project_dir=project_dir,
        name=name,
        region=region,
        country=country,
        fips=fips,
        geofabrik_region=geofabrik_region,
        geo_source=geo_source,
    )


def delete_city_project(slug: str, project_root: Path) -> None:
    """Delete a city project directory and all its contents.

    Raises:
        FileNotFoundError: if the city directory does not exist.
    """
    import shutil
    city_dir = project_root / slug
    if not city_dir.exists():
        raise FileNotFoundError(f"City '{slug}' not found at {city_dir}")
    shutil.rmtree(city_dir)
