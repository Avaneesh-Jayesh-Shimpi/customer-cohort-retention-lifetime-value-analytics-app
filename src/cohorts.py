"""Assign customers to acquisition cohorts and label order age in months."""

from __future__ import annotations

import pandas as pd

from src.exceptions import DataValidationError, EmptyDataError

REQUIRED_INVOICE_COLUMNS = ["invoice", "customer_id", "country", "invoice_date", "revenue"]


def to_month_start(values):
    """Normalise dates, Periods or month strings to the first day of the month."""
    return pd.to_datetime(values).dt.to_period("M").dt.to_timestamp()


def _year_month(value):
    if isinstance(value, pd.Timestamp):
        return value.year, value.month
    converted = pd.to_datetime(value)
    if isinstance(converted, pd.Series):
        return converted.dt.year, converted.dt.month
    index = pd.DatetimeIndex(converted)
    return index.year, index.month


def month_diff(later: pd.Series | pd.Timestamp, earlier: pd.Series | pd.Timestamp):
    """Return whole calendar months between two dates/months (later - earlier).

    Accepts Timestamps, date Series or date-like index objects; scalar inputs
    return a scalar and array-like inputs return the matching array/Series.
    """
    later_ts = pd.to_datetime(later)
    earlier_ts = pd.to_datetime(earlier)
    later_year, later_month = _year_month(later_ts)
    earlier_year, earlier_month = _year_month(earlier_ts)
    return (later_year - earlier_year) * 12 + (later_month - earlier_month)


def validate_invoices(invoices: pd.DataFrame) -> pd.DataFrame:
    """Validate and normalise an order-level invoice table.

    Raises:
        DataValidationError: if required columns are missing or values are invalid.
        EmptyDataError: if no rows are supplied.
    """
    if not isinstance(invoices, pd.DataFrame):
        raise DataValidationError("invoices must be a pandas DataFrame.")
    if invoices.empty:
        raise EmptyDataError("No invoices available for the selected filters.")

    missing = [c for c in REQUIRED_INVOICE_COLUMNS if c not in invoices.columns]
    if missing:
        raise DataValidationError(
            "Invoice data is missing required columns: " + ", ".join(missing)
        )

    data = invoices.copy()
    data["invoice"] = data["invoice"].astype("string").str.strip()
    data["country"] = data["country"].astype("string").str.strip()
    data["customer_id"] = data["customer_id"].astype("int64")
    data["invoice_date"] = pd.to_datetime(data["invoice_date"], errors="coerce")
    data["revenue"] = pd.to_numeric(data["revenue"], errors="coerce")

    invalid = (
        data["invoice"].isna()
        | data["invoice"].eq("")
        | data["country"].isna()
        | data["country"].eq("")
        | data["invoice_date"].isna()
        | data["revenue"].isna()
        | (data["revenue"] <= 0)
    )
    removed = int(invalid.sum())
    if removed:
        data = data.loc[~invalid].copy()
    if data.empty:
        raise EmptyDataError("No valid invoices remain after validation.")
    return data.reset_index(drop=True)


def assign_cohorts(invoices: pd.DataFrame) -> pd.DataFrame:
    """Attach cohort month, order month and month index to every order.

    Definitions
    -----------
    * ``cohort_month``: first purchase month for the customer in the supplied
      (already filtered) order data.
    * ``order_month``: calendar month of the order.
    * ``month_index``: whole months since first purchase. Month 0 is the
      acquisition month, so every cohort can be compared at the same age.
    """
    data = validate_invoices(invoices)

    # Use the first day of each calendar month so month arithmetic is exact.
    data["order_month"] = data["invoice_date"].dt.to_period("M").dt.to_timestamp()
    data["cohort_month"] = data.groupby("customer_id")["order_month"].transform("min")
    data["month_index"] = (
        (data["order_month"].dt.year - data["cohort_month"].dt.year) * 12
        + (data["order_month"].dt.month - data["cohort_month"].dt.month)
    ).astype("int64")

    if (data["month_index"] < 0).any():
        raise DataValidationError("Negative month index detected while building cohorts.")

    sort_cols = ["cohort_month", "customer_id", "invoice_date", "invoice"]
    return data.sort_values(sort_cols, kind="mergesort").reset_index(drop=True)


def filter_invoices(
    invoices: pd.DataFrame,
    start_date=None,
    end_date=None,
    countries: list[str] | tuple[str, ...] | None = None,
) -> pd.DataFrame:
    """Filter order data by inclusive date range and optional country list.

    Raises:
        DataValidationError: for an inverted date range or unknown country filter.
        EmptyDataError: when the filters leave no orders.
    """
    data = validate_invoices(invoices)

    if start_date is not None and end_date is not None:
        if pd.Timestamp(start_date) > pd.Timestamp(end_date):
            raise DataValidationError("Start date must be on or before end date.")

    selected_countries: list[str] | None = None
    if countries:
        selected_countries = [str(c).strip() for c in countries]
        unknown = sorted(
            set(selected_countries) - set(data["country"].dropna().unique().tolist())
        )
        if unknown:
            raise DataValidationError(
                "Unknown country filter value(s): " + ", ".join(unknown)
            )

    earliest_order = data["invoice_date"].min().normalize()
    latest_order = data["invoice_date"].max().normalize()
    start = pd.Timestamp(start_date).normalize() if start_date is not None else None
    end = (
        pd.Timestamp(end_date).normalize() + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        if end_date is not None
        else None
    )
    if start is not None and start > latest_order:
        raise EmptyDataError("Start date is after the latest available order.")
    if end is not None and end.normalize() < earliest_order:
        raise EmptyDataError("End date is before the earliest available order.")
    if start is not None:
        data = data.loc[data["invoice_date"] >= start]
    if end is not None:
        data = data.loc[data["invoice_date"] <= end]

    if selected_countries is not None:
        data = data.loc[data["country"].isin(selected_countries)]

    if data.empty:
        raise EmptyDataError("No orders match the selected filters.")
    return data.reset_index(drop=True)
