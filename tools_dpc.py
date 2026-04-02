"""
Tool implementations for the Protezione Civile DPC MCP server.

All tools return human-readable Italian text capped at 20 rows.
"""
from __future__ import annotations

from datetime import date, datetime

import dpc_client

# ── Alert level label helpers ────────────────────────────────────────

_ALERT_LABELS = {
    "NESSUNA ALLERTA": "Nessuna allerta (verde)",
    "ALLERTA GIALLA": "Allerta GIALLA (ordinaria)",
    "ALLERTA ARANCIONE": "Allerta ARANCIONE (moderata)",
    "ALLERTA ROSSA": "Allerta ROSSA (elevata)",
}


def _extract_alert_color(raw: str) -> str:
    """Extract the alert label from the full text string.

    Example input: "Ordinaria per rischio idrogeologico / ALLERTA GIALLA"
    """
    if not raw:
        return "N/D"
    for key, label in _ALERT_LABELS.items():
        if key in raw.upper():
            return label
    return raw.strip()


def _format_zone_row(row: dict) -> str:
    zona = row.get("zona_codice", "N/D")
    lines = [f"  **Zona {zona}**"]
    for field, label in [
        ("avviso_criticita", "Criticità"),
        ("avviso_idrogeologico", "Idrogeologico"),
        ("avviso_temporali", "Temporali"),
        ("avviso_idraulico", "Idraulico"),
    ]:
        val = _extract_alert_color(row.get(field, ""))
        lines.append(f"    {label}: {val}")
    return "\n".join(lines)


def _format_comune_row(row: dict) -> str:
    comune = row.get("comune_nome", "N/D")
    prov = row.get("provincia_nome", "")
    reg = row.get("regione_nome", "")
    zona = row.get("zona_codice", "")
    lines = [f"  **{comune}** ({prov}, {reg}) — zona {zona}"]
    for field, label in [
        ("avviso_criticita", "Criticità"),
        ("avviso_idrogeologico", "Idrogeologico"),
        ("avviso_temporali", "Temporali"),
        ("avviso_idraulico", "Idraulico"),
    ]:
        val = _extract_alert_color(row.get(field, ""))
        lines.append(f"    {label}: {val}")
    return "\n".join(lines)


def _filter_by_region_or_zone(rows: list[dict], filtro: str) -> list[dict]:
    """Filter bulletin rows by zona_codice prefix or region/zone name."""
    if not filtro:
        return rows
    f_lower = filtro.lower().strip()
    result = []
    for row in rows:
        zona = row.get("zona_codice", "").lower()
        regione = row.get("regione_nome", "").lower()
        comune = row.get("comune_nome", "").lower()
        provincia = row.get("provincia_nome", "").lower()
        if (
            f_lower in zona
            or f_lower in regione
            or f_lower in comune
            or f_lower in provincia
        ):
            result.append(row)
    return result


def _has_any_alert(row: dict) -> bool:
    """Check if a row has any alert above green."""
    for field in ["avviso_criticita", "avviso_idrogeologico", "avviso_temporali", "avviso_idraulico"]:
        val = row.get(field, "").upper()
        if "GIALLA" in val or "ARANCIONE" in val or "ROSSA" in val:
            return True
    return False


# ── TOOL 1: get_current_bulletin ─────────────────────────────────────

