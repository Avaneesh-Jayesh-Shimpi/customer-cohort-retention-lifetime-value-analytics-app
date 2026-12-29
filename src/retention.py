"""Customer and revenue retention matrices.

An active customer in month ``m`` is a customer with at least one cleaned
invoice in that calendar month. Month 0 is the customer's first purchase month
(the cohort month). Cells beyond a cohort's observed lifetime are left as NaN
so the heat map shows a clean, honest upper-right boundary instead of zeros.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.cohorts import month_diff, to_month_start
from src.exceptions import DataValidationError, EmptyDataError


@dataclass
class RetentionResult:
    """Container for the cohort retention matrices."""

    customer_counts: pd.DataFrame
    customer_retention: pd.DataFrame
    revenue: pd.DataFrame
    revenue_retention: pd.DataFrame
    cohort_sizes: pd.Series
    observed_age: pd.Series
    latest_month: pd.Timestamp

    @property
    def cohorts(self) -> pd.DatetimeIndex:
        return pd.DatetimeIndex(self.customer_counts.index)

    @property
    def max_age(self) -> int:
        return int(self.customer_counts.shape[1] - 1)

    @property
    def max_observed_age(self) -> int:
        return int(self.observed_age.max())


def _require_cohort_columns(cohort_orders: pd.DataFrame) -> None:
    required = {
        "invoice",
        "customer_id",
        "revenue",
        "cohort_month",
        "order_month",
        "month_index",
    }
    missing = sorted(required - set(cohort_orders.columns))
    if missing:
        raise DataValidationError(
            "Cohort order table is missing columns: " + ", ".join(missing)
        )


def build_retention_matrices(cohort_orders: pd.DataFrame) -> RetentionResult:
    """Build customer-retention and revenue-retention matrices."""
    if cohort_orders is None or cohort_orders.empty:
        raise EmptyDataError("Cannot build retention matrices from an empty table.")
    _require_cohort_columns(cohort_orders)

    data = cohort_orders.copy()
    data["cohort_month"] = to_month_start(data["cohort_month"])
    data["order_month"] = to_month_start(data["order_month"])

    cohorts = pd.DatetimeIndex(sorted(data["cohort_month"].unique()))
    latest_month = pd.Timestamp(data["order_month"].max()).to_period("M").to_timestamp()
    max_age = int(month_diff(latest_month, cohorts.min()))
    if max_age < 0:
        raise DataValidationError("Latest order month precedes the earliest cohort.")

    all_ages = pd.Index(range(max_age + 1), name="month_index")
    observed_age = pd.Series(
        np.maximum(month_diff(latest_month, cohorts), 0), index=cohorts, name="observed_age"
    ).astype("int64")

    customer_counts = data.pivot_table(
        index="cohort_month",
        columns="month_index",
        values="customer_id",
        aggfunc="nunique",
        fill_value=0,
    )
    customer_counts = customer_counts.reindex(index=cohorts, columns=all_ages, fill_value=0)
    customer_counts = customer_counts.astype("float64")

    revenue = data.pivot_table(
        index="cohort_month",
        columns="month_index",
        values="revenue",
        aggfunc="sum",
        fill_value=0.0,
    )
    revenue = revenue.reindex(index=cohorts, columns=all_ages, fill_value=0.0)
    revenue = revenue.astype("float64")

    # Mask months that have not happened yet for a cohort (upper-right triangle).
    age_grid = np.tile(all_ages.to_numpy(), (len(cohorts), 1))
    observed_mask = age_grid <= observed_age.to_numpy()[:, None]
    customer_counts = customer_counts.where(observed_mask)
    revenue = revenue.where(observed_mask)

    cohort_sizes = customer_counts[0].copy()
    if (cohort_sizes <= 0).any():
        raise DataValidationError("Every cohort must have at least one customer in month 0.")

    customer_retention = customer_counts.div(cohort_sizes, axis=0)
    month0_revenue = revenue[0].copy()
    if (month0_revenue <= 0).any():
        raise DataValidationError("Every cohort must have positive revenue in month 0.")
    revenue_retention = revenue.div(month0_revenue, axis=0)

    return RetentionResult(
        customer_counts=customer_counts,
        customer_retention=customer_retention,
        revenue=revenue,
        revenue_retention=revenue_retention,
        cohort_sizes=cohort_sizes.astype("int64"),
        observed_age=observed_age,
        latest_month=latest_month,
    )


def weighted_retention_at_age(result: RetentionResult, age: int) -> dict[str, float | int]:
    """Cohort-size-weighted retention at a given age across mature cohorts."""
    if age < 0 or age > result.max_age:
        return {
            "age": age,
            "active": 0,
            "eligible_customers": 0,
            "eligible_cohorts": 0,
            "retention": float("nan"),
        }
    counts = result.customer_counts[age]
    eligible = counts.notna()
    active = float(counts[eligible].sum())
    cohort_sizes = float(result.cohort_sizes[eligible].sum())
    return {
        "age": age,
        "active": active,
        "eligible_customers": cohort_sizes,
        "eligible_cohorts": int(eligible.sum()),
        "retention": active / cohort_sizes if cohort_sizes > 0 else float("nan"),
    }


def overall_retention_curve(
    result: RetentionResult, metric: str = "customer"
) -> pd.DataFrame:
    """Weighted retention curve across all cohorts observed at each age.

    Customer metric: total active customers / total customers in eligible cohorts.
    Revenue metric: total revenue / total month-0 revenue of eligible cohorts.
    """
    if metric not in {"customer", "revenue"}:
        raise DataValidationError("metric must be 'customer' or 'revenue'.")

    counts = result.customer_counts
    rows: list[dict[str, float | int]] = []
    for age in counts.columns:
        eligible = counts[age].notna()
        if metric == "customer":
            numerator = float(counts.loc[eligible, age].sum())
            denominator = float(result.cohort_sizes[eligible].sum())
        else:
            numerator = float(result.revenue.loc[eligible, age].sum())
            denominator = float(result.revenue.loc[eligible, 0].sum())
        rows.append(
            {
                "month_index": int(age),
                "eligible_cohorts": int(eligible.sum()),
                "eligible_customers": denominator,
                "rate": numerator / denominator if denominator > 0 else np.nan,
            }
        )
    return pd.DataFrame(rows)


def retention_long_table(result: RetentionResult, metric: str = "customer") -> pd.DataFrame:
    """Flatten a retention matrix for CSV export."""
    matrix = (
        result.customer_retention if metric == "customer" else result.revenue_retention
    )
    counts = result.customer_counts if metric == "customer" else result.revenue
    long = (
        matrix.rename_axis(index="cohort_month", columns="month_index")
        .reset_index()
        .melt(id_vars="cohort_month", var_name="month_index", value_name="retention")
    )
    values = (
        counts.rename_axis(index="cohort_month", columns="month_index")
        .reset_index()
        .melt(id_vars="cohort_month", var_name="month_index", value_name="value")
    )
    long = long.merge(values, on=["cohort_month", "month_index"], how="left")
    long = long.dropna(subset=["retention"]).copy()
    long["cohort_month"] = pd.to_datetime(long["cohort_month"]).dt.strftime("%Y-%m")
    long["month_index"] = long["month_index"].astype(int)
    long["retention_pct"] = (long["retention"] * 100).round(2)
    long["cohort_customers"] = long["cohort_month"].map(
        result.cohort_sizes.rename(lambda x: x.strftime("%Y-%m"))
    ).astype("int64")
    return long.sort_values(["cohort_month", "month_index"]).reset_index(drop=True)
