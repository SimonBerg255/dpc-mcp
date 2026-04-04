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
Questo server fornisce: bollettini giornalieri di allerta meteo-idrogeologica
(oggi, domani, storici dal 2020), classificazione sismica di tutti i comuni
italiani, e stato della rete radar meteorologica nazionale.

## Quando usare quale strumento

**get_alert_summary** — USA PER PRIMO quando:
  - L'utente chiede un quadro generale / riepilogo nazionale
  - "Qual è la situazione allerte in Italia?"
  - "Quante regioni sono in allerta?"
  - Per riunioni di coordinamento / sala operativa
  → Fornisce riepilogo per regione con confronto oggi vs domani

**get_current_bulletin** — USA quando:
  - L'utente chiede le allerte di OGGI per una zona, regione, provincia o comune specifico
  - "C'è allerta in Sicilia oggi?", "Che allerta c'è a Roma?"
  - Usa filtro="" per il nome (regione, provincia, comune, codice zona)
  - Usa solo_allerte=True per mostrare solo zone con allerta attiva
  - Usa livello_comune=True per dettaglio a livello di singolo comune
  → I risultati sono ordinati per gravità (rossa prima)

**get_tomorrow_bulletin** — USA quando:
  - L'utente chiede le allerte di DOMANI / previste
  - "Ci sono allerte previste domani in Campania?"
  → Stessi parametri di get_current_bulletin

**get_historical_bulletin** — USA quando:
  - L'utente chiede allerte di una DATA PASSATA specifica (dal 2020-01-01)
  - "La Calabria era in allerta rossa il 5 ottobre 2024?"
  → Parametro data obbligatorio in formato YYYY-MM-DD
  → Dati dall'archivio ufficiale pcm-dpc su GitHub

**get_seismic_zone** — USA quando:
  - L'utente chiede la ZONA SISMICA di un comune (classificazione statica)
  - "Qual è la zona sismica di L'Aquila?"
  - Supporta ricerche multiple: "L'Aquila, Norcia, Amatrice"
  - Cerca per nome comune, sigla provincia (AQ, RM), regione, codice ISTAT
  → Zona 1 = massima pericolosità, Zona 4 = minima
  → NON confondere con allerte meteo (quelle cambiano ogni giorno)

**get_latest_radar_product** — USA quando:
  - L'utente chiede dati radar meteorologici / stato rete radar
  - Usa product_type="ALL" per vedere tutti i prodotti
  → VMI (intensità), SRI (pioggia), CUM3/6/12/24 (cumulate), POH (grandine)

**get_zone_info** — USA quando:
  - L'utente chiede "in quale zona di allerta si trova il comune X?"
  - "Quali sono le zone di allerta della Calabria?"
  - Serve a capire la mappatura zona↔comuni↔regione

## Suggerimenti per la ricerca
- Usa nomi italiani: "Sicilia", "Calabria", "Roma", "L'Aquila", "Napoli"
- I codici zona hanno il formato "Regione-Lettera": Sic-A, Abru-B, Camp-C
- Per filtrare per comune specifico, usa livello_comune=True
- Per domande comparative (oggi vs domani), usa get_alert_summary

## Limitazioni
- Bollettini storici disponibili dal 1 gennaio 2020
- Dati radar: solo metadati (timestamp), non immagini
- Classificazione sismica: aggiornata al 2024 (statica, non cambia giornalmente)

Fonte: Dipartimento della Protezione Civile — protezionecivile.gov.it | Licenza: CC-BY
"""

mcp = FastMCP(
    name="Protezione Civile DPC",
    instructions=INSTRUCTION_STRING,
    version="2.0.0",
)

# ── TOOLS ────────────────────────────────────────────────────────────
from tools_dpc import (
    get_current_bulletin,
    get_tomorrow_bulletin,
    get_historical_bulletin,
    get_seismic_zone,
    get_latest_radar_product,
    get_alert_summary,
    get_zone_info,
)

mcp.tool(meta={"requires_permission": False})(get_current_bulletin)
mcp.tool(meta={"requires_permission": False})(get_tomorrow_bulletin)
mcp.tool(meta={"requires_permission": False})(get_historical_bulletin)
mcp.tool(meta={"requires_permission": False})(get_seismic_zone)
mcp.tool(meta={"requires_permission": False})(get_latest_radar_product)
mcp.tool(meta={"requires_permission": False})(get_alert_summary)
mcp.tool(meta={"requires_permission": False})(get_zone_info)

# ── HEALTH CHECK ─────────────────────────────────────────────────────

@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> PlainTextResponse:
    return PlainTextResponse("OK")

# ── ENTRY POINT ──────────────────────────────────────────────────────
app = mcp.http_app()
