#!/usr/bin/env python3
"""Download and extract the dunnhumby Complete Journey tables used by this project.

Source (public teaching dataset):
  Kaggle mirror : https://www.kaggle.com/datasets/frtgnn/dunnhumby-the-complete-journey
  Official page : https://www.dunnhumby.com/source-files/  (search "The Complete Journey")

Only the seven tables needed by the SQL pipeline are extracted. The very large
product x store x week causal_data table is intentionally skipped (unused here).
"""

from __future__ import annotations

import argparse
import shutil
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
URL = "https://www.kaggle.com/api/v1/datasets/download/frtgnn/dunnhumby-the-complete-journey"
EXPECTED_BYTES = 130_366_684
NEEDED = {
    "transaction_data.csv",
    "product.csv",
    "campaign_desc.csv",
    "campaign_table.csv",
    "coupon.csv",
    "coupon_redempt.csv",
    "hh_demographic.csv",
}


def download_parallel(dest: Path, chunk_mb: int = 1, workers: int = 8) -> None:
    total = EXPECTED_BYTES
    chunk = chunk_mb * 1024 * 1024
    headers = {"User-Agent": "Mozilla/5.0"}
    head = requests.get(URL, headers={**headers, "Range": "bytes=0-0"}, stream=True, timeout=30)
    if head.status_code == 206:
        total = int(head.headers["Content-Range"].split("/")[-1])
    head.close()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as f:
        f.truncate(total)

    def fetch(i: int) -> int:
        lo, hi = i * chunk, min((i + 1) * chunk - 1, total - 1)
        for attempt in range(6):
            try:
                r = requests.get(URL, headers={**headers, "Range": f"bytes={lo}-{hi}"}, timeout=(10, 90))
                if r.status_code == 206 and len(r.content) == hi - lo + 1:
                    with open(dest, "r+b") as f:
                        f.seek(lo)
                        f.write(r.content)
                    return len(r.content)
            except requests.RequestException:
                pass
            time.sleep(1 + attempt)
        raise RuntimeError(f"Range request failed for chunk {i}")

    n_chunks = (total + chunk - 1) // chunk
    done = 0
    started = time.time()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch, i) for i in range(n_chunks)]
        for fut in as_completed(futures):
            done += fut.result()
            if done // (8 * chunk) != (done - chunk) // (8 * chunk) or done == total:
                print(f"  {done / 1e6:6.1f} / {total / 1e6:.1f} MB  ({time.time() - started:.0f}s)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-zip", action="store_true", help="Keep the downloaded archive")
    parser.add_argument("--force", action="store_true", help="Re-download even if files exist")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if not args.force and all((RAW_DIR / name).exists() for name in NEEDED):
        print("All required raw tables already exist:", RAW_DIR)
        return

    archive = RAW_DIR / "dunnhumby-the-complete-journey.zip"
    if args.force or not archive.exists() or archive.stat().st_size != EXPECTED_BYTES:
        print("Downloading dunnhumby The Complete Journey (~130 MB) ...")
        download_parallel(archive)
    print("Extracting needed tables ...")
    with zipfile.ZipFile(archive) as zf:
        names = {name.lower(): name for name in zf.namelist()}
        for needed in sorted(NEEDED):
            member = names[needed]
            with zf.open(member) as src, open(RAW_DIR / needed, "wb") as dst:
                shutil.copyfileobj(src, dst)
            print(f"  extracted {needed} ({(RAW_DIR / needed).stat().st_size / 1e6:.1f} MB)")
    if not args.keep_zip:
        archive.unlink()
        print("Removed archive after successful extraction (use --keep-zip to retain it).")


if __name__ == "__main__":
    main()
