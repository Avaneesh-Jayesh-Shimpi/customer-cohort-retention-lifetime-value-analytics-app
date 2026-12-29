"""Build the cleaned, app-ready datasets from the Online Retail II archive.

Examples
--------
Use the UCI zip placed in the project root (or pass ``--source``)::

    python scripts/build_data.py

Download the archive from UCI and rebuild everything::

    python scripts/build_data.py --download
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.cleaning import prepare_dataset  # noqa: E402

UCI_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
CANDIDATE_NAMES = [
    "online+retail+ii.zip",
    "online_retail_ii.zip",
    "online_retail_II.xlsx",
    "online_retail_ii.xlsx",
]


def find_source(explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        return path if path.exists() else None
    search_dirs = [ROOT, ROOT / "data", ROOT / "data" / "raw"]
    for directory in search_dirs:
        for name in CANDIDATE_NAMES:
            candidate = directory / name
            if candidate.exists():
                return candidate
    return None


def maybe_download(destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        print(f"Archive already exists: {destination}")
        return destination
    print(f"Downloading Online Retail II from {UCI_URL} ...")
    urllib.request.urlretrieve(UCI_URL, destination)
    print(f"Saved archive to {destination}")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", help="Path to the UCI .zip or online_retail_II.xlsx")
    parser.add_argument("--output", default=str(ROOT / "data"), help="Output data directory")
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download the UCI zip into data/raw if no source is available",
    )
    parser.add_argument(
        "--skip-transactions",
        action="store_true",
        help="Only write cleaned_invoices.csv and cleaning_report.json",
    )
    args = parser.parse_args()

    source = find_source(args.source)
    if source is None and args.download:
        source = maybe_download(ROOT / "data" / "raw" / "online+retail+ii.zip")
    if source is None:
        print(
            "No Online Retail II archive found. Place online+retail+ii.zip in the "
            "project root, pass --source PATH, or re-run with --download.",
            file=sys.stderr,
        )
        return 1

    print(f"Cleaning {source} ...")
    report = prepare_dataset(
        source=source,
        output_dir=args.output,
        write_transactions=not args.skip_transactions,
    )
    print("Done.")
    print(f"  Raw rows:              {report.raw_rows:,}")
    print(f"  Duplicates removed:    {report.duplicates_removed:,}")
    print(f"  Cancelled invoices:    {report.cancelled_invoices_removed:,}")
    print(f"  Missing customer IDs:  {report.missing_customer_ids_removed:,}")
    print(f"  Non-positive quantity: {report.nonpositive_quantity_removed:,}")
    print(f"  Non-positive price:    {report.nonpositive_price_removed:,}")
    print(f"  Clean line items:      {report.clean_rows:,}")
    print(f"  Orders:                {report.invoices:,}")
    print(f"  Customers:             {report.customers:,}")
    print(f"  Countries:             {report.countries:,}")
    print(f"  Revenue:               GBP {report.total_revenue:,.2f}")
    print(f"  Output directory:      {Path(args.output).resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
