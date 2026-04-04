"""
Tool implementations for the Protezione Civile DPC MCP server.

All tools return human-readable Italian text capped at 20 rows.
Designed for Italian PA workers: municipal officers, prefetture,
regional civil protection, and public administration staff.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import dpc_client

# ── Alert level label helpers ────────────────────────────────────────

_ALERT_LABELS = {
    "NESSUNA ALLERTA": "Nessuna allerta (verde)",
    "ALLERTA GIALLA": "Allerta GIALLA (ordinaria)",
    "ALLERTA ARANCIONE": "Allerta ARANCIONE (moderata)",
    "ALLERTA ROSSA": "Allerta ROSSA (elevata)",
}

_ALERT_SEVERITY = {
    "NESSUNA ALLERTA": 0,
    "ALLERTA GIALLA": 1,
    "ALLERTA ARANCIONE": 2,
    "ALLERTA ROSSA": 3,
}

# Mapping region prefixes in zone codes to full region names
_REGION_PREFIX_MAP = {
    "abru": "Abruzzo", "basi": "Basilicata", "cala": "Calabria",
    "camp": "Campania", "emil": "Emilia-Romagna", "friu": "Friuli Venezia Giulia",
    "lazi": "Lazio", "ligu": "Liguria", "lomb": "Lombardia",
    "marc": "Marche", "moli": "Molise", "piem": "Piemonte",
    "pugl": "Puglia", "sard": "Sardegna", "sici": "Sicilia",
    "tosc": "Toscana", "tren": "Trentino-Alto Adige",
    "umbr": "Umbria", "vdao": "Valle d'Aosta", "vene": "Veneto",
}


def _extract_alert_color(raw: str) -> str:
    """Extract the alert label from the full text string."""
    if not raw:
        return "N/D"
    for key, label in _ALERT_LABELS.items():
        if key in raw.upper():
            return label
    return raw.strip()


def _get_max_severity(row: dict) -> int:
    """Get the maximum alert severity from all fields in a row."""
    max_sev = 0
    for field in ["avviso_criticita", "avviso_idrogeologico",
                   "avviso_temporali", "avviso_idraulico"]:
        val = row.get(field, "").upper()
        for key, sev in _ALERT_SEVERITY.items():
            if key in val:
                max_sev = max(max_sev, sev)
    return max_sev


def _severity_emoji(severity: int) -> str:
    if severity == 0:
        return "VERDE"
    elif severity == 1:
        return "GIALLA"
    elif severity == 2:
        return "ARANCIONE"
    elif severity == 3:
        return "ROSSA"
    return "N/D"


def _format_zone_row(row: dict, include_zone_name: bool = False) -> str:
    zona = row.get("zona_codice", "N/D")
    zona_nome = row.get("zona_nome", "")
    max_sev = _get_max_severity(row)
    sev_label = _severity_emoji(max_sev)

    lines = [f"  **Zona {zona}**" + (f" — {zona_nome}" if zona_nome else "")
             + f" [Livello max: {sev_label}]"]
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
    max_sev = _get_max_severity(row)
    sev_label = _severity_emoji(max_sev)

    lines = [f"  **{comune}** ({prov}, {reg}) — zona {zona} "
             f"[Livello max: {sev_label}]"]
    for field, label in [
        ("avviso_criticita", "Criticità"),
        ("avviso_idrogeologico", "Idrogeologico"),
        ("avviso_temporali", "Temporali"),
        ("avviso_idraulico", "Idraulico"),
    ]:
        val = _extract_alert_color(row.get(field, ""))
        lines.append(f"    {label}: {val}")
    return "\n".join(lines)


async def _get_matching_zones(filtro: str) -> set[str]:
    """Get zone codes matching a text filter against the zone-comuni reference."""
    zone_comuni = await dpc_client.get_zone_comuni()
    matching_zones: set[str] = set()
    f_lower = filtro.lower().strip()

    # Also check if the filter matches a region name prefix
    for prefix, region in _REGION_PREFIX_MAP.items():
        if f_lower in region.lower():
            # Find all zones with this prefix
            for zc in zone_comuni:
                code = zc.get("zona_codice", "")
                if code.lower().startswith(prefix):
                    matching_zones.add(code)

    # Also check comuni, province, zone codes directly
    for zc in zone_comuni:
        if (
            f_lower in zc.get("comune_nome", "").lower()
            or f_lower in zc.get("provincia_nome", "").lower()
            or f_lower in zc.get("provincia_sigla", "").lower()
            or f_lower in zc.get("regione_nome", "").lower()
            or f_lower in zc.get("zona_codice", "").lower()
        ):
            matching_zones.add(zc.get("zona_codice", ""))

    return matching_zones


def _has_any_alert(row: dict) -> bool:
    """Check if a row has any alert above green."""
    return _get_max_severity(row) > 0


def _build_summary(rows: list[dict]) -> str:
    """Build a compact summary of alert distribution."""
    counts = {0: 0, 1: 0, 2: 0, 3: 0}
    for row in rows:
        sev = _get_max_severity(row)
        counts[sev] = counts.get(sev, 0) + 1

    parts = []
    if counts[3]:
        parts.append(f"ROSSA: {counts[3]} zone")
    if counts[2]:
        parts.append(f"ARANCIONE: {counts[2]} zone")
    if counts[1]:
        parts.append(f"GIALLA: {counts[1]} zone")
    if counts[0]:
        parts.append(f"Verde: {counts[0]} zone")

    return " | ".join(parts) if parts else "Nessun dato"


# ── TOOL 1: get_current_bulletin ─────────────────────────────────────

async def get_current_bulletin(
    filtro: str = "",
    solo_allerte: bool = False,
    livello_comune: bool = False,
) -> str:
    """
    Ottieni i livelli di allerta idrogeologica, idraulica e temporali
    del bollettino di OGGI, pubblicato dal Dipartimento della Protezione Civile.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede le allerte di oggi / attuali / in corso
    - L'utente chiede il livello di rischio attuale per una zona o comune
    - Domande come "c'è allerta in Sicilia oggi?", "che allerta c'è a Roma?"

    POI:
    → Se l'utente chiede anche domani → usa get_tomorrow_bulletin
    → Se chiede una data passata → usa get_historical_bulletin
    → Se chiede la zona sismica → usa get_seismic_zone (è diverso dall'allerta meteo)

    NON USARE quando l'utente chiede allerte di domani o di date passate.

    Parameters:
    - filtro: regione, provincia, comune o codice zona (es. "Sicilia", "Sic-A", "Palermo", "Roma", "Napoli")
    - solo_allerte: se True, mostra solo le zone con allerta attiva (gialla/arancione/rossa)
    - livello_comune: se True e filtro è un comune specifico, mostra il dettaglio per quel comune
    """
    # If user asks for a specific comune, use the comuni CSV for precise results
    if livello_comune and filtro:
        rows = await dpc_client.fetch_bulletin_comuni(dpc_client.BULLETIN_TODAY_COMUNI)
        if not rows:
            return "Nessun dato disponibile per il bollettino di oggi (livello comuni)."

        pub_date = rows[0].get("data_pubblicazione", "N/D")
        f_lower = filtro.lower().strip()
        filtered = [
            r for r in rows
            if f_lower in r.get("comune_nome", "").lower()
            or f_lower in r.get("provincia_nome", "").lower()
        ]

        if solo_allerte:
            filtered = [r for r in filtered if _has_any_alert(r)]

        if not filtered:
            return f"Nessun comune trovato per '{filtro}' nel bollettino di oggi."

        total = len(filtered)
        filtered = filtered[:20]

        header = f"**Bollettino di OGGI — dettaglio comuni** (pubblicato: {pub_date})\n"
        header += f"Riepilogo: {_build_summary(filtered)}\n"
        if total > 20:
            header += f"Mostrati {len(filtered)} comuni su {total} totali.\n"
        header += "\n"

        body = "\n\n".join(_format_comune_row(r) for r in filtered)
        return header + body

    # Default: zone-level bulletin
    rows = await dpc_client.fetch_bulletin_zone(dpc_client.BULLETIN_TODAY_ZONE)
    if not rows:
        return "Nessun dato disponibile per il bollettino di oggi."

    pub_date = rows[0].get("data_pubblicazione", "N/D")

    # Add zone names from reference data
    zones_ref = await dpc_client.get_zones()
    zone_name_map = {z["zona_codice"]: z["zona_nome"] for z in zones_ref}
    for row in rows:
        row["zona_nome"] = zone_name_map.get(row.get("zona_codice", ""), "")

    # Build summary BEFORE filtering (national overview)
    national_summary = _build_summary(rows)

    if filtro:
        matching_zones = await _get_matching_zones(filtro)
        if matching_zones:
            rows = [r for r in rows if r.get("zona_codice", "") in matching_zones]
        else:
            # Direct fallback: match against zone codes
            f_lower = filtro.lower().strip()
            rows = [r for r in rows
                    if f_lower in r.get("zona_codice", "").lower()
                    or f_lower in r.get("zona_nome", "").lower()]

    if solo_allerte:
        rows = [r for r in rows if _has_any_alert(r)]

    if not rows:
        msg = f"Nessuna zona trovata per il filtro '{filtro}' nel bollettino di oggi."
        if solo_allerte:
            msg += " (con solo_allerte=True: potrebbe non esserci nessuna allerta attiva)"
        return msg

    # Sort by severity (highest first)
    rows.sort(key=lambda r: _get_max_severity(r), reverse=True)

    total = len(rows)
    rows = rows[:20]

    header = f"**Bollettino di OGGI** (pubblicato: {pub_date})\n"
    header += f"Riepilogo nazionale: {national_summary}\n"
    if filtro:
        header += f"Filtro applicato: '{filtro}' — {total} zone corrispondenti\n"
        header += f"Riepilogo filtrato: {_build_summary(rows)}\n"
    if total > 20:
        header += f"Mostrate le prime {len(rows)} zone (su {total}), ordinate per gravità.\n"
    header += "\n"

    body = "\n\n".join(_format_zone_row(r, include_zone_name=True) for r in rows)
    return header + body


# ── TOOL 2: get_tomorrow_bulletin ────────────────────────────────────

async def get_tomorrow_bulletin(
    filtro: str = "",
    solo_allerte: bool = False,
    livello_comune: bool = False,
) -> str:
    """
    Ottieni i livelli di allerta previsti per DOMANI dal bollettino
    del Dipartimento della Protezione Civile.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede le allerte di domani / previste
    - Domande come "ci sono allerte previste domani in Campania?"
    - L'utente vuole pianificare misure preventive per il giorno dopo

    POI:
    → Se l'utente vuole anche oggi → usa get_current_bulletin
    → Se chiede una data passata → usa get_historical_bulletin

    Parameters:
    - filtro: regione, provincia, comune o codice zona
    - solo_allerte: se True, mostra solo le zone con allerta attiva
    - livello_comune: se True e filtro è un comune, mostra il dettaglio per quel comune
    """
    if livello_comune and filtro:
        rows = await dpc_client.fetch_bulletin_comuni(dpc_client.BULLETIN_TOMORROW_COMUNI)
        if not rows:
            return "Nessun dato disponibile per il bollettino di domani (livello comuni)."

        pub_date = rows[0].get("data_pubblicazione", "N/D")
        f_lower = filtro.lower().strip()
        filtered = [
            r for r in rows
            if f_lower in r.get("comune_nome", "").lower()
            or f_lower in r.get("provincia_nome", "").lower()
        ]

        if solo_allerte:
            filtered = [r for r in filtered if _has_any_alert(r)]

        if not filtered:
            return f"Nessun comune trovato per '{filtro}' nel bollettino di domani."

        total = len(filtered)
        filtered = filtered[:20]

        header = f"**Bollettino di DOMANI — dettaglio comuni** (pubblicato: {pub_date})\n"
        header += f"Riepilogo: {_build_summary(filtered)}\n"
        if total > 20:
            header += f"Mostrati {len(filtered)} comuni su {total} totali.\n"
        header += "\n"

        body = "\n\n".join(_format_comune_row(r) for r in filtered)
        return header + body

    rows = await dpc_client.fetch_bulletin_zone(dpc_client.BULLETIN_TOMORROW_ZONE)
    if not rows:
        return "Nessun dato disponibile per il bollettino di domani."

    pub_date = rows[0].get("data_pubblicazione", "N/D")
    valid_start = rows[0].get("data_validita_inizio", "N/D")

    zones_ref = await dpc_client.get_zones()
    zone_name_map = {z["zona_codice"]: z["zona_nome"] for z in zones_ref}
    for row in rows:
        row["zona_nome"] = zone_name_map.get(row.get("zona_codice", ""), "")

    national_summary = _build_summary(rows)

    if filtro:
        matching_zones = await _get_matching_zones(filtro)
        if matching_zones:
            rows = [r for r in rows if r.get("zona_codice", "") in matching_zones]
        else:
            f_lower = filtro.lower().strip()
            rows = [r for r in rows
                    if f_lower in r.get("zona_codice", "").lower()
                    or f_lower in r.get("zona_nome", "").lower()]

    if solo_allerte:
        rows = [r for r in rows if _has_any_alert(r)]

    if not rows:
        msg = f"Nessuna zona trovata per il filtro '{filtro}' nel bollettino di domani."
        if solo_allerte:
            msg += " (nessuna allerta attiva per il filtro indicato)"
        return msg

    rows.sort(key=lambda r: _get_max_severity(r), reverse=True)

    total = len(rows)
    rows = rows[:20]

    header = f"**Bollettino di DOMANI** (pubblicato: {pub_date}, valido da: {valid_start})\n"
    header += f"Riepilogo nazionale: {national_summary}\n"
    if filtro:
        header += f"Filtro applicato: '{filtro}' — {total} zone corrispondenti\n"
        header += f"Riepilogo filtrato: {_build_summary(rows)}\n"
    if total > 20:
        header += f"Mostrate le prime {len(rows)} zone (su {total}), ordinate per gravità.\n"
    header += "\n"

    body = "\n\n".join(_format_zone_row(r, include_zone_name=True) for r in rows)
    return header + body


# ── TOOL 3: get_historical_bulletin ──────────────────────────────────

async def get_historical_bulletin(
    data: str,
    filtro: str = "",
    solo_allerte: bool = False,
) -> str:
    """
    Ottieni il bollettino di allerta per una data passata specifica,
    dall'archivio ufficiale del Dipartimento della Protezione Civile.
    Dati disponibili dal 1 gennaio 2020 ad oggi.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede allerte di una data specifica nel passato
    - Domande come "la Calabria era in allerta il 5 ottobre 2024?"
    - Verifiche storiche di eventi meteo passati
    - Analisi di allerte durante specifici eventi calamitosi

    NOTA: I dati storici provengono dal repository ufficiale pcm-dpc su GitHub.
    Disponibili dal 2020-01-01.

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

    if dt < date(2020, 1, 1):
        return (
            "I bollettini storici digitali sono disponibili solo dal 1 gennaio 2020. "
            f"La data richiesta ({data}) è precedente."
        )

    try:
        rows = await dpc_client.fetch_historical_geojson(dt, period="today")
    except FileNotFoundError as e:
        return str(e)
    except Exception as e:
        return (
            f"Errore nel recupero del bollettino storico per {data}: {e}\n"
            "Il file potrebbe non essere disponibile nel repository ufficiale."
        )

    if not rows:
        return f"Nessun dato trovato nel bollettino del {data}."

    national_summary = _build_summary(rows)

    if filtro:
        f_lower = filtro.lower().strip()
        filtered = []
        for row in rows:
            zona_code = row.get("zona_codice", "").lower()
            zona_nome = row.get("zona_nome", "").lower()
            comuni = row.get("comuni", [])
            comuni_lower = [c.lower() for c in comuni] if comuni else []

            if (
                f_lower in zona_code
                or f_lower in zona_nome
                or any(f_lower in c for c in comuni_lower)
            ):
                filtered.append(row)
            else:
                # Check region prefix mapping
                for prefix, region in _REGION_PREFIX_MAP.items():
                    if f_lower in region.lower() and zona_code.startswith(prefix):
                        filtered.append(row)
                        break

        rows = filtered

    if solo_allerte:
        rows = [r for r in rows if _has_any_alert(r)]

    if not rows:
        return f"Nessuna zona trovata per il filtro '{filtro}' nel bollettino del {data}."

    rows.sort(key=lambda r: _get_max_severity(r), reverse=True)

    total = len(rows)
    rows = rows[:20]

    header = f"**Bollettino storico del {data}**\n"
    header += f"Riepilogo nazionale: {national_summary}\n"
    if filtro:
        header += f"Filtro applicato: '{filtro}' — {total} zone corrispondenti\n"
        header += f"Riepilogo filtrato: {_build_summary(rows)}\n"
    if total > 20:
        header += f"Mostrate le prime {len(rows)} zone (su {total}), ordinate per gravità.\n"
    header += "\n"

    body = "\n\n".join(_format_zone_row(r, include_zone_name=True) for r in rows)

    # For historical data, also mention which comuni were in the zone if available
    for row in rows:
        comuni = row.get("comuni", [])
        if comuni and filtro:
            # If user filtered by a specific area, show the comuni list
            f_lower = filtro.lower().strip()
            matching_comuni = [c for c in comuni if f_lower in c.lower()]
            if matching_comuni:
                body += f"\n\n  Comuni trovati nella zona {row.get('zona_codice', '')}: "
                body += ", ".join(matching_comuni[:15])
                if len(matching_comuni) > 15:
                    body += f" (e altri {len(matching_comuni) - 15})"

    return header + body


# ── TOOL 4: get_seismic_zone ─────────────────────────────────────────

_ZONA_SISMICA_DESC = {
    "1": "Zona 1 — Sismicità ALTA (la più pericolosa, PGA > 0.25g)",
    "2": "Zona 2 — Sismicità MEDIA (PGA 0.15–0.25g)",
    "2A": "Zona 2A — Sismicità MEDIA (sub-zona)",
    "2B": "Zona 2B — Sismicità MEDIA (sub-zona)",
    "3": "Zona 3 — Sismicità BASSA (PGA 0.05–0.15g)",
    "3S": "Zona 3S — Sismicità BASSA (sub-zona speciale, obbligo progettazione antisismica)",
    "4": "Zona 4 — Sismicità MOLTO BASSA (PGA < 0.05g, la meno pericolosa)",
}


async def get_seismic_zone(query: str) -> str:
    """
    Cerca la classificazione sismica di uno o più comuni italiani.
    Restituisce la zona sismica (1-4) con descrizione della pericolosità.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede la zona sismica di un comune
    - Domande sulla pericolosità sismica / classificazione sismica
    - Domande come "qual è la zona sismica di L'Aquila?"
    - L'utente deve verificare obblighi normativi legati alla zona sismica
    - Pianificazione urbanistica e edilizia in relazione al rischio sismico

    NON USARE per domande sulle allerte meteo-idro → usa get_current_bulletin.
    La zona sismica è una classificazione STATICA del territorio,
    non cambia giorno per giorno come le allerte meteo.

    Parameters:
    - query: nome del comune, provincia, sigla provincia, regione o codice ISTAT
             (es. "L'Aquila", "Norcia", "RM", "Lazio", "066049")
             Per cercare più comuni, separarli con virgola: "L'Aquila, Norcia, Amatrice"
    """
    data = await dpc_client.get_seismic_data()
    if not data:
        return "Errore: impossibile caricare i dati di classificazione sismica."

    # Handle multiple comma-separated queries
    queries = [q.strip() for q in query.split(",") if q.strip()]
    if not queries:
        return "Specifica almeno un comune, provincia o regione da cercare."

    all_results: list[dict] = []
    queries_not_found: list[str] = []

    for q in queries:
        q_lower = q.lower().strip()

        exact_matches = []
        partial_matches = []
        for row in data:
            comune = row.get("COMUNE", "").lower()
            prov = row.get("PROV_CITTA_METROPOLITANA", "").lower()
            sigla = row.get("SIGLA_PROV", "").lower()
            regione = row.get("REGIONE", "").lower()
            cod_istat = row.get("COD_ISTAT_COMUNE", "").strip()

            if q_lower == comune or q_lower == cod_istat.lower():
                exact_matches.append(row)
            elif q_lower == sigla:
                # Exact sigla match (e.g. "RM", "AQ") — treat as high-quality match
                exact_matches.append(row)
            elif (
                (len(q_lower) > 2 and q_lower in comune)
                or (len(q_lower) > 4 and q_lower in prov)
                or (len(q_lower) > 3 and q_lower in regione)
            ):
                partial_matches.append(row)

        matches = exact_matches if exact_matches else partial_matches
        if matches:
            all_results.extend(matches)
        else:
            queries_not_found.append(q)

    if not all_results:
        return (
            f"Nessun comune trovato per '{query}'. "
            "Prova con il nome esatto del comune, la sigla della provincia (es. 'AQ', 'RM') "
            "o il codice ISTAT."
        )

    # Deduplicate by ISTAT code
    seen = set()
    unique_results = []
    for row in all_results:
        istat = row.get("COD_ISTAT_COMUNE", "")
        if istat not in seen:
            seen.add(istat)
            unique_results.append(row)

    # Sort by zona sismica (most dangerous first), then by name
    unique_results.sort(
        key=lambda r: (r.get("ZONA_SISMICA", "9"), r.get("COMUNE", "")))

    total = len(unique_results)
    results = unique_results[:20]

    # Build summary of zone distribution
    zone_counts: dict[str, int] = {}
    for row in unique_results:
        z = row.get("ZONA_SISMICA", "N/D")
        zone_counts[z] = zone_counts.get(z, 0) + 1
    summary_parts = []
    for z in sorted(zone_counts.keys()):
        desc = _ZONA_SISMICA_DESC.get(z, f"Zona {z}")
        summary_parts.append(f"Zona {z}: {zone_counts[z]} comuni")

    lines = [f"**Classificazione sismica** — risultati per '{query}':\n"]
    lines.append(f"Riepilogo: {' | '.join(summary_parts)}\n")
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

    if queries_not_found:
        lines.append(f"\nNon trovati: {', '.join(queries_not_found)}")

    lines.append(
        "\nFonte: Dipartimento della Protezione Civile — "
        "Classificazione sismica aggiornata 2024\n"
        "Nota: Zona 1 = massima pericolosità sismica, Zona 4 = minima."
    )
    return "\n\n".join(lines)


# ── TOOL 5: get_latest_radar_product ─────────────────────────────────

_RADAR_PRODUCT_DESC = {
    "VMI": "Vertical Max Intensity — massima intensità verticale del segnale radar",
    "SRI": "Surface Rainfall Intensity — intensità di pioggia al suolo (mm/h)",
    "SRT1": "Surface Rainfall Total 1h — pioggia cumulata nell'ultima ora (mm)",
    "CUM3": "Pioggia cumulata ultime 3 ore (mm)",
    "CUM6": "Pioggia cumulata ultime 6 ore (mm)",
    "CUM12": "Pioggia cumulata ultime 12 ore (mm)",
    "CUM24": "Pioggia cumulata ultime 24 ore (mm)",
    "VIL": "Vertically Integrated Liquid — contenuto d'acqua integrato (kg/m²)",
    "ETM": "Echo Top Max — quota massima dell'eco radar (km)",
    "POH": "Probability of Hail — probabilità di grandine (%)",
    "IR_108": "Immagine infrarosso 10.8 μm (satellite)",
    "TEMP": "Temperatura (analisi sinottica)",
}


async def get_latest_radar_product(product_type: str = "VMI") -> str:
    """
    Ottieni il timestamp dell'ultimo prodotto radar disponibile
    dalla rete radar nazionale della Protezione Civile.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede dati radar meteorologici
    - Domande come "qual è l'ultimo dato radar disponibile?"
    - L'utente vuole sapere se il radar è attivo/aggiornato
    - Verifica operatività della rete radar nazionale

    Tipi di prodotto disponibili:
    VMI (intensità verticale max), SRI (intensità pioggia al suolo),
    SRT1 (pioggia ultima ora), CUM3/CUM6/CUM12/CUM24 (pioggia cumulata),
    VIL (contenuto acqua), ETM (quota max eco), POH (probabilità grandine),
    IR_108 (infrarosso satellite), TEMP (temperatura)

    Parameters:
    - product_type: codice prodotto radar (default: VMI).
                    Usa "ALL" per ottenere lo stato di tutti i prodotti.
    """
    pt = product_type.upper().strip()

    # Special mode: show all products
    if pt == "ALL":
        lines = ["**Stato rete radar nazionale — tutti i prodotti**\n"]
        for ptype in dpc_client.RADAR_PRODUCT_TYPES:
            try:
                result = await dpc_client.get_latest_radar_product(ptype)
                products = result.get("lastProducts", [])
                if products:
                    p = products[0]
                    ts_ms = p.get("time", 0)
                    if ts_ms:
                        dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
                        ts_str = dt.strftime("%Y-%m-%d %H:%M UTC")
                    else:
                        ts_str = "N/D"
                    desc = _RADAR_PRODUCT_DESC.get(ptype, "")
                    lines.append(f"  **{ptype}** — ultimo: {ts_str}")
                    if desc:
                        lines.append(f"    {desc}")
                else:
                    lines.append(f"  **{ptype}** — nessun dato disponibile")
            except Exception:
                lines.append(f"  **{ptype}** — errore nella richiesta")
        lines.append(
            "\nFonte: Rete Radar Nazionale — radar-api.protezionecivile.it"
        )
        return "\n".join(lines)

    if pt not in dpc_client.RADAR_PRODUCT_TYPES:
        return (
            f"Tipo prodotto '{product_type}' non valido.\n"
            f"Tipi disponibili: {', '.join(dpc_client.RADAR_PRODUCT_TYPES)}\n"
            "Usa product_type='ALL' per vedere lo stato di tutti i prodotti."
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
        dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
        ts_str = dt.strftime("%Y-%m-%d %H:%M:%S UTC")
        # Calculate age
        age_minutes = (datetime.now(tz=timezone.utc) - dt).total_seconds() / 60
        if age_minutes < 60:
            age_str = f"{int(age_minutes)} minuti fa"
        elif age_minutes < 1440:
            age_str = f"{int(age_minutes / 60)} ore fa"
        else:
            age_str = f"{int(age_minutes / 1440)} giorni fa"
    else:
        ts_str = "N/D"
        age_str = "N/D"

    desc = _RADAR_PRODUCT_DESC.get(pt, "Prodotto radar")

    return (
        f"**Ultimo prodotto radar disponibile**\n\n"
        f"  Tipo: {pt}\n"
        f"  Descrizione: {desc}\n"
        f"  Timestamp: {ts_str}\n"
        f"  Aggiornamento: {age_str}\n"
        f"  Intervallo: {period}\n"
        f"\nFonte: Rete Radar Nazionale — radar-api.protezionecivile.it"
    )


# ── TOOL 6: get_alert_summary ────────────────────────────────────────

async def get_alert_summary() -> str:
    """
    Ottieni un riepilogo nazionale completo delle allerte attive oggi e domani,
    con dettaglio per regione. Mostra quante zone per regione sono in allerta
    e di quale colore.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede un quadro generale delle allerte nazionali
    - Domande come "qual è la situazione allerte in Italia?"
    - L'utente vuole sapere "quante regioni sono in allerta?"
    - Riepilogo per riunioni di coordinamento / sala operativa
    - Domande come "quali regioni hanno allerta arancione o rossa?"

    NON USARE quando l'utente chiede una zona/regione specifica → usa get_current_bulletin.
    """
    rows_today = await dpc_client.fetch_bulletin_zone(dpc_client.BULLETIN_TODAY_ZONE)
    rows_tomorrow = await dpc_client.fetch_bulletin_zone(dpc_client.BULLETIN_TOMORROW_ZONE)

    if not rows_today:
        return "Nessun dato disponibile per il bollettino di oggi."

    pub_date = rows_today[0].get("data_pubblicazione", "N/D")

    # Build per-region aggregation
    def aggregate_by_region(rows: list[dict]) -> dict[str, dict]:
        regions: dict[str, dict] = {}
        for row in rows:
            zona_code = row.get("zona_codice", "")
            prefix = zona_code.split("-")[0].lower() if "-" in zona_code else ""
            region = _REGION_PREFIX_MAP.get(prefix, prefix.capitalize())

            if region not in regions:
                regions[region] = {"total": 0, "rossa": 0, "arancione": 0, "gialla": 0, "verde": 0}

            regions[region]["total"] += 1
            sev = _get_max_severity(row)
            if sev == 3:
                regions[region]["rossa"] += 1
            elif sev == 2:
                regions[region]["arancione"] += 1
            elif sev == 1:
                regions[region]["gialla"] += 1
            else:
                regions[region]["verde"] += 1

        return regions

    regions_today = aggregate_by_region(rows_today)
    regions_tomorrow = aggregate_by_region(rows_tomorrow) if rows_tomorrow else {}

    # National totals
    total_zones = len(rows_today)
    total_alert = sum(1 for r in rows_today if _has_any_alert(r))
    total_rossa = sum(1 for r in rows_today if _get_max_severity(r) == 3)
    total_arancione = sum(1 for r in rows_today if _get_max_severity(r) == 2)
    total_gialla = sum(1 for r in rows_today if _get_max_severity(r) == 1)

    lines = [
        f"**RIEPILOGO ALLERTE NAZIONALI** (pubblicato: {pub_date})\n",
        f"Zone totali monitorate: {total_zones}",
        f"Zone con allerta attiva OGGI: {total_alert}",
    ]
    if total_rossa:
        lines.append(f"  ROSSA (elevata): {total_rossa} zone")
    if total_arancione:
        lines.append(f"  ARANCIONE (moderata): {total_arancione} zone")
    if total_gialla:
        lines.append(f"  GIALLA (ordinaria): {total_gialla} zone")
    lines.append("")

    # Per-region detail (only regions with alerts, sorted by severity)
    alert_regions = {
        k: v for k, v in regions_today.items()
        if v["rossa"] or v["arancione"] or v["gialla"]
    }

    if alert_regions:
        lines.append("**Dettaglio per regione (OGGI) — solo regioni con allerta:**\n")
        sorted_regions = sorted(
            alert_regions.items(),
            key=lambda x: (x[1]["rossa"], x[1]["arancione"], x[1]["gialla"]),
            reverse=True
        )
        for region, counts in sorted_regions:
            parts = []
            if counts["rossa"]:
                parts.append(f"ROSSA: {counts['rossa']}")
            if counts["arancione"]:
                parts.append(f"ARANCIONE: {counts['arancione']}")
            if counts["gialla"]:
                parts.append(f"GIALLA: {counts['gialla']}")
            if counts["verde"]:
                parts.append(f"verde: {counts['verde']}")
            lines.append(f"  **{region}** ({counts['total']} zone): {' | '.join(parts)}")
    else:
        lines.append("Nessuna allerta attiva in Italia oggi.")

    # Tomorrow comparison
    if rows_tomorrow:
        total_alert_tomorrow = sum(1 for r in rows_tomorrow if _has_any_alert(r))
        total_rossa_tomorrow = sum(1 for r in rows_tomorrow if _get_max_severity(r) == 3)
        total_arancione_tomorrow = sum(1 for r in rows_tomorrow if _get_max_severity(r) == 2)
        total_gialla_tomorrow = sum(1 for r in rows_tomorrow if _get_max_severity(r) == 1)

        lines.append(f"\n**DOMANI — previsione:**")
        lines.append(f"Zone con allerta: {total_alert_tomorrow}")
        if total_rossa_tomorrow:
            lines.append(f"  ROSSA: {total_rossa_tomorrow}")
        if total_arancione_tomorrow:
            lines.append(f"  ARANCIONE: {total_arancione_tomorrow}")
        if total_gialla_tomorrow:
            lines.append(f"  GIALLA: {total_gialla_tomorrow}")

        # Show change
        delta = total_alert_tomorrow - total_alert
        if delta > 0:
            lines.append(f"  Tendenza: +{delta} zone in allerta rispetto a oggi")
        elif delta < 0:
            lines.append(f"  Tendenza: {delta} zone in allerta rispetto a oggi (miglioramento)")
        else:
            lines.append("  Tendenza: situazione stabile")

    lines.append(
        "\nFonte: Dipartimento della Protezione Civile — protezionecivile.gov.it"
    )
    return "\n".join(lines)


# ── TOOL 7: get_zone_info ────────────────────────────────────────────

async def get_zone_info(query: str) -> str:
    """
    Cerca informazioni su una zona di allerta o mostra quali zone di allerta
    coprono una regione, provincia o comune specifico.

    USA QUESTO STRUMENTO QUANDO:
    - L'utente chiede "in quale zona di allerta si trova il comune X?"
    - L'utente vuole la lista delle zone di una regione
    - Domande come "quali sono le zone di allerta della Calabria?"
    - L'utente deve sapere il codice zona per il proprio territorio

    Parameters:
    - query: nome del comune, provincia, regione o codice zona
             (es. "Catanzaro", "Calabria", "Camp-A", "Napoli")
    """
    zone_comuni = await dpc_client.get_zone_comuni()
    zones_ref = await dpc_client.get_zones()
    zone_name_map = {z["zona_codice"]: z["zona_nome"] for z in zones_ref}

    if not zone_comuni:
        return "Errore: impossibile caricare i dati delle zone di allerta."

    q_lower = query.lower().strip()

    # First check if query matches a zone code directly (exact or prefix match)
    direct_zone = [z for z in zones_ref if q_lower == z.get("zona_codice", "").lower()]
    # Also try prefix match: "Sic-A" should match "Sici-A"
    if not direct_zone and "-" in q_lower:
        prefix, suffix = q_lower.rsplit("-", 1)
        direct_zone = [
            z for z in zones_ref
            if z.get("zona_codice", "").lower().startswith(prefix)
            and z.get("zona_codice", "").lower().endswith(f"-{suffix}")
        ]
    if direct_zone:
        zone_code = direct_zone[0]["zona_codice"]
        zone_name = direct_zone[0]["zona_nome"]
        comuni_in_zone = [
            zc for zc in zone_comuni
            if zc.get("zona_codice", "") == zone_code
        ]
        total_comuni = len(comuni_in_zone)
        sample = comuni_in_zone[:20]

        lines = [
            f"**Zona {zone_code}** — {zone_name}\n",
            f"Comuni nella zona: {total_comuni}",
        ]
        if total_comuni > 20:
            lines.append(f"(Mostrati primi 20 su {total_comuni})\n")
        else:
            lines.append("")

        for c in sample:
            lines.append(
                f"  {c.get('comune_nome', 'N/D')} "
                f"({c.get('provincia_sigla', '')}, {c.get('regione_nome', '')})"
            )
        return "\n".join(lines)

    # Find matching zone-comuni entries (skip entries with blank zone codes)
    matching = []
    for zc in zone_comuni:
        if not zc.get("zona_codice", "").strip():
            continue
        if (
            q_lower in zc.get("comune_nome", "").lower()
            or q_lower in zc.get("provincia_nome", "").lower()
            or q_lower == zc.get("provincia_sigla", "").lower()
            or q_lower in zc.get("regione_nome", "").lower()
            or q_lower in zc.get("zona_codice", "").lower()
        ):
            matching.append(zc)

    if not matching:
        return (
            f"Nessun risultato per '{query}'. "
            "Prova con il nome di un comune, provincia, regione o codice zona."
        )

    # Group by zone
    zones_found: dict[str, list[dict]] = {}
    for zc in matching:
        code = zc.get("zona_codice", "N/D")
        if code not in zones_found:
            zones_found[code] = []
        zones_found[code].append(zc)

    lines = [f"**Zone di allerta per '{query}'**\n"]
    lines.append(f"Zone trovate: {len(zones_found)}\n")

    count = 0
    for zone_code, comuni in sorted(zones_found.items()):
        if count >= 20:
            lines.append(
                f"\n... e altre {len(zones_found) - 20} zone. "
                "Restringi la ricerca per vederne di più."
            )
            break
        zone_name = zone_name_map.get(zone_code, "")
        region = comuni[0].get("regione_nome", "") if comuni else ""

        lines.append(
            f"  **{zone_code}** — {zone_name} ({region})"
        )
        # If searching by a specific comune, highlight it
        comune_names = [c.get("comune_nome", "") for c in comuni]
        if len(comune_names) <= 5:
            lines.append(f"    Comuni: {', '.join(comune_names)}")
        else:
            lines.append(
                f"    {len(comune_names)} comuni, tra cui: "
                f"{', '.join(comune_names[:5])}..."
            )
        count += 1

    return "\n".join(lines)
