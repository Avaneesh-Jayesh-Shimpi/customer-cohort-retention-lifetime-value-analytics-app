"""Cohort lifetime value (LTV) metrics and same-age comparisons.

All LTV figures here are *historical* cumulative revenue per customer, not a
predictive CLV model. Because newer cohorts have had less time to spend, the
main comparison uses a same-age horizon (months since first purchase) and only
includes cohorts old enough to have reached that age.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.cohorts import month_diff, to_month_start
from src.exceptions import DataValidationError, EmptyDataError

LTV_REQUIRED_COLUMNS = {
    "invoice",
    "customer_id",
    "revenue",
    "cohort_month",
    "order_month",
    "month_index",
}


@dataclass
class LtvResult:
    """Same-age LTV comparison output."""

    horizon: int
    table: pd.DataFrame
    best: pd.Series | None
    worst: pd.Series | None
    eligible_cohorts: int
    median_ltv_at_horizon: float


def _validate_cohort_orders(cohort_orders: pd.DataFrame) -> pd.DataFrame:
    if cohort_orders is None or cohort_orders.empty:
        raise EmptyDataError("Cannot calculate LTV from an empty cohort table.")
    missing = sorted(LTV_REQUIRED_COLUMNS - set(cohort_orders.columns))
    if missing:
        raise DataValidationError(
            "Cohort order table is missing columns: " + ", ".join(missing)
        )
    data = cohort_orders.copy()
    data["cohort_month"] = to_month_start(data["cohort_month"])
    data["order_month"] = to_month_start(data["order_month"])
    data["month_index"] = data["month_index"].astype("int64")
    return data


def cohort_ltv_table(cohort_orders: pd.DataFrame, horizon: int = 12) -> LtvResult:
    """Calculate per-cohort AOV, purchase frequency and cumulative LTV.

    Args:
        cohort_orders: Output of :func:`src.cohorts.assign_cohorts`.
        horizon: Months since first purchase used for the same-age LTV
            comparison. Must be a non-negative integer.
    """
    if not isinstance(horizon, (int, np.integer)) or isinstance(horizon, bool):
        raise DataValidationError("horizon must be an integer number of months.")
    horizon = int(horizon)
    if horizon < 0:
        raise DataValidationError("horizon must be zero or greater.")

    data = _validate_cohort_orders(cohort_orders)
    latest_month = data["order_month"].max()
    cohorts = pd.DatetimeIndex(sorted(data["cohort_month"].unique()))
    observed_age = pd.Series(
        np.maximum(month_diff(latest_month, cohorts), 0), index=cohorts
    ).astype("int64")

    grouped = data.groupby("cohort_month")
    customers = grouped["customer_id"].nunique().reindex(cohorts).astype("int64")
    orders = grouped["invoice"].nunique().reindex(cohorts).astype("int64")
    total_revenue = grouped["revenue"].sum().reindex(cohorts).astype("float64")

    invoices_per_customer = data.groupby(["cohort_month", "customer_id"])[
        "invoice"
    ].nunique()
    repeat_customers = (
        (invoices_per_customer > 1).groupby(level="cohort_month").sum().reindex(cohorts, fill_value=0)
    )

    active = (
        data.groupby(["cohort_month", "month_index"])["customer_id"]
        .nunique()
        .unstack(fill_value=0)
        .reindex(index=cohorts, fill_value=0)
    )

    def retention_at(age: int) -> pd.Series:
        eligible = observed_age >= age
        counts = (
            active[age].reindex(cohorts, fill_value=0)
            if age in active.columns
            else pd.Series(0, index=cohorts)
        )
        values = counts.astype("float64") / customers.astype("float64")
        return values.where(eligible, np.nan)

    horizon_revenue = (
        data.loc[data["month_index"] <= horizon]
        .groupby("cohort_month")["revenue"]
        .sum()
        .reindex(cohorts, fill_value=0.0)
    )
    ltv_at_horizon = (horizon_revenue / customers).where(observed_age >= horizon, np.nan)

    table = pd.DataFrame(
        {
            "cohort_month": cohorts,
            "customers": customers.to_numpy(),
            "orders": orders.to_numpy(),
            "total_revenue": total_revenue.to_numpy(),
            "aov": (total_revenue / orders).to_numpy(),
            "purchase_frequency": (orders / customers).to_numpy(),
            "historical_ltv": (total_revenue / customers).to_numpy(),
            "repeat_rate": (repeat_customers / customers).to_numpy(),
            "observed_months": (observed_age + 1).to_numpy(),
            "m1_retention": retention_at(1).to_numpy(),
            "m2_retention": retention_at(2).to_numpy(),
            "ltv_at_horizon": ltv_at_horizon.to_numpy(),
        }
    ).sort_values("cohort_month", kind="mergesort")

    eligible = table[table["ltv_at_horizon"].notna()]
    if eligible.empty:
        best = None
        worst = None
        median_ltv = float("nan")
    else:
        best = eligible.loc[eligible["ltv_at_horizon"].idxmax()].copy()
        worst = eligible.loc[eligible["ltv_at_horizon"].idxmin()].copy()
        median_ltv = float(eligible["ltv_at_horizon"].median())

    return LtvResult(
        horizon=horizon,
        table=table.reset_index(drop=True),
        best=best,
        worst=worst,
        eligible_cohorts=int(len(eligible)),
        median_ltv_at_horizon=median_ltv,
    )


def _cumulative_revenue_matrix(
    cohort_orders: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Return cumulative revenue by cohort and age, plus sizes and observed age."""
    data = _validate_cohort_orders(cohort_orders)
    latest_month = data["order_month"].max()
    cohorts = pd.DatetimeIndex(sorted(data["cohort_month"].unique()))
    max_age = int(month_diff(latest_month, cohorts.min()))
    ages = pd.Index(range(max_age + 1), name="month_index")
    observed_age = pd.Series(
        np.maximum(month_diff(latest_month, cohorts), 0), index=cohorts
    ).astype("int64")
    sizes = data.groupby("cohort_month")["customer_id"].nunique().reindex(cohorts).astype("int64")

    monthly = (
        data.groupby(["cohort_month", "month_index"])["revenue"]
        .sum()
        .unstack(fill_value=0.0)
        .reindex(index=cohorts, columns=ages, fill_value=0.0)
    )
    age_grid = np.tile(ages.to_numpy(), (len(cohorts), 1))
    observed_mask = age_grid <= observed_age.to_numpy()[:, None]
    cumulative = monthly.cumsum(axis=1).where(observed_mask)
    return cumulative, sizes, observed_age