async def get_current_bulletin(
    filtro: str = "",
    solo_allerte: bool = False,
) -> str:
    """
    Ottieni i livelli di allerta idrogeologica, idraulica e temporali
    del bollettino di OGGI, pubblicato dal Dipartimento della Protezione Civile.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede le allerte di oggi / attuali / in corso
    - L'utente chiede il livello di rischio attuale
    - Domande come "c'è allerta in Sicilia oggi?"

    POI:
    → Se l'utente chiede anche domani → usa get_tomorrow_bulletin
    → Se chiede una data passata → usa get_historical_bulletin

    NON USARE quando l'utente chiede allerte di domani o di date passate.

    Parameters:
    - filtro: regione, provincia, comune o codice zona (es. "Sicilia", "Sic-", "Palermo")
    - solo_allerte: se True, mostra solo le zone con allerta attiva (gialla/arancione/rossa)
    """
    rows = await dpc_client.fetch_bulletin_zone(dpc_client.BULLETIN_TODAY_ZONE)
    if not rows:
        return "Nessun dato disponibile per il bollettino di oggi."

    pub_date = rows[0].get("data_pubblicazione", "N/D")

    if filtro:
        # If filtering by comune/provincia, use the comuni CSV
        zone_comuni = await dpc_client.get_zone_comuni()
        matching_zones = set()
        f_lower = filtro.lower().strip()
        for zc in zone_comuni:
            if (
                f_lower in zc.get("comune_nome", "").lower()
                or f_lower in zc.get("provincia_nome", "").lower()
                or f_lower in zc.get("provincia_sigla", "").lower()
                or f_lower in zc.get("regione_nome", "").lower()
                or f_lower in zc.get("zona_codice", "").lower()
            ):
                matching_zones.add(zc.get("zona_codice", ""))

        if matching_zones:
            rows = [r for r in rows if r.get("zona_codice", "") in matching_zones]
        else:
            rows = _filter_by_region_or_zone(rows, filtro)

    if solo_allerte:
        rows = [r for r in rows if _has_any_alert(r)]

    if not rows:
        return f"Nessuna zona trovata per il filtro '{filtro}' nel bollettino di oggi."

    total = len(rows)
    rows = rows[:20]

    header = f"**Bollettino di OGGI** (pubblicato: {pub_date})\n"
    if total > 20:
        header += f"Mostrate {len(rows)} zone su {total} totali.\n"
    header += "\n"

    body = "\n\n".join(_format_zone_row(r) for r in rows)
    return header + body


# ── TOOL 2: get_tomorrow_bulletin ────────────────────────────────────

async def get_tomorrow_bulletin(
    filtro: str = "",
    solo_allerte: bool = False,
) -> str:
    """
    Ottieni i livelli di allerta previsti per DOMANI dal bollettino
    del Dipartimento della Protezione Civile.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede le allerte di domani / previste
    - Domande come "ci sono allerte previste domani in Campania?"

    POI:
    → Se l'utente vuole anche oggi → usa get_current_bulletin
    → Se chiede una data passata → usa get_historical_bulletin

    Parameters:
    - filtro: regione, provincia, comune o codice zona
    - solo_allerte: se True, mostra solo le zone con allerta attiva
    """
    rows = await dpc_client.fetch_bulletin_zone(dpc_client.BULLETIN_TOMORROW_ZONE)
    if not rows:
        return "Nessun dato disponibile per il bollettino di domani."

    pub_date = rows[0].get("data_pubblicazione", "N/D")
    valid_start = rows[0].get("data_validita_inizio", "N/D")

    if filtro:
        zone_comuni = await dpc_client.get_zone_comuni()
        matching_zones = set()
        f_lower = filtro.lower().strip()
        for zc in zone_comuni:
            if (
                f_lower in zc.get("comune_nome", "").lower()
                or f_lower in zc.get("provincia_nome", "").lower()
                or f_lower in zc.get("provincia_sigla", "").lower()
                or f_lower in zc.get("regione_nome", "").lower()
                or f_lower in zc.get("zona_codice", "").lower()
            ):
                matching_zones.add(zc.get("zona_codice", ""))

        if matching_zones:
            rows = [r for r in rows if r.get("zona_codice", "") in matching_zones]
        else:
            rows = _filter_by_region_or_zone(rows, filtro)

    if solo_allerte:
        rows = [r for r in rows if _has_any_alert(r)]

    if not rows:
        return f"Nessuna zona trovata per il filtro '{filtro}' nel bollettino di domani."

    total = len(rows)
    rows = rows[:20]

    header = f"**Bollettino di DOMANI** (pubblicato: {pub_date}, valido da: {valid_start})\n"
    if total > 20:
        header += f"Mostrate {len(rows)} zone su {total} totali.\n"
    header += "\n"

    body = "\n\n".join(_format_zone_row(r) for r in rows)
    return header + body


