"""Segment analysis: retention by country and new vs returning customers."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.cohorts import assign_cohorts, validate_invoices
from src.exceptions import DataValidationError, EmptyDataError
from src.ltv import cohort_ltv_table
from src.retention import build_retention_matrices, weighted_retention_at_age


def country_retention_summary(
    invoices: pd.DataFrame, horizon: int = 12
) -> pd.DataFrame:
    """Compare cohort retention and LTV across markets.

    Cohorts are rebuilt inside each country: a customer's cohort is their first
    purchase month in that market. Markets with small customer counts are kept
    in the table but should be interpreted cautiously; the app surfaces sample
    sizes alongside every rate.
    """
    data = validate_invoices(invoices)
    if not isinstance(horizon, (int, np.integer)) or horizon < 0:
        raise DataValidationError("horizon must be a non-negative integer.")
    horizon = int(horizon)

    total_revenue = float(data["revenue"].sum())
    if total_revenue <= 0:
        raise EmptyDataError("No positive revenue available for market comparison.")

    rows: list[dict[str, object]] = []
    for country, group in data.groupby("country", sort=False):
        cohort_orders = assign_cohorts(group)
        retention = build_retention_matrices(cohort_orders)
        ltv = cohort_ltv_table(cohort_orders, horizon=horizon)
        table = ltv.table

        eligible_horizon = table["ltv_at_horizon"].notna()
        if eligible_horizon.any():
            eligible_customers = float(table.loc[eligible_horizon, "customers"].sum())
            horizon_ltv = float(
                (
                    table.loc[eligible_horizon, "ltv_at_horizon"]
                    * table.loc[eligible_horizon, "customers"]
                ).sum()
                / eligible_customers
            )
            eligible_cohorts = int(eligible_horizon.sum())
        else:
            horizon_ltv = float("nan")
            eligible_cohorts = 0

        revenue = float(group["revenue"].sum())
        orders = int(group["invoice"].nunique())
        customers = int(group["customer_id"].nunique())
        repeat_customers = int(
            (group.groupby("customer_id")["invoice"].nunique() > 1).sum()
        )
        rows.append(
            {
                "country": str(country),
                "customers": customers,
                "orders": orders,
                "revenue": revenue,
                "revenue_share": revenue / total_revenue,
                "aov": revenue / orders if orders else float("nan"),
                "purchase_frequency": orders / customers if customers else float("nan"),
                "historical_ltv": revenue / customers if customers else float("nan"),
                "repeat_rate": repeat_customers / customers if customers else float("nan"),
                "cohorts": int(len(retention.cohorts)),
                "m1_retention": weighted_retention_at_age(retention, 1)["retention"],
                "m2_retention": weighted_retention_at_age(retention, 2)["retention"],
                "ltv_at_horizon": horizon_ltv,
                "horizon_eligible_cohorts": eligible_cohorts,
            }
        )

    summary = pd.DataFrame(rows)
    summary = summary.sort_values(
        ["revenue", "customers", "country"], ascending=[False, False, True]
    ).reset_index(drop=True)
    return summary


@dataclass
class NewReturningResult:
    """Monthly new vs returning customer activity and next-month retention."""

    monthly: pd.DataFrame
    summary: dict[str, float | int]


def new_vs_returning_monthly(invoices: pd.DataFrame) -> NewReturningResult:
    """Split monthly activity into new and returning customers.

    Definitions (relative to the selected date range and market filter):
    * A **new** customer in month ``m`` made their first purchase in ``m``
      (cohort age 0).
    * A **returning** customer in month ``m`` first purchased before ``m``
      (cohort age >= 1).

    Two like-for-like next-month retention rates are compared:
    * New-customer M1 retention: share of month ``m`` first-time buyers who
      buy again in ``m + 1``.
    * Returning-customer next-month retention: share of customers active in
      ``m`` who had purchased earlier and buy again in ``m + 1``.
    """
    data = assign_cohorts(invoices)
    month_start = pd.Timestamp(data["order_month"].min()).to_period("M").to_timestamp()
    month_end = pd.Timestamp(data["order_month"].max()).to_period("M").to_timestamp()
    months = pd.date_range(month_start, month_end, freq="MS")

    cohort_month_by_customer = (
        data.groupby("customer_id")["cohort_month"].first().reindex(
            data["customer_id"].drop_duplicates()
        )
    )
    active = (
        data.assign(active=1)
        .pivot_table(
            index="customer_id",
            columns="order_month",
            values="active",
            aggfunc="max",
            fill_value=0,
        )
        .reindex(columns=months, fill_value=0)
        .astype(bool)
    )

    new_mask = data["month_index"].eq(0)
    returning_mask = data["month_index"].gt(0)

    new_customers = (
        data.loc[new_mask]
        .groupby("order_month")["customer_id"]
        .nunique()
        .reindex(months, fill_value=0)
    )
    returning_customers = (
        data.loc[returning_mask]
        .groupby("order_month")["customer_id"]
        .nunique()
        .reindex(months, fill_value=0)
    )
    new_revenue = (
        data.loc[new_mask].groupby("order_month")["revenue"].sum().reindex(months, fill_value=0.0)
    )
    returning_revenue = (
        data.loc[returning_mask]
        .groupby("order_month")["revenue"]
        .sum()
        .reindex(months, fill_value=0.0)
    )

    customers_by_first_month = {
        month: set(index)
        for month, index in cohort_month_by_customer.groupby(cohort_month_by_customer).groups.items()
    }

    rows: list[dict[str, object]] = []
    for position, month in enumerate(months):
        next_month = month + pd.DateOffset(months=1)
        has_next_month = position < len(months) - 1

        new_ids = customers_by_first_month.get(month, set())
        returning_ids = active.index[
            active[month].to_numpy() & (cohort_month_by_customer.reindex(active.index) < month).to_numpy()
        ]

        if has_next_month:
            new_retained = int(active.loc[list(new_ids), next_month].sum()) if new_ids else 0
            new_retention = (
                new_retained / len(new_ids) if len(new_ids) > 0 else float("nan")
            )
            returning_retained = (
                int(active.loc[returning_ids, next_month].sum()) if len(returning_ids) else 0
            )
            returning_retention = (
                returning_retained / len(returning_ids)
                if len(returning_ids) > 0
                else float("nan")
            )
        else:
            new_retained = 0
            returning_retained = 0
            new_retention = float("nan")
            returning_retention = float("nan")

        total_revenue = float(new_revenue.loc[month] + returning_revenue.loc[month])
        rows.append(
            {
                "month": month,
                "new_customers": int(new_customers.loc[month]),
                "returning_customers": int(returning_customers.loc[month]),
                "active_customers": int(new_customers.loc[month] + returning_customers.loc[month]),
                "new_revenue": float(new_revenue.loc[month]),
                "returning_revenue": float(returning_revenue.loc[month]),
                "total_revenue": total_revenue,
                "new_revenue_share": (
                    float(new_revenue.loc[month]) / total_revenue if total_revenue > 0 else np.nan
                ),
                "returning_revenue_share": (
                    float(returning_revenue.loc[month]) / total_revenue
                    if total_revenue > 0
                    else np.nan
                ),
                "new_retained_next": new_retained,
                "returning_retained_next": returning_retained,
                "new_next_month_retention": new_retention,
                "returning_next_month_retention": returning_retention,
                "has_next_month": has_next_month,
            }
        )

    monthly = pd.DataFrame(rows)

    mature = monthly.loc[monthly["has_next_month"]]
    new_denominator = float(mature["new_customers"].sum())
    returning_denominator = float(mature["returning_customers"].sum())
    total_revenue = float(monthly["total_revenue"].sum())
    total_active_customer_months = float(monthly["active_customers"].sum())

    summary: dict[str, float | int] = {
        "months_observed": int(len(months)),
        "new_customers_total": int(monthly["new_customers"].sum()),
        "new_m1_retention": (
            float(mature["new_retained_next"].sum()) / new_denominator
            if new_denominator > 0
            else float("nan")
        ),
        "returning_next_month_retention": (
            float(mature["returning_retained_next"].sum()) / returning_denominator
            if returning_denominator > 0
            else float("nan")
        ),
        "returning_revenue_share": (
            float(monthly["returning_revenue"].sum()) / total_revenue
            if total_revenue > 0
            else float("nan")
        ),
        "returning_customer_share": (
            float(monthly["returning_customers"].sum()) / total_active_customer_months
            if total_active_customer_months > 0
            else float("nan")
        ),
    }
    return NewReturningResult(monthly=monthly, summary=summary)