def cohort_ltv_curves(cohort_orders: pd.DataFrame) -> pd.DataFrame:
    """Cumulative revenue per customer by cohort and month since acquisition."""
    cumulative, sizes, _ = _cumulative_revenue_matrix(cohort_orders)
    ltv = cumulative.div(sizes, axis=0)

    long = (
        ltv.rename_axis(index="cohort_month", columns="month_index")
        .reset_index()
        .melt(id_vars="cohort_month", var_name="month_index", value_name="cumulative_ltv")
    )
    long = long.dropna(subset=["cumulative_ltv"]).copy()
    long["month_index"] = long["month_index"].astype("int64")
    long["cohort_customers"] = long["cohort_month"].map(sizes).astype("int64")
    return long.sort_values(["cohort_month", "month_index"]).reset_index(drop=True)


def overall_ltv_curve(cohort_orders: pd.DataFrame) -> pd.DataFrame:
    """Cohort-size-weighted cumulative revenue per customer at each age."""
    cumulative, sizes, _ = _cumulative_revenue_matrix(cohort_orders)
    rows = []
    for age in cumulative.columns:
        eligible = cumulative[age].notna()
        customers = float(sizes[eligible].sum())
        revenue = float(cumulative.loc[eligible, age].sum())
        rows.append(
            {
                "month_index": int(age),
                "cumulative_ltv": revenue / customers if customers > 0 else np.nan,
                "eligible_cohorts": int(eligible.sum()),
                "eligible_customers": customers,
            }
        )
    return pd.DataFrame(rows)
