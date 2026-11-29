"""Summarize raw lkl-perf measurements (nearest-rank p95)."""
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).parent / "results"


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def stats(values):
    v = sorted(values)
    return {
        "n": len(v),
        "median_ms": round(statistics.median(v), 2),
        "p95_ms": round(v[math.ceil(0.95 * len(v)) - 1], 2),
        "min_ms": round(v[0], 2),
        "max_ms": round(v[-1], 2),
    }


def browser_values(mode, section, field):
    rows = [r for block in (1, 2) for r in read(f"perf-{mode}{block}.json")[section]]
    if field == "ui":
        return [r["ui_ms"] for r in rows]
    out = []
    for r in rows:
        hits = [x["duration_ms"] for x in r["resources"] if x["path"] == field]
        if len(hits) != 1:
            raise RuntimeError(f"Expected one {field} resource, got {len(hits)}")
        out.append(hits[0])
    return out


def db_values(mode, names):
    result = []
    for block in (1, 2):
        samples = read(f"perf_{mode}{block}.json")["samples_ms"]
        result.extend(sum(row) for row in zip(*(samples[name] for name in names)))
    return result


summary = {}
for mode in ("on", "off"):
    for key, section, field in [
        ("recipe_ui", "recipe", "ui"),
        ("recipe_api", "recipe", "/api/recipes"),
        ("admin_ui", "admin_sales_screen", "ui"),
        ("admin_sales_api", "admin_sales_screen", "/api/admin/stats/sales"),
        ("admin_popular_api", "admin_sales_screen", "/api/admin/stats/popular"),
    ]:
        summary.setdefault(key, {})[mode] = stats(browser_values(mode, section, field))
    for key, names in [
        ("recipe_db_list", ["recipe_list"]),
        ("recipe_db_count", ["recipe_count"]),
        ("recipe_db_sum", ["recipe_list", "recipe_count"]),
        ("sales_db_total", ["sales_total"]),
        ("sales_db_daily", ["sales_daily"]),
        ("sales_db_sum", ["sales_total", "sales_daily"]),
    ]:
        summary.setdefault(key, {})[mode] = stats(db_values(mode, names))
    summary.setdefault("sales_db_popular", {})[mode] = stats(
        read(f"perf_popular_{mode}.json")["samples_ms"]["sales_popular"]
    )
    for key in ("recipe", "sales"):
        samples = (
            read(f"perf-load-{mode}.json")["samples_ms"][key]
            + read(f"perf-load-{mode}2.json")["samples_ms"][key]
        )
        summary.setdefault("load_" + key, {})[mode] = stats(samples)

for values in summary.values():
    on = values["on"]["median_ms"]
    off = values["off"]["median_ms"]
    values["median_saved_ms"] = round(off - on, 2)
    values["median_improvement_pct"] = round((off - on) / off * 100, 1)

(ROOT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))
