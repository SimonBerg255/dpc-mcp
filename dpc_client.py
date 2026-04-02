"""
HTTP client for Dipartimento della Protezione Civile data sources.

Sources:
  - opendatasicilia GitHub: processed CSV bulletins (today/tomorrow/historical)
  - ferdi2005/zonasismica GitHub: seismic zone classification CSV
  - radar-api.protezionecivile.it: radar product REST API
"""
from __future__ import annotations

import csv
import io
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


async def _get_json(url: str, params: dict | None = None) -> dict:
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


# ── Bulletin fetchers ────────────────────────────────────────────────

async def fetch_bulletin_zone(url: str) -> list[dict]:
    text = await _get_text(url)
    return _parse_csv(text)


async def fetch_bulletin_comuni(url: str) -> list[dict]:
    text = await _get_text(url)
    return _parse_csv(text)


async def fetch_historical_bulletin_zone(dt: date) -> list[dict]:
    """Fetch a historical dated bulletin CSV from opendatasicilia.

    File pattern: YYYYMMDD-bollettino-oggi-zone.csv
    """
    date_str = dt.strftime("%Y%m%d")
    url = f"{_ODS_BASE}/bollettini/{date_str}-bollettino-oggi-zone.csv"
    text = await _get_text(url)
    return _parse_csv(text)


async def fetch_historical_bulletin_comuni(dt: date) -> list[dict]:
    date_str = dt.strftime("%Y%m%d")
    url = f"{_ODS_BASE}/bollettini/{date_str}-bollettino-oggi-comuni.csv"
    text = await _get_text(url)
    return _parse_csv(text)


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
    return await _get_json(url, params={"type": product_type})
