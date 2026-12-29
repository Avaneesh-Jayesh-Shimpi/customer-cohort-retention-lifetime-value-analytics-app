"""Load, validate and clean the UCI Online Retail II transaction data.

Cleaning rules
--------------
1. Concatenate both yearly sheets and remove exact duplicate rows (this also
   removes the nine overlapping days of December 2010 across the two sheets).
2. Drop malformed records (unparseable invoice, date, quantity or price, or a
   missing country).
3. Drop cancelled invoices (invoice numbers starting with ``C``).
4. Drop rows with a missing customer ID.
5. Drop rows with non-positive quantity (returns / stock adjustments).
6. Drop rows with non-positive price (free samples / accounting adjustments).

Rows are kept as line items in ``cleaned_transactions.parquet`` and aggregated
to one row per customer order in ``cleaned_invoices.csv`` for fast reuse by the
Streamlit app.
"""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.exceptions import DataValidationError, EmptyDataError

REQUIRED_RAW_COLUMNS = [
    "Invoice",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "Price",
    "Customer ID",
    "Country",
]

CLEAN_TRANSACTION_COLUMNS = [
    "invoice",
    "stock_code",
    "description",
    "quantity",
    "invoice_date",
    "price",
    "customer_id",
    "country",
    "revenue",
]

INVOICE_COLUMNS = [
    "invoice",
    "customer_id",
    "country",
    "invoice_date",
    "revenue",
    "units",
    "lines",
]


@dataclass
class CleaningReport:
    """Audit trail of every row removed during cleaning."""

    source: str
    source_sheets: list[str]
    sheet_rows: dict[str, int]
    raw_rows: int
    duplicates_removed: int
    invalid_rows_removed: int
    cancelled_invoices_removed: int
    missing_customer_ids_removed: int
    nonpositive_quantity_removed: int
    nonpositive_price_removed: int
    clean_rows: int
    invoices: int
    customers: int
    countries: int
    date_min: str
    date_max: str
    total_revenue: float
    rules: list[str]
    generated_at_utc: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalise_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Strip whitespace from column names and verify required columns exist."""
    renamed = {col: str(col).strip() for col in frame.columns}
    frame = frame.rename(columns=renamed)
    missing = [col for col in REQUIRED_RAW_COLUMNS if col not in frame.columns]
    if missing:
        raise DataValidationError(
            "Online Retail II workbook is missing required columns: "
            + ", ".join(missing)
        )
    return frame[REQUIRED_RAW_COLUMNS].copy()


def _read_workbook(source: Path) -> tuple[dict[str, pd.DataFrame], str]:
    """Read every sheet from an Online Retail II ``.xlsx`` or UCI ``.zip``."""
    source = Path(source)
    if not source.exists():
        raise FileNotFoundError(f"Raw data source not found: {source}")

    suffix = source.suffix.lower()
    if suffix == ".zip":
        with zipfile.ZipFile(source) as archive:
            workbooks = [
                name
                for name in archive.namelist()
                if name.lower().endswith(".xlsx") and not name.startswith("__MACOSX")
            ]
            if not workbooks:
                raise DataValidationError(
                    f"No .xlsx workbook found inside archive: {source.name}"
                )
            payload = archive.read(workbooks[0])
        with pd.ExcelFile(io.BytesIO(payload)) as excel:
            sheets = {
                str(name): _normalise_columns(pd.read_excel(excel, sheet_name=name))
                for name in excel.sheet_names
            }
        return sheets, source.name

    if suffix in {".xlsx", ".xlsm"}:
        with pd.ExcelFile(source) as excel:
            sheets = {
                str(name): _normalise_columns(pd.read_excel(excel, sheet_name=name))
                for name in excel.sheet_names
            }
        return sheets, source.name

    raise DataValidationError(
        "Unsupported raw data source. Provide the UCI .zip archive or the "
        "online_retail_II.xlsx workbook."
    )


def _normalise_raw(frame: pd.DataFrame) -> pd.DataFrame:
    """Standardise dtypes and column names before applying cleaning rules."""
    result = frame.copy()

    invoice = (
        result["Invoice"]
        .astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
        .str.upper()
    )
    stock_code = (
        result["StockCode"]
        .astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
        .str.upper()
    )
    description = result["Description"].astype("string").str.strip()
    country = result["Country"].astype("string").str.strip()
    customer_text = (
        result["Customer ID"]
        .astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )
    customer_numeric = pd.to_numeric(customer_text, errors="coerce")

    result["invoice"] = invoice
    result["stock_code"] = stock_code
    result["description"] = description
    result["quantity"] = pd.to_numeric(result["Quantity"], errors="coerce")
    result["invoice_date"] = pd.to_datetime(
        result["InvoiceDate"], errors="coerce", format="mixed"
    )
    result["price"] = pd.to_numeric(result["Price"], errors="coerce")
    result["customer_id"] = customer_numeric
    result["country"] = country

    keep = [
        "invoice",
        "stock_code",
        "description",
        "quantity",
        "invoice_date",
        "price",
        "customer_id",
        "country",
    ]
    return result[keep]


def clean_transactions(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Apply the documented cleaning rules to a concatenated raw frame.

    Returns the cleaned line-item frame and a dictionary of removed row counts.
    The function is deliberately pure so it can be unit tested on small
    synthetic frames without reading an Excel file.
    """
    if raw.empty:
        raise EmptyDataError("Raw transaction data is empty.")

    data = _normalise_raw(raw)
    counts: dict[str, int] = {}

    before = len(data)
    data = data.drop_duplicates()
    counts["duplicates_removed"] = before - len(data)

    before = len(data)
    valid_mask = (
        data["invoice"].notna()
        & data["invoice"].ne("")
        & data["invoice_date"].notna()
        & data["quantity"].notna()
        & data["price"].notna()
        & data["country"].notna()
        & data["country"].ne("")
    )
    data = data.loc[valid_mask].copy()
    counts["invalid_rows_removed"] = before - len(data)

    before = len(data)
    cancelled = data["invoice"].str.startswith("C", na=False)
    data = data.loc[~cancelled].copy()
    counts["cancelled_invoices_removed"] = before - len(data)

    before = len(data)
    data = data.loc[data["customer_id"].notna()].copy()
    counts["missing_customer_ids_removed"] = before - len(data)

    before = len(data)
    data = data.loc[data["quantity"] > 0].copy()
    counts["nonpositive_quantity_removed"] = before - len(data)

    before = len(data)
    data = data.loc[data["price"] > 0].copy()
    counts["nonpositive_price_removed"] = before - len(data)

    if data.empty:
        raise EmptyDataError("No transactions remain after cleaning.")

    data["customer_id"] = data["customer_id"].astype("int64")
    data["quantity"] = data["quantity"].astype("int64")
    data["price"] = data["price"].astype("float64")
    data["revenue"] = (data["quantity"] * data["price"]).astype("float64")
    data["stock_code"] = data["stock_code"].fillna("UNKNOWN")
    data["description"] = data["description"].fillna("")

    data = data[CLEAN_TRANSACTION_COLUMNS]
    data = data.sort_values(
        ["invoice_date", "invoice", "stock_code"], kind="mergesort"
    ).reset_index(drop=True)
    return data, counts


