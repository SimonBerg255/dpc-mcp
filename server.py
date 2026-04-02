"""
Protezione Civile DPC MCP Server — No-auth build for Intric.

Wraps Italian Civil Protection open data (daily alert bulletins,
seismic classification, radar products) as structured MCP tools.
"""
from __future__ import annotations

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import PlainTextResponse

# ── SERVER ───────────────────────────────────────────────────────────

INSTRUCTION_STRING = """
Sei connesso ai dati aperti del Dipartimento della Protezione Civile italiana.
Questo server fornisce bollettini di allerta meteo-idrogeologica, classificazione
sismica dei comuni e dati radar meteorologici.

## Quando usare quale strumento

**get_current_bulletin** — USA PER PRIMO quando:
  - L'utente chiede le allerte di oggi / attuali / in corso
  - Domande come "c'è allerta in Sicilia oggi?"
  - Qualsiasi domanda su rischio idrogeologico/idraulico/temporali ATTUALE
  → Filtra per regione, provincia, comune o codice zona con il parametro `filtro`
  → Usa `solo_allerte=True` per mostrare solo le zone con allerta attiva

**get_tomorrow_bulletin** — USA quando:
  - L'utente chiede le allerte previste per domani
  - Domande come "ci sono allerte per domani in Campania?"
  → Stessi parametri di get_current_bulletin

**get_historical_bulletin** — USA quando:
  - L'utente chiede allerte di una data specifica passata
  - Domande come "c'era allerta rossa in Calabria il 5 ottobre 2024?"
  → Parametro `data` in formato YYYY-MM-DD obbligatorio

**get_seismic_zone** — USA quando:
  - L'utente chiede la zona sismica / classificazione sismica di un comune
  - Domande sulla pericolosità sismica di un territorio
  - NON usare per allerte meteo — quelle sono nei bollettini

**get_latest_radar_product** — USA quando:
  - L'utente chiede dati radar meteorologici
  - Domande sulla disponibilità/aggiornamento dei dati radar

## Suggerimenti
- Usa nomi italiani per filtrare: "Sicilia", "Calabria", "Roma", "L'Aquila"
- I codici zona hanno il formato "Regione-Lettera": Sic-A, Abru-B, Camp-C
- Zone sismiche: 1 = massima pericolosità, 4 = minima
- Tutti i dati sono pubblici e gratuiti (licenza CC-BY)

## Limitazioni
- I bollettini storici dipendono dalla disponibilità nella repository opendatasicilia
- I dati radar sono solo metadati (timestamp ultimo prodotto), non le immagini
- La classificazione sismica è aggiornata al 2024

Fonte: Dipartimento della Protezione Civile — protezionecivile.gov.it
"""

mcp = FastMCP(
    name="Protezione Civile DPC",
    instructions=INSTRUCTION_STRING,
    version="1.0.0",
)

# ── TOOLS ────────────────────────────────────────────────────────────
from tools_dpc import (
    get_current_bulletin,
    get_tomorrow_bulletin,
    get_historical_bulletin,
    get_seismic_zone,
    get_latest_radar_product,
)

mcp.tool(meta={"requires_permission": False})(get_current_bulletin)
mcp.tool(meta={"requires_permission": False})(get_tomorrow_bulletin)
mcp.tool(meta={"requires_permission": False})(get_historical_bulletin)
mcp.tool(meta={"requires_permission": False})(get_seismic_zone)
mcp.tool(meta={"requires_permission": False})(get_latest_radar_product)

# ── HEALTH CHECK ─────────────────────────────────────────────────────

@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> PlainTextResponse:
    return PlainTextResponse("OK")

# ── ENTRY POINT ──────────────────────────────────────────────────────
app = mcp.http_app()
