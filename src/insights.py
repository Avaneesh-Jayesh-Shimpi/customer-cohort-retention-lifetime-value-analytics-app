"""Evidence calculations behind the three month-2 retention insights."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.cohorts import assign_cohorts, validate_invoices
from src.retention import (
    RetentionResult,
    build_retention_matrices,
    weighted_retention_at_age,
)
from src.segments import country_retention_summary


def compute_insight_evidence(
    invoices: pd.DataFrame,
    cohort_orders: pd.DataFrame | None = None,
    retention: RetentionResult | None = None,
    horizon: int = 12,
) -> dict[str, object]:
    """Compute the evidence used in the written business insights.

    All figures use the full cleaned order dataset unless stated otherwise.
    """
    data = validate_invoices(invoices)
    cohorts = assign_cohorts(data) if cohort_orders is None else cohort_orders.copy()
    result = build_retention_matrices(cohorts) if retention is None else retention

    overall_m1 = weighted_retention_at_age(result, 1)
    overall_m2 = weighted_retention_at_age(result, 2)

    orders_per_customer = data.groupby("customer_id")["invoice"].nunique()
    repeat_rate = float((orders_per_customer > 1).mean())

    # --- Seasonal cohort weakness: Q4 2010 vs other mature cohorts ---------
    mature_mask = result.customer_counts[2].notna()
    q4_months = pd.to_datetime(["2010-10-01", "2010-11-01", "2010-12-01"])
    q4_mask = mature_mask & result.customer_counts.index.isin(q4_months)
    other_mask = mature_mask & ~result.customer_counts.index.isin(q4_months)

    def weighted_m2(mask: pd.Series) -> tuple[float, float, float, int]:
        size = float(result.cohort_sizes[mask].sum())
        active = float(result.customer_counts.loc[mask, 2].sum())
        rate = active / size if size > 0 else float("nan")
        return rate, active, size, int(mask.sum())

    q4_rate, q4_active, q4_size, q4_cohorts = weighted_m2(q4_mask)
    other_rate, other_active, other_size, other_cohorts = weighted_m2(other_mask)
    q4_detail = (
        result.customer_counts.loc[q4_mask, [2]]
        .assign(cohort_customers=result.cohort_sizes[q4_mask], cohort_m2=lambda df: df[2] / df["cohort_customers"])
        .rename(columns={2: "active_m2"})
    )

    # --- First-month behaviour: 2+ orders vs one order in month 0 ----------
    eligible_customers = result.customer_counts[2].dropna().index
    eligible_ids = cohorts.loc[cohorts["cohort_month"].isin(eligible_customers), "customer_id"].unique()

    month0 = cohorts.loc[
        (cohorts["month_index"] == 0) & (cohorts["customer_id"].isin(eligible_ids))
    ]
    m0_orders = month0.groupby("customer_id")["invoice"].nunique()
    m0_spend = month0.groupby("customer_id")["revenue"].sum()
    active_m2_ids = set(
        cohorts.loc[
            (cohorts["month_index"] == 2) & (cohorts["customer_id"].isin(eligible_ids)),
            "customer_id",
        ]
    )
    behaviour = pd.DataFrame(
        {
            "cohort_month": cohorts.drop_duplicates("customer_id").set_index("customer_id")["cohort_month"].reindex(m0_orders.index),
            "m0_orders": m0_orders,
            "m0_spend": m0_spend,
            "active_m2": m0_orders.index.isin(active_m2_ids),
        }
    )
    multi_mask = behaviour["m0_orders"] >= 2
    single = behaviour.loc[~multi_mask]
    multi = behaviour.loc[multi_mask]
    multi_order_effect = {
        "single_customers": int(len(single)),
        "single_m2_retention": float(single["active_m2"].mean()),
        "multi_customers": int(len(multi)),
        "multi_m2_retention": float(multi["active_m2"].mean()),
        "lift": float(multi["active_m2"].mean() / single["active_m2"].mean()),
    }

    # First-month spend quartiles, computed within each cohort so seasonality
    # and cohort mix do not distort the comparison.
    behaviour["spend_quartile"] = behaviour.groupby("cohort_month")["m0_spend"].transform(
        lambda s: pd.qcut(
            s.rank(method="first"),
            4,
            labels=["Q1 lowest", "Q2", "Q3", "Q4 highest"],
        )
    )
    spend_quartiles = (
        behaviour.groupby("spend_quartile", observed=True)
        .agg(
            customers=("active_m2", "size"),
            m2_retention=("active_m2", "mean"),
            avg_first_month_spend=("m0_spend", "mean"),
        )
        .reset_index()
    )

    # --- Market and concentration context ----------------------------------
    markets = country_retention_summary(data, horizon=horizon).set_index("country")
    uk = markets.loc["United Kingdom"]
    market_context = {
        "uk_customers": int(uk["customers"]),
        "uk_customer_share": float(uk["customers"] / data["customer_id"].nunique()),
        "uk_revenue_share": float(uk["revenue_share"]),
        "uk_m2_retention": float(uk["m2_retention"]),
        "germany_customers": int(markets.loc["Germany", "customers"]),
        "germany_m2_retention": float(markets.loc["Germany", "m2_retention"]),
        "france_customers": int(markets.loc["France", "customers"]),
        "france_m2_retention": float(markets.loc["France", "m2_retention"]),
    }

    revenue_by_customer = data.groupby("customer_id")["revenue"].sum().sort_values(ascending=False)
    cumulative_share = revenue_by_customer.cumsum() / revenue_by_customer.sum()

    def top_share(fraction: float) -> float:
        n = int(np.ceil(len(revenue_by_customer) * fraction))
        return float(cumulative_share.iloc[n - 1])

    return {
        "overall_m1_retention": overall_m1["retention"],
        "overall_m2_retention": overall_m2["retention"],
        "overall_m1_active": overall_m1["active"],
        "overall_m2_active": overall_m2["active"],
        "overall_m1_eligible": overall_m1["eligible_customers"],
        "overall_m2_eligible": overall_m2["eligible_customers"],
        "repeat_rate": repeat_rate,
        "q4_2010": {
            "m2_retention": q4_rate,
            "active": q4_active,
            "customers": q4_size,
            "cohorts": q4_cohorts,
            "detail": q4_detail,
        },
        "other_mature": {
            "m2_retention": other_rate,
            "active": other_active,
            "customers": other_size,
            "cohorts": other_cohorts,
        },
        "multi_order_effect": multi_order_effect,
        "spend_quartiles": spend_quartiles,
        "market_context": market_context,
        "top_5pct_revenue_share": top_share(0.05),
        "top_10pct_revenue_share": top_share(0.10),
    }


# Written business insights based on the full cleaned Online Retail II dataset.
# Numbers are re-computed and narrated in notebooks/cohort_analysis.ipynb and
# documented in docs/insights_summary.md.
INSIGHT_CARDS: list[dict[str, str]] = [
    {
        "number": "01",
        "accent": "rose",
        "kicker": "First-60-day activation",
        "title": "Engineer a second order inside month 0",
        "thesis": (
            "Month-2 retention is 23.3%, yet customers who place a second order in "
            "their first month retain at nearly twice the rate."
        ),
        "evidence": (
            "39.3% month-2 retention for customers with 2+ orders in month 0 "
            "(n=877) vs 20.3% for single-order first months (n=4,782). Overall, "
            "72.4% of customers eventually order again, so the first two months "
            "are an acceleration problem rather than a lifetime-value problem."
        ),
        "action": (
            "Launch a 30-day second-purchase journey: a welcome series, a "
            "time-bound bundle or next-order incentive, and a reminder before "
            "month 1 closes. Prioritise single-order first-month customers."
        ),
        "measure": (
            "Incremental month-2 retention for the treated group vs a holdout, "
            "plus the share of month-0 customers placing a second order."
        ),
    },
    {
        "number": "02",
        "accent": "amber",
        "kicker": "Seasonal cohort playbook",
        "title": "Treat Q4 cohorts with a January activation sprint",
        "thesis": (
            "Holiday-season acquisition cohorts retain far worse by month 2 than "
            "the rest of the year."
        ),
        "evidence": (
            "Q4 2010 cohorts retained 11.4% at month 2 (89 of 778 customers) vs "
            "25.2% for other mature cohorts. October 2010: 14.6%; November 2010: "
            "9.2%; December 2010: 5.3% (n=76)."
        ),
        "action": (
            "Pre-build a January onboarding and win-back sequence for Q4 "
            "first-time buyers: relevant January offers, category discovery and "
            "a second-order incentive. Review Q4 2011 cohorts once their month-2 "
            "window is complete."
        ),
        "measure": (
            "Q4 2011 month-2 retention vs the 11.4% Q4 2010 baseline and the "
            "25.2% non-Q4 baseline."
        ),
    },
    {
        "number": "03",
        "accent": "teal",
        "kicker": "Value-tiered onboarding",
        "title": "Match onboarding to first-basket value",
        "thesis": (
            "Higher first-month spend is associated with stronger month-2 "
            "retention, so a single retention playbook leaves low-value first "
            "orders behind."
        ),
        "evidence": (
            "Month-2 retention climbs from 14.6% in the lowest first-month spend "
            "quartile (avg £119.82) to 32.6% in the highest (avg £1,301.81). In "
            "the UK — 91.0% of customers and 82.8% of revenue — month-2 retention "
            "is 23.2%, vs 35.3% in Germany and 31.8% in France."
        ),
        "action": (
            "Tier onboarding: low-spend first orders get a low-threshold "
            "second-purchase offer; mid-tier gets bundles; high-value buyers get "
            "personal follow-up and early access. Pilot in the UK core market, "
            "where the absolute opportunity is largest."
        ),
        "measure": (
            "Month-2 retention and 60-day revenue per customer by first-month "
            "spend tier, with a holdout to separate correlation from lift."
        ),
    },
]
