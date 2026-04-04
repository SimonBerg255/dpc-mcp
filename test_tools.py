"""
Live verification — calls real APIs. Must exit 0 before server is done.
Run: python3 test_tools.py
"""
import asyncio
import sys
import traceback

from tools_dpc import (
    get_current_bulletin,
    get_tomorrow_bulletin,
    get_historical_bulletin,
    get_seismic_zone,
    get_latest_radar_product,
    get_alert_summary,
    get_zone_info,
)

results = []


def test(name: str, coro, *args, **kwargs):
    print(f"\n{'=' * 60}")
    print(f"TEST: {name}")
    print(f"{'=' * 60}")
    try:
        result = asyncio.run(coro(*args, **kwargs))
        print(f"Output ({len(result)} chars):")
        print(result[:600])
        if len(result) > 600:
            print(f"... ({len(result) - 600} more chars)")
        if len(result) < 20:
            raise ValueError(f"Response too short: '{result}'")
        results.append((name, True, None))
        print("PASS")
    except Exception as e:
        traceback.print_exc()
        results.append((name, False, str(e)))
        print(f"FAIL: {e}")


# ═══════════════════════════════════════════════════════════════
# TOOL 1: get_current_bulletin — stress test
# ═══════════════════════════════════════════════════════════════
test("current_bulletin: no filter",
     get_current_bulletin)
test("current_bulletin: Sicilia",
     get_current_bulletin, filtro="Sicilia")
test("current_bulletin: Calabria solo_allerte",
     get_current_bulletin, filtro="Calabria", solo_allerte=True)
test("current_bulletin: Roma livello_comune",
     get_current_bulletin, filtro="Roma", livello_comune=True)
test("current_bulletin: Napoli livello_comune",
     get_current_bulletin, filtro="Napoli", livello_comune=True)
test("current_bulletin: zone code Abru-A",
     get_current_bulletin, filtro="Abru-A")
test("current_bulletin: nonexistent zone",
     get_current_bulletin, filtro="Zzzzz")

# ═══════════════════════════════════════════════════════════════
# TOOL 2: get_tomorrow_bulletin — stress test
# ═══════════════════════════════════════════════════════════════
test("tomorrow_bulletin: Campania",
     get_tomorrow_bulletin, filtro="Campania")
test("tomorrow_bulletin: Lombardia solo_allerte",
     get_tomorrow_bulletin, filtro="Lombardia", solo_allerte=True)
test("tomorrow_bulletin: Milano livello_comune",
     get_tomorrow_bulletin, filtro="Milano", livello_comune=True)

# ═══════════════════════════════════════════════════════════════
# TOOL 3: get_historical_bulletin — stress test (pcm-dpc GeoJSON)
# ═══════════════════════════════════════════════════════════════
test("historical: 2024-10-05 (no filter)",
     get_historical_bulletin, data="2024-10-05")
test("historical: 2024-10-05 Calabria",
     get_historical_bulletin, data="2024-10-05", filtro="Calabria")
test("historical: 2024-10-05 solo_allerte",
     get_historical_bulletin, data="2024-10-05", solo_allerte=True)
test("historical: 2024-01-01",
     get_historical_bulletin, data="2024-01-01")
test("historical: 2020-01-01 (earliest)",
     get_historical_bulletin, data="2020-01-01")
test("historical: bad date format",
     get_historical_bulletin, data="05/10/2024")
test("historical: future date",
     get_historical_bulletin, data="2099-01-01")
test("historical: pre-2020 date",
     get_historical_bulletin, data="2019-12-31")

# ═══════════════════════════════════════════════════════════════
# TOOL 4: get_seismic_zone — stress test
# ═══════════════════════════════════════════════════════════════
test("seismic: L'Aquila",
     get_seismic_zone, query="L'Aquila")
test("seismic: Norcia",
     get_seismic_zone, query="Norcia")
test("seismic: Amatrice",
     get_seismic_zone, query="Amatrice")
test("seismic: multi-query L'Aquila,Norcia,Amatrice",
     get_seismic_zone, query="L'Aquila, Norcia, Amatrice")
test("seismic: by province sigla AQ",
     get_seismic_zone, query="AQ")
test("seismic: by province sigla RM",
     get_seismic_zone, query="RM")
test("seismic: nonexistent",
     get_seismic_zone, query="Nonexistentville")

# ═══════════════════════════════════════════════════════════════
# TOOL 5: get_latest_radar_product — stress test
# ═══════════════════════════════════════════════════════════════
test("radar: VMI",
     get_latest_radar_product, product_type="VMI")
test("radar: SRI",
     get_latest_radar_product, product_type="SRI")
test("radar: POH (hail)",
     get_latest_radar_product, product_type="POH")
test("radar: CUM24",
     get_latest_radar_product, product_type="CUM24")
test("radar: ALL products",
     get_latest_radar_product, product_type="ALL")
test("radar: invalid type",
     get_latest_radar_product, product_type="INVALID")

# ═══════════════════════════════════════════════════════════════
# TOOL 6: get_alert_summary — national overview
# ═══════════════════════════════════════════════════════════════
test("alert_summary: national",
     get_alert_summary)

# ═══════════════════════════════════════════════════════════════
# TOOL 7: get_zone_info — zone lookup
# ═══════════════════════════════════════════════════════════════
test("zone_info: Calabria",
     get_zone_info, query="Calabria")
test("zone_info: specific zone Sic-A",
     get_zone_info, query="Sic-A")
test("zone_info: comune Catanzaro",
     get_zone_info, query="Catanzaro")
test("zone_info: Napoli",
     get_zone_info, query="Napoli")

# ═══════════════════════════════════════════════════════════════
# SUMMARY
# ═══════════════════════════════════════════════════════════════
print(f"\n{'=' * 60}")
print("VERIFICATION SUMMARY")
print(f"{'=' * 60}")
for name, ok, err in results:
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {name}" + (f" -- {err}" if err else ""))

passed = sum(1 for _, ok, _ in results if ok)
total = len(results)
print(f"\n{passed}/{total} passed")

if passed < total:
    print("\nNOT DONE — fix failing tools and re-run")
    sys.exit(1)
else:
    print("\nALL PASSED — server ready for Intric")
    sys.exit(0)
