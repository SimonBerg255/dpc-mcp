"""
HTTP client for Dipartimento della Protezione Civile data sources.

Sources:
  - opendatasicilia GitHub: processed CSV bulletins (today/tomorrow)
  - pcm-dpc GitHub: official historical bulletin GeoJSON (2020-present)
  - ferdi2005/zonasismica GitHub: seismic zone classification CSV
  - radar-api.protezionecivile.it: radar product REST API
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date

import httpx

# ── URLs ─────────────────────────────────────────────────────────────
_ODS_BASE = (
    "https://raw.githubusercontent.com/opendatasicilia/"
    "DPC-bollettini-criticita-idrogeologica-idraulica/main/data"
)

BULLETIN_TODAY_ZONE = f"{_ODS_BASE}/bollettini/bollettino-oggi-zone-latest.csv"
BULLETIN_TODAY_COMUNI = f"{_ODS_BASE}/bollettini/bollettino-oggi-comuni-latest.csv"
BULLETIN_TOMORROW_ZONE = f"{_ODS_BASE}/bollettini/bollettino-domani-zone-latest.csv"
BULLETIN_TOMORROW_COMUNI = f"{_ODS_BASE}/bollettini/bollettino-domani-comuni-latest.csv"
ZONE_COMUNI_CSV = f"{_ODS_BASE}/zone/zone_comuni.csv"
ZONE_CSV = f"{_ODS_BASE}/zone/zone.csv"

# pcm-dpc official repo — GeoJSON historical bulletins (2020-01-01 onwards)
_PCMDPC_BASE = (
    "https://raw.githubusercontent.com/pcm-dpc/"
    "DPC-Bollettini-Criticita-Idrogeologica-Idraulica/master/files"
)
# GitHub API for listing files (to find the right timestamp suffix)
_PCMDPC_API = (
    "https://api.github.com/repos/pcm-dpc/"
    "DPC-Bollettini-Criticita-Idrogeologica-Idraulica/contents/files/geojson"
)

SEISMIC_CSV_URL = (
    "https://raw.githubusercontent.com/ferdi2005/zonasismica/"
    "master/classificazione2024.csv"
)

RADAR_API_BASE = "https://radar-api.protezionecivile.it"

_TIMEOUT = 30.0
_USER_AGENT = "intric-mcp-dpc/1.0"


# ── Generic fetch helpers ────────────────────────────────────────────

async def _get_text(url: str) -> str:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        r = await client.get(url, headers={"User-Agent": _USER_AGENT})
        r.raise_for_status()
        return r.text


async def _get_json(url: str, params: dict | None = None) -> dict | list:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        r = await client.get(
            url, params=params or {}, headers={"User-Agent": _USER_AGENT}
        )
        r.raise_for_status()
        return r.json()


def _parse_csv(text: str, delimiter: str = ",") -> list[dict]:
    """Parse CSV text into a list of dicts, handling BOM."""
    clean = text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(clean), delimiter=delimiter)
    return list(reader)


# ── Bulletin fetchers (today/tomorrow from opendatasicilia) ─────────

async def fetch_bulletin_zone(url: str) -> list[dict]:
    text = await _get_text(url)
    return _parse_csv(text)


async def fetch_bulletin_comuni(url: str) -> list[dict]:
    text = await _get_text(url)
    return _parse_csv(text)


# ── Historical bulletin fetcher (pcm-dpc GeoJSON) ──────────────────

# Zone code mapping: GeoJSON uses zone names, we need zone codes
# We'll build this from the zone.csv reference file
_zone_name_to_code: dict[str, str] | None = None


async def _get_zone_name_to_code() -> dict[str, str]:
    """Build mapping from zone name to zone code."""
    global _zone_name_to_code
    if _zone_name_to_code is None:
        zones = await get_zones()
        _zone_name_to_code = {}
        for z in zones:
            name = z.get("zona_nome", "").strip()
            code = z.get("zona_codice", "").strip()
            if name and code:
                _zone_name_to_code[name.lower()] = code
    return _zone_name_to_code


async def _find_historical_geojson_url(dt: date, period: str = "today") -> str:
    """Find the GeoJSON URL for a given date from pcm-dpc repo.

    Tries common publication times directly (faster than API listing).
    Falls back to GitHub API listing if needed.
    """
    date_str = dt.strftime("%Y%m%d")

    # Try common publication times directly (most bulletins are 14:00-16:00)
    common_times = [
        "1500", "1530", "1445", "1515", "1430", "1450", "1520",
        "1540", "1600", "1400", "1420", "1440", "1510", "1550",
        "1330", "1350", "1410", "1425", "1435", "1455", "1505",
        "1525", "1535", "1545", "1555", "1605", "1610", "1620",
        "1630", "1640", "1700",
    ]

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        for t in common_times:
            url = f"{_PCMDPC_BASE}/geojson/{date_str}_{t}_{period}.json"
            try:
                r = await client.head(url, headers={"User-Agent": _USER_AGENT})
                if r.status_code == 200:
                    return url
            except httpx.HTTPError:
                continue

    # Fallback: list the geojson directory via GitHub API and find the file
    # Use a search approach to avoid paginating through 2000+ files
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            # Use the git tree API which returns everything
            r = await client.get(
                "https://api.github.com/repos/pcm-dpc/"
                "DPC-Bollettini-Criticita-Idrogeologica-Idraulica/"
                "git/trees/master?recursive=1",
                headers={"User-Agent": _USER_AGENT},
            )
            r.raise_for_status()
            tree = r.json().get("tree", [])
            # Find matching files for this date
            pattern = f"files/geojson/{date_str}_"
            suffix = f"_{period}.json"
            matches = sorted(
                [t["path"] for t in tree
                 if t["path"].startswith(pattern) and t["path"].endswith(suffix)]
            )
            if matches:
                # Use the last match (latest revision of the day)
                filename = matches[-1]
                return (
                    f"https://raw.githubusercontent.com/pcm-dpc/"
                    f"DPC-Bollettini-Criticita-Idrogeologica-Idraulica/"
                    f"master/{filename}"
                )
    except httpx.HTTPError:
        pass

    raise FileNotFoundError(
        f"Nessun bollettino trovato per la data {dt.isoformat()} "
        f"nel repository ufficiale pcm-dpc."
    )


async def fetch_historical_geojson(dt: date, period: str = "today") -> list[dict]:
    """Fetch historical bulletin from pcm-dpc GeoJSON.

    Returns list of dicts with keys matching the zone CSV format for consistency:
      zona_codice, zona_nome, avviso_criticita, avviso_idrogeologico,
      avviso_temporali, avviso_idraulico, comuni
    """
    url = await _find_historical_geojson_url(dt, period)
    data = await _get_json(url)

    zone_map = await _get_zone_name_to_code()

    features = data.get("features", [])
    rows = []
    for feat in features:
        props = feat.get("properties", {})
        zone_name = props.get("Nome zona", "")
        zone_code = zone_map.get(zone_name.lower(), zone_name)
        comuni_list = props.get("Comuni", [])

        rows.append({
            "zona_codice": zone_code,
            "zona_nome": zone_name,
            "avviso_criticita": props.get("Rappresentata nella mappa", ""),
            "avviso_idrogeologico": props.get("Per rischio idrogeologico", ""),
            "avviso_temporali": props.get("Per rischio temporali", ""),
            "avviso_idraulico": props.get("Per rischio idraulico", ""),
            "comuni": comuni_list,
            "data_pubblicazione": dt.isoformat(),
        })

    return rows


# ── Zone reference data ──────────────────────────────────────────────

_zone_cache: list[dict] | None = None
_zone_comuni_cache: list[dict] | None = None


async def get_zones() -> list[dict]:
    global _zone_cache
    if _zone_cache is None:
        text = await _get_text(ZONE_CSV)
        _zone_cache = _parse_csv(text)
    return _zone_cache


async def get_zone_comuni() -> list[dict]:
    global _zone_comuni_cache
    if _zone_comuni_cache is None:
        text = await _get_text(ZONE_COMUNI_CSV)
        _zone_comuni_cache = _parse_csv(text)
    return _zone_comuni_cache


# ── Seismic classification (cached at first call) ────────────────────

_seismic_cache: list[dict] | None = None


async def get_seismic_data() -> list[dict]:
    global _seismic_cache
    if _seismic_cache is None:
        text = await _get_text(SEISMIC_CSV_URL)
        _seismic_cache = _parse_csv(text, delimiter=";")
    return _seismic_cache


# ── Radar API ────────────────────────────────────────────────────────

RADAR_PRODUCT_TYPES = [
    "VMI", "SRI", "SRT1", "IR_108", "TEMP",
    "CUM3", "CUM6", "CUM12", "CUM24", "VIL", "ETM", "POH",
]


async def get_latest_radar_product(product_type: str = "VMI") -> dict:
    url = f"{RADAR_API_BASE}/findLastProductByType"
    result = await _get_json(url, params={"type": product_type})
    return result if isinstance(result, dict) else {}
