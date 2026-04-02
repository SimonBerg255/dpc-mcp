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
)

results = []


def test(name: str, coro, *args, **kwargs):
    print(f"\n{'=' * 55}")
    print(f"TEST: {name}")
    print(f"{'=' * 55}")
    try:
        result = asyncio.run(coro(*args, **kwargs))
        print(f"Output ({len(result)} chars):")
        print(result[:500])
        if len(result) < 20:
            raise ValueError(f"Response too short: '{result}'")
        results.append((name, True, None))
        print("✅ PASS")
    except Exception as e:
        traceback.print_exc()
        results.append((name, False, str(e)))
        print(f"❌ FAIL: {e}")


# ── Run tests ────────────────────────────────────────────────────────

test("get_current_bulletin (no filter)", get_current_bulletin)
test("get_current_bulletin (Sicilia)", get_current_bulletin, filtro="Sicilia")
test("get_current_bulletin (solo_allerte)", get_current_bulletin, solo_allerte=True)
test("get_tomorrow_bulletin (Campania)", get_tomorrow_bulletin, filtro="Campania")
test("get_historical_bulletin (2026-03-30)", get_historical_bulletin, data="2026-03-30")
test("get_seismic_zone (L'Aquila)", get_seismic_zone, query="L'Aquila")
test("get_seismic_zone (Norcia)", get_seismic_zone, query="Norcia")
test("get_seismic_zone (Amatrice)", get_seismic_zone, query="Amatrice")
test("get_latest_radar_product (VMI)", get_latest_radar_product, product_type="VMI")

# ── Summary ──────────────────────────────────────────────────────────
print(f"\n{'=' * 55}")
print("VERIFICATION SUMMARY")
print(f"{'=' * 55}")
for name, ok, err in results:
    mark = "✅" if ok else "❌"
    print(f"  {mark} {name}" + (f" — {err}" if err else ""))

passed = sum(1 for _, ok, _ in results if ok)
print(f"\n{passed}/{len(results)} passed")

if passed < len(results):
    print("\n❌ NOT DONE — fix failing tools and re-run")
    sys.exit(1)
else:
    print("\n🎉 ALL PASSED — server ready for Intric")
    sys.exit(0)