def build_invoice_dataset(transactions: pd.DataFrame) -> pd.DataFrame:
    """Aggregate cleaned line items to one row per customer order.

    The app-ready dataset keeps everything needed to rebuild cohorts after
    country/date filters: customer, market, order date and order revenue. It is
    small enough to commit to GitHub and fast enough to filter in Streamlit.
    """
    missing = [col for col in CLEAN_TRANSACTION_COLUMNS if col not in transactions.columns]
    if missing:
        raise DataValidationError(
            "Cleaned transactions are missing columns: " + ", ".join(missing)
        )
    if transactions.empty:
        raise EmptyDataError("Cannot build orders from an empty transaction table.")

    orders = (
        transactions.assign(
            invoice_date=pd.to_datetime(transactions["invoice_date"]).dt.normalize()
        )
        .groupby(
            ["invoice", "customer_id", "country", "invoice_date"],
            as_index=False,
            sort=False,
        )
        .agg(
            revenue=("revenue", "sum"),
            units=("quantity", "sum"),
            lines=("stock_code", "size"),
        )
    )
    orders["revenue"] = orders["revenue"].round(2)
    orders["units"] = orders["units"].astype("int64")
    orders["lines"] = orders["lines"].astype("int64")
    orders["customer_id"] = orders["customer_id"].astype("int64")
    orders = orders[INVOICE_COLUMNS].sort_values(
        ["invoice_date", "invoice"], kind="mergesort"
    )
    return orders.reset_index(drop=True)


def prepare_dataset(
    source: str | Path,
    output_dir: str | Path = "data",
    write_transactions: bool = True,
) -> CleaningReport:
    """Run the full cleaning pipeline and write app-ready data artifacts."""
    sheets, source_name = _read_workbook(Path(source))
    frame = pd.concat(list(sheets.values()), ignore_index=True)
    raw_rows = len(frame)
    sheet_rows = {name: int(len(part)) for name, part in sheets.items()}

    clean, counts = clean_transactions(frame)
    invoices = build_invoice_dataset(clean)

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    invoices.to_csv(output / "cleaned_invoices.csv", index=False)
    if write_transactions:
        clean.to_parquet(output / "cleaned_transactions.parquet", index=False)

    report = CleaningReport(
        source=source_name,
        source_sheets=list(sheets.keys()),
        sheet_rows=sheet_rows,
        raw_rows=int(raw_rows),
        duplicates_removed=int(counts["duplicates_removed"]),
        invalid_rows_removed=int(counts["invalid_rows_removed"]),
        cancelled_invoices_removed=int(counts["cancelled_invoices_removed"]),
        missing_customer_ids_removed=int(counts["missing_customer_ids_removed"]),
        nonpositive_quantity_removed=int(counts["nonpositive_quantity_removed"]),
        nonpositive_price_removed=int(counts["nonpositive_price_removed"]),
        clean_rows=int(len(clean)),
        invoices=int(invoices["invoice"].nunique()),
        customers=int(clean["customer_id"].nunique()),
        countries=int(clean["country"].nunique()),
        date_min=clean["invoice_date"].min().strftime("%Y-%m-%d"),
        date_max=clean["invoice_date"].max().strftime("%Y-%m-%d"),
        total_revenue=round(float(clean["revenue"].sum()), 2),
        rules=[
            "Remove exact duplicate rows across both yearly sheets.",
            "Drop records with missing/unparseable invoice, date, quantity, price or country.",
            "Remove cancelled invoices (invoice numbers starting with C).",
            "Remove rows with a missing Customer ID.",
            "Remove rows with quantity <= 0.",
            "Remove rows with price <= 0.",
        ],
        generated_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    (output / "cleaning_report.json").write_text(
        json.dumps(report.to_dict(), indent=2), encoding="utf-8"
    )
    return report