# ── TOOL 3: get_historical_bulletin ──────────────────────────────────

async def get_historical_bulletin(
    data: str,
    filtro: str = "",
    solo_allerte: bool = False,
) -> str:
    """
    Ottieni il bollettino di allerta per una data passata specifica.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede allerte di una data specifica nel passato
    - Domande come "la Calabria era in allerta il 5 ottobre 2024?"

    NOTA: I dati storici sono disponibili nella repository opendatasicilia.
    Se la data richiesta non è disponibile, viene restituito un messaggio di errore.

    Parameters:
    - data: data nel formato YYYY-MM-DD (es. "2024-10-05")
    - filtro: regione, provincia, comune o codice zona
    - solo_allerte: se True, mostra solo le zone con allerta attiva
    """
    try:
        dt = datetime.strptime(data, "%Y-%m-%d").date()
    except ValueError:
        return f"Formato data non valido: '{data}'. Usa il formato YYYY-MM-DD."

    if dt >= date.today():
        return (
            "La data richiesta non è nel passato. "
            "Usa get_current_bulletin per oggi o get_tomorrow_bulletin per domani."
        )

    try:
        rows = await dpc_client.fetch_historical_bulletin_zone(dt)
    except Exception:
        return (
            f"Bollettino non disponibile per la data {data}. "
            "I dati storici in formato CSV potrebbero non coprire questa data. "
            "Prova con una data più recente."
        )

    if not rows:
        return f"Nessun dato trovato nel bollettino del {data}."

    pub_date = rows[0].get("data_pubblicazione", data)

    if filtro:
        zone_comuni = await dpc_client.get_zone_comuni()
        matching_zones = set()
        f_lower = filtro.lower().strip()
        for zc in zone_comuni:
            if (
                f_lower in zc.get("comune_nome", "").lower()
                or f_lower in zc.get("provincia_nome", "").lower()
                or f_lower in zc.get("provincia_sigla", "").lower()
                or f_lower in zc.get("regione_nome", "").lower()
                or f_lower in zc.get("zona_codice", "").lower()
            ):
                matching_zones.add(zc.get("zona_codice", ""))

        if matching_zones:
            rows = [r for r in rows if r.get("zona_codice", "") in matching_zones]
        else:
            rows = _filter_by_region_or_zone(rows, filtro)

    if solo_allerte:
        rows = [r for r in rows if _has_any_alert(r)]

    if not rows:
        return f"Nessuna zona trovata per il filtro '{filtro}' nel bollettino del {data}."

    total = len(rows)
    rows = rows[:20]

    header = f"**Bollettino storico del {data}** (pubblicato: {pub_date})\n"
    if total > 20:
        header += f"Mostrate {len(rows)} zone su {total} totali.\n"
    header += "\n"

    body = "\n\n".join(_format_zone_row(r) for r in rows)
    return header + body


# ── TOOL 4: get_seismic_zone ─────────────────────────────────────────

_ZONA_SISMICA_DESC = {
    "1": "Zona 1 — Sismicità ALTA (la più pericolosa)",
    "2": "Zona 2 — Sismicità MEDIA",
    "3": "Zona 3 — Sismicità BASSA",
    "3S": "Zona 3S — Sismicità BASSA (sub-zona speciale)",
    "4": "Zona 4 — Sismicità MOLTO BASSA (la meno pericolosa)",
}


