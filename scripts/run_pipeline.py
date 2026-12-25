#!/usr/bin/env python3
"""Build the retail membership analytics warehouse from raw CSVs using DuckDB + SQL.

Run from any directory:
    python scripts/run_pipeline.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "retail_membership.duckdb"
SQL_DIR = ROOT / "sql"
SQL_ORDER = [
    "00_setup.sql",
    "10_staging.sql",
    "20_intermediate.sql",
    "31_rfm.sql",
    "32_promotions.sql",
    "33_campaigns.sql",
    "34_matching.sql",
    "35_playbook.sql",
    "90_quality_checks.sql",
]


def main() -> int:
    os.chdir(ROOT)
    raw = ROOT / "data" / "raw"
    required = [
        "transaction_data.csv",
        "product.csv",
        "campaign_desc.csv",
        "campaign_table.csv",
        "coupon.csv",
        "coupon_redempt.csv",
        "hh_demographic.csv",
    ]
    missing = [name for name in required if not (raw / name).exists()]
    if missing:
        print("Missing raw files:", ", ".join(missing))
        print("Run: python scripts/download_data.py")
        return 1

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    t0 = time.time()
    try:
        for filename in SQL_ORDER:
            started = time.time()
            sql = (SQL_DIR / filename).read_text(encoding="utf-8")
            con.execute(sql)
            print(f"[ok] {filename:<24} {time.time() - started:6.1f}s", flush=True)

        print("\nQuality checks")
        checks = con.execute(
            "SELECT check_name, expected, actual, passed FROM audit.quality_checks ORDER BY check_name"
        ).fetchall()
        failed = []
        for name, expected, actual, passed in checks:
            mark = "PASS" if passed else "FAIL"
            print(f"  [{mark}] {name:<48} expected={expected} actual={actual}")
            if not passed:
                failed.append(name)

        counts = con.execute(
            """
            SELECT 'households' label, COUNT(*) n FROM marts.household_rfm
            UNION ALL SELECT 'matched TypeA campaign pairs', COUNT(*) FROM marts.campaign_matching_pairs
            UNION ALL SELECT 'marts tables', COUNT(*) FROM information_schema.tables WHERE table_schema = 'marts'
            """
        ).fetchall()
        print("\nWarehouse summary")
        for label, n in counts:
            print(f"  {label:<34} {n}")
        print(f"\nDuckDB file: {DB_PATH}")
        print(f"Total elapsed: {time.time() - t0:.1f}s")
        if failed:
            print("FAILED checks:", ", ".join(failed))
            return 1
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