async def get_seismic_zone(query: str) -> str:
    """
    Cerca la classificazione sismica di uno o più comuni italiani.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede la zona sismica di un comune
    - Domande sulla pericolosità sismica di un territorio
    - Domande come "qual è la zona sismica di L'Aquila?"

    NON USARE per domande sulle allerte meteo-idro → usa get_current_bulletin.

    Parameters:
    - query: nome del comune, provincia o codice ISTAT (es. "L'Aquila", "Norcia", "066049")
    """
    data = await dpc_client.get_seismic_data()
    if not data:
        return "Errore: impossibile caricare i dati di classificazione sismica."

    q_lower = query.lower().strip()

    # Prioritize exact comune name matches over partial/province matches
    exact_matches = []
    partial_matches = []
    for row in data:
        comune = row.get("COMUNE", "").lower()
        prov = row.get("PROV_CITTA_METROPOLITANA", "").lower()
        sigla = row.get("SIGLA_PROV", "").lower()
        regione = row.get("REGIONE", "").lower()
        cod_istat = row.get("COD_ISTAT_COMUNE", "")
        if q_lower == comune or q_lower == cod_istat:
            exact_matches.append(row)
        elif (
            q_lower in comune
            or q_lower == sigla
            or q_lower in prov
            or q_lower in regione
        ):
            partial_matches.append(row)

    # Use exact matches if any; otherwise fall back to partial
    results = exact_matches if exact_matches else partial_matches

    if not results:
        return (
            f"Nessun comune trovato per '{query}'. "
            "Prova con il nome esatto del comune o il codice ISTAT."
        )

    total = len(results)
    results = results[:20]

    lines = [f"**Classificazione sismica** — risultati per '{query}':\n"]
    if total > 20:
        lines.append(f"(Mostrati {len(results)} su {total} comuni trovati)\n")

    for row in results:
        zona = row.get("ZONA_SISMICA", "N/D")
        desc = _ZONA_SISMICA_DESC.get(zona, f"Zona {zona}")
        lines.append(
            f"  **{row.get('COMUNE', 'N/D')}** "
            f"({row.get('SIGLA_PROV', '')}, {row.get('REGIONE', '')})\n"
            f"    Codice ISTAT: {row.get('COD_ISTAT_COMUNE', 'N/D')}\n"
            f"    {desc}"
        )

    lines.append(
        "\nFonte: Dipartimento della Protezione Civile — "
        "Classificazione sismica aggiornata 2024"
    )
    return "\n\n".join(lines)


# ── TOOL 5: get_latest_radar_product ─────────────────────────────────

async def get_latest_radar_product(product_type: str = "VMI") -> str:
    """
    Ottieni il timestamp dell'ultimo prodotto radar disponibile
    dalla rete radar nazionale della Protezione Civile.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede dati radar meteorologici
    - Domande come "qual è l'ultimo dato radar disponibile?"
    - L'utente vuole sapere se il radar è attivo/aggiornato

    Tipi di prodotto disponibili:
    VMI (Vertical Max Intensity), SRI (Surface Rainfall Intensity),
    SRT1 (Rainfall Rate 1h), CUM3/CUM6/CUM12/CUM24 (pioggia cumulata),
    VIL (Vertically Integrated Liquid), ETM (Echo Top Max),
    POH (Probability of Hail), IR_108, TEMP

    Parameters:
    - product_type: codice prodotto radar (default: VMI)
    """
    pt = product_type.upper().strip()
    if pt not in dpc_client.RADAR_PRODUCT_TYPES:
        return (
            f"Tipo prodotto '{product_type}' non valido. "
            f"Tipi disponibili: {', '.join(dpc_client.RADAR_PRODUCT_TYPES)}"
        )

    try:
        result = await dpc_client.get_latest_radar_product(pt)
    except Exception as e:
        return f"Errore nella richiesta al radar API: {e}"

    products = result.get("lastProducts", [])
    if not products:
        return f"Nessun prodotto radar trovato per il tipo '{pt}'."

    p = products[0]
    ts_ms = p.get("time", 0)
    period = p.get("period", "N/D")

    if ts_ms:
        dt = datetime.utcfromtimestamp(ts_ms / 1000)
        ts_str = dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    else:
        ts_str = "N/D"

    return (
        f"**Ultimo prodotto radar disponibile**\n\n"
        f"  Tipo: {pt}\n"
        f"  Timestamp: {ts_str}\n"
        f"  Periodo: {period}\n"
        f"\nFonte: Rete Radar Nazionale — radar-api.protezionecivile.it"
    )
