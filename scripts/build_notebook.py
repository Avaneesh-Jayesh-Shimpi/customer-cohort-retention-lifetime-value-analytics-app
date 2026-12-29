"""Generate and execute the analysis notebook.

Usage:
    .\\.venv\\Scripts\\python.exe scripts\\build_notebook.py
"""

from __future__ import annotations

from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_PATH = ROOT / "notebooks" / "cohort_analysis.ipynb"


def md(text: str) -> nbformat.NotebookNode:
    return nbformat.v4.new_markdown_cell(text.strip())


def code(text: str) -> nbformat.NotebookNode:
    return nbformat.v4.new_code_cell(text.strip())


cells = [
    md(
        """
# Customer Cohort Retention & Lifetime Value Analysis

**Dataset:** UCI Online Retail II (transactions from 1 Dec 2009 to 9 Dec 2011)  
**Unit of analysis:** one row per cleaned customer invoice (order), with all line items summed to revenue.  
**Companion app:** [`app.py`](../app.py) · **Written insights:** [`docs/insights_summary.md`](../docs/insights_summary.md)

This notebook is the end-to-end analysis behind the Streamlit dashboard. It covers the cleaning audit, cohort construction, customer and revenue retention heat maps, retention curves, historical and same-age LTV, country and new-vs-returning segments, and the evidence behind the three business insights on month-2 retention.

All figures use the **cleaned** dataset saved in `data/` and are reproducible without the raw Excel files. To rebuild `data/` from the raw UCI archive, run `python scripts/build_data.py`.

![Dashboard overview](../docs/screenshots/01_overview.png)
"""
    ),
    md(
        """
## 0. Setup and data loading

The project root is resolved relative to the working directory so the notebook works whether Jupyter starts in the project root or in `notebooks/`.
"""
    ),
    code(
        """
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

ROOT = Path.cwd().resolve()
if not (ROOT / "src").exists():
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

pd.set_option("display.max_columns", 30)
pd.set_option("display.width", 180)

from src.charts import (
    cohort_heatmap,
    cohort_label,
    ltv_trajectory_chart,
    market_bar_chart,
    new_returning_retention_chart,
    new_returning_revenue_chart,
    retention_curve_chart,
)
from src.cohorts import assign_cohorts
from src.insights import INSIGHT_CARDS, compute_insight_evidence
from src.ltv import cohort_ltv_curves, cohort_ltv_table, overall_ltv_curve
from src.retention import (
    build_retention_matrices,
    overall_retention_curve,
    weighted_retention_at_age,
)
from src.segments import country_retention_summary, new_vs_returning_monthly

INVOICES_PATH = ROOT / "data" / "cleaned_invoices.csv"
REPORT_PATH = ROOT / "data" / "cleaning_report.json"
EXPORT_DIR = ROOT / "data" / "exports"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
PLOT_RENDERER = "plotly_mimetype"

invoices = pd.read_csv(INVOICES_PATH, parse_dates=["invoice_date"])
report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))

print(f"Python {sys.version.split()[0]} | pandas {pd.__version__} | numpy {np.__version__}")
print(f"Cleaned orders: {len(invoices):,}")
print(f"Customers:      {invoices['customer_id'].nunique():,}")
print(f"Markets:        {invoices['country'].nunique()}")
print(f"Date range:     {invoices['invoice_date'].min():%d %b %Y} to {invoices['invoice_date'].max():%d %b %Y}")
print(f"Revenue:        GBP {invoices['revenue'].sum():,.2f}")
invoices.head()
"""
    ),
    md(
        """
## 1. Data cleaning audit

The two yearly sheets are concatenated and de-duplicated first. Cleaning then removes malformed rows, cancelled invoices (`Invoice` starting with `C`), rows with a missing `Customer ID`, non-positive quantities, and non-positive prices. The non-positive price rule is an extra guard on top of the brief: 70 free/zero-price adjustments are removed so every order contributes positive revenue.

The two sheets overlap for **1–9 Dec 2010**; exact-row de-duplication removes those repeats. Negative quantities are already captured by the cancelled-invoice and missing-customer steps, so the explicit quantity rule removes 0 additional rows on the full data.
"""
    ),
    code(
        """
audit_rows = [
    ("Raw rows across both yearly sheets", report["raw_rows"], "Starting point"),
    ("Exact duplicates removed", report["duplicates_removed"], "Includes 1–9 Dec 2010 sheet overlap"),
    ("Malformed records removed", report["invalid_rows_removed"], "Missing/unparseable key fields"),
    ("Cancelled invoices removed (C…)", report["cancelled_invoices_removed"], "Invoice starts with C"),
    ("Missing Customer IDs removed", report["missing_customer_ids_removed"], "Cannot attribute to a customer"),
    ("Non-positive quantity removed", report["nonpositive_quantity_removed"], "quantity <= 0"),
    ("Non-positive price removed", report["nonpositive_price_removed"], "price <= 0"),
    ("Clean line items", report["clean_rows"], "Kept"),
]
audit = pd.DataFrame(audit_rows, columns=["Cleaning step", "Rows", "Rule / note"])
audit["Rows"] = audit["Rows"].map(lambda value: f"{int(value):,}")
audit["% of raw"] = [
    f"{int(row.Rows.replace(',', '')) / int(report['raw_rows']):.1%}" for row in audit.itertuples()
]
display(audit)

print(f"Cleaned orders (invoices): {report['invoices']:,}")
print(f"Unique customers:          {report['customers']:,}")
print(f"Markets:                   {report['countries']}")
print(f"Clean line items:          {report['clean_rows']:,} ({report['clean_rows'] / report['raw_rows']:.1%} of raw rows)")
print(f"Revenue after cleaning:    GBP {report['total_revenue']:,.2f}")
"""
    ),
    md(
        """
## 2. Headline metrics (full cleaned dataset, Dec 2009 – Dec 2011)

- **Cohort:** customers are grouped by the calendar month of their first purchase inside the current view (`cohort_month`). Month 0 is that first purchase month.
- **Customer retention at month m:** active customers in the cohort in month m ÷ cohort size. An active customer has at least one cleaned invoice in that calendar month.
- **Revenue retention at month m:** cohort revenue in month m ÷ cohort revenue in month 0. It can exceed 100%.
- **LTV:** historical cumulative revenue per customer over the observed window. It is **not** a predictive CLV model; newer cohorts have had less time to spend.

Overall month-1 and month-2 retention are cohort-size-weighted across every cohort old enough to be observed at that age.
"""
    ),
    code(
        """
cohort_orders = assign_cohorts(invoices)
retention = build_retention_matrices(cohort_orders)

m1 = weighted_retention_at_age(retention, 1)
m2 = weighted_retention_at_age(retention, 2)

total_revenue = float(invoices["revenue"].sum())
total_orders = int(invoices["invoice"].nunique())
total_customers = int(invoices["customer_id"].nunique())
historical_ltv = total_revenue / total_customers
aov = total_revenue / total_orders
purchase_frequency = total_orders / total_customers
repeat_rate = float((invoices.groupby("customer_id")["invoice"].nunique() > 1).mean())

headline_rows = [
    ("Customers", total_customers, "Unique cleaned customers"),
    ("Cleaned orders", total_orders, "Unique cleaned invoices"),
    ("Revenue (GBP)", total_revenue, "Sum of cleaned order revenue"),
    ("Historical LTV (GBP)", historical_ltv, "All observed revenue / customers (not predictive)"),
    ("AOV (GBP)", aov, "Revenue / orders"),
    ("Orders per customer", purchase_frequency, "Purchase frequency"),
    ("Repeat rate", repeat_rate, "Share of customers with 2+ orders"),
    ("Month-1 retention", m1["retention"], f"{int(m1['active']):,} of {int(m1['eligible_customers']):,} customers across {int(m1['eligible_cohorts'])} cohorts"),
    ("Month-2 retention", m2["retention"], f"{int(m2['active']):,} of {int(m2['eligible_customers']):,} customers across {int(m2['eligible_cohorts'])} cohorts"),
]
headline = pd.DataFrame(headline_rows, columns=["Metric", "Value", "Definition"])
headline.to_csv(EXPORT_DIR / "headline_metrics.csv", index=False)

headline_display = headline.copy()
headline_display["Value"] = [
    f"{value:,.1%}" if metric in {"Repeat rate", "Month-1 retention", "Month-2 retention"}
    else (f"GBP {value:,.2f}" if "GBP" in metric else f"{value:,.2f}" if metric == "Orders per customer" else f"{value:,.0f}")
    for metric, value in zip(headline["Metric"], headline["Value"])
]
display(headline_display)
"""
    ),
    md(
        """
## 3. Cohort retention heat maps

The customer retention matrix shows the share of each acquisition cohort that is active again in each month since first purchase. Every cohort starts at 100% in month 0 by construction. Blank cells are months a cohort has not reached yet.

The revenue retention matrix divides each month's cohort revenue by that cohort's month-0 revenue. Values above 100% mean the customers still active are spending more than the cohort did in its first month; small cohorts with large wholesale orders can swing sharply. The heat maps use a 0–100% scale for customer retention and a capped 0–150% colour scale for revenue retention.
"""
    ),
    code(
        """
customer_pct = (retention.customer_retention * 100).round(1)
revenue_pct = (retention.revenue_retention * 100).round(1)

print(f"Customer retention matrix: {customer_pct.shape[0]} cohorts x {customer_pct.shape[1]} ages (M0–M{retention.max_age})")
print(f"Observed cells: {int(retention.customer_retention.notna().sum().sum()):,} of {retention.customer_retention.size:,}")
print("First five cohorts, first six months (%):")
display(customer_pct.iloc[:5, :6])

cohort_heatmap(retention, "customer").show(renderer=PLOT_RENDERER)
"""
    ),
    code(
        """
cohort_heatmap(retention, "revenue").show(renderer=PLOT_RENDERER)
"""
    ),
    code(
        """
# Tidy long export used by the dashboard download
customer_long = (
    retention.customer_retention.rename_axis("cohort_month")
    .stack()
    .dropna()
    .rename("customer_retention")
    .reset_index()
)
revenue_long = (
    retention.revenue_retention.rename_axis("cohort_month")
    .stack()
    .dropna()
    .rename("revenue_retention")
    .reset_index()
)
assert (customer_long.columns == ["cohort_month", "month_index", "customer_retention"]).all()
assert (revenue_long.columns == ["cohort_month", "month_index", "revenue_retention"]).all()
assert (customer_long["customer_retention"] > 0).all() and (customer_long["customer_retention"] <= 1.0000001).all()
print(f"Customer retention cells: {len(customer_long):,} | Revenue retention cells: {len(revenue_long):,}")
print(f"Highest revenue retention cell: {revenue_long['revenue_retention'].max():.1%}")
print(f"Cohorts with a 100%+ revenue retention month: {(revenue_long.groupby('cohort_month')['revenue_retention'].max() >= 1).sum()} of {revenue_long['cohort_month'].nunique()}")
"""
    ),
    md(
        """
## 4. Retention curves and same-age comparisons

The weighted average line changes with each month's eligible cohorts: at month m it uses every cohort that has reached age m, weighted by cohort size. Individual cohort lines stop at each cohort's latest observed month, which is why newer cohorts have shorter curves.

The dotted vertical line marks month 2, the focus of the business insights.
"""
    ),
    code(
        """
overall_curve = overall_retention_curve(retention, "customer")
overall_curve.to_csv(EXPORT_DIR / "weighted_retention_curve.csv", index=False)

curve_display = overall_curve.loc[overall_curve["month_index"] <= 6].copy()
curve_display["rate"] = curve_display["rate"].map(lambda v: f"{v:.1%}" if pd.notna(v) else "-")
display(curve_display)

top_cohorts = retention.cohort_sizes.sort_values(ascending=False).head(3).index.tolist()
print("Three largest cohorts shown below:", ", ".join(cohort_label(c) for c in top_cohorts))
retention_curve_chart(retention, top_cohorts, metric="customer").show(renderer=PLOT_RENDERER)
"""
    ),
    code(
        """
revenue_curve = overall_retention_curve(retention, "revenue")
revenue_curve_display = revenue_curve.loc[revenue_curve["month_index"] <= 6].copy()
revenue_curve_display["rate"] = revenue_curve_display["rate"].map(lambda v: f"{v:.1%}" if pd.notna(v) else "-")
print("Cohort-size-weighted revenue retention (revenue in month m / month 0 revenue):")
display(revenue_curve_display)
retention_curve_chart(retention, top_cohorts, metric="revenue").show(renderer=PLOT_RENDERER)
"""
    ),
    md(
        """
## 5. Cohort LTV: AOV, purchase frequency, cumulative revenue

Historical LTV is cumulative revenue per customer over every observed month. Because older cohorts have had more time to buy, the headline same-age comparison uses **month 12** and includes only cohorts observed for at least 12 months (**13 cohorts**: Dec 2009 through Dec 2010).

The same-age LTV column is the fairest comparison; historical LTV shows lifetime value accumulated to date. AOV and purchase frequency explain part of the gap between cohorts, but both are sensitive to wholesale customers in small cohorts.
"""
    ),
    code(
        """
ltv = cohort_ltv_table(cohort_orders, horizon=12)
ltv_table = ltv.table.copy()
ltv_table.to_csv(EXPORT_DIR / "cohort_ltv_m12.csv", index=False)

ltv_display = pd.DataFrame(
    {
        "Cohort": ltv_table["cohort_month"].map(cohort_label),
        "Customers": ltv_table["customers"].astype(int),
        "Orders": ltv_table["orders"].astype(int),
        "Revenue (GBP)": ltv_table["total_revenue"].round(0),
        "AOV (GBP)": ltv_table["aov"].round(0),
        "Orders/cust.": ltv_table["purchase_frequency"].round(1),
        "Historical LTV (GBP)": ltv_table["historical_ltv"].round(0),
        "Repeat rate": ltv_table["repeat_rate"].map(lambda v: f"{v:.1%}"),
        "M1 ret.": ltv_table["m1_retention"].map(lambda v: f"{v:.1%}" if pd.notna(v) else "—"),
        "M2 ret.": ltv_table["m2_retention"].map(lambda v: f"{v:.1%}" if pd.notna(v) else "—"),
        "LTV @ M12 (GBP)": ltv_table["ltv_at_horizon"].map(lambda v: f"{v:,.0f}" if pd.notna(v) else "—"),
        "Months obs.": ltv_table["observed_months"].astype(int),
    }
)

print(f"Same-age comparison at M12: {ltv.eligible_cohorts} eligible cohorts")
print(f"Best cohort at M12:   {cohort_label(ltv.best['cohort_month'])} = GBP {ltv.best['ltv_at_horizon']:,.2f} ({int(ltv.best['customers']):,} customers; AOV GBP {ltv.best['aov']:,.0f})")
print(f"Lowest cohort at M12: {cohort_label(ltv.worst['cohort_month'])} = GBP {ltv.worst['ltv_at_horizon']:,.2f} ({int(ltv.worst['customers']):,} customers; AOV GBP {ltv.worst['aov']:,.0f})")
print(f"Median cohort at M12: GBP {ltv.median_ltv_at_horizon:,.2f}")
print(f"Historical LTV, all observed months: GBP {historical_ltv:,.2f} (favours older cohorts)")
display(ltv_display)
"""
    ),
    code(
        """
ltv_curves = cohort_ltv_curves(cohort_orders)
overall_ltv = overall_ltv_curve(cohort_orders)
overall_ltv.to_csv(EXPORT_DIR / "overall_ltv_curve.csv", index=False)

picked = []
for cohort in [ltv.best["cohort_month"], ltv.worst["cohort_month"], *top_cohorts]:
    if cohort not in picked:
        picked.append(cohort)
print("Cohorts plotted:", ", ".join(cohort_label(c) for c in picked))
ltv_trajectory_chart(ltv_curves, overall_ltv, picked, horizon=12).show(renderer=PLOT_RENDERER)
"""
    ),
    md(
        """
**Reading the LTV results**

- **Dec 2009** is the best M12 cohort at **£5,317** per customer, with **16.1 orders per customer** and a **£555 AOV**. It is also the largest cohort (955 customers) and the oldest, which matters because it is **left-censored** (the dataset begins in Dec 2009, so some customers may have purchased before the window opened).
- **Dec 2010** is the weakest M12 cohort at **£824** per customer, with **2.1 orders per customer** and a **£401 AOV**. It is a small holiday cohort (76 customers) and mirrors the seasonal weakness explored in Insight 2.
- The **median M12 LTV is £1,318**, while overall **historical LTV is £2,955**. The gap between median and historical LTV reflects how much of total value sits in the oldest and largest cohorts, not a forecast for a new customer.
"""
    ),
    md(
        """
## 6. Segment cuts

### 6.1 By country

Each market's cohorts are rebuilt from first purchases **inside that market** (and inside the filtered date window in the app). The chart shows the top 10 markets by revenue with at least 10 customers; the table includes every market. Markets with fewer than 30 customers are small samples (37 of 41 markets here), so their rates are directional.
"""
    ),
    code(
        """
markets = country_retention_summary(invoices, horizon=12)
markets.to_csv(EXPORT_DIR / "country_summary.csv", index=False)

market_display = pd.DataFrame(
    {
        "Market": markets["country"],
        "Customers": markets["customers"].astype(int),
        "Orders": markets["orders"].astype(int),
        "Revenue (GBP)": markets["revenue"].round(0),
        "Rev. share": markets["revenue_share"].map(lambda v: f"{v:.1%}"),
        "AOV (GBP)": markets["aov"].round(0),
        "Orders/cust.": markets["purchase_frequency"].round(1),
        "Historical LTV (GBP)": markets["historical_ltv"].round(0),
        "Repeat rate": markets["repeat_rate"].map(lambda v: f"{v:.1%}"),
        "M1 ret.": markets["m1_retention"].map(lambda v: f"{v:.1%}" if pd.notna(v) else "—"),
        "M2 ret.": markets["m2_retention"].map(lambda v: f"{v:.1%}" if pd.notna(v) else "—"),
        "LTV @ M12 (GBP)": markets["ltv_at_horizon"].map(lambda v: f"{v:,.0f}" if pd.notna(v) else "—"),
    }
)
print(f"Markets in view: {len(markets)} | Markets with fewer than 30 customers: {int((markets['customers'] < 30).sum())}")
display(market_display.head(10))
market_bar_chart(markets, column="m2_retention", metric_label="M2 retention", value_type="pct").show(renderer=PLOT_RENDERER)
"""
    ),
    md(
        """
### 6.2 New vs returning customers

There is no explicit new/returning flag in the source data, so both groups are defined from behaviour inside the current view:

- **New customer-month:** a customer in their first purchase month (cohort month 0). Their next-month purchase rate is classic **M1 retention**.
- **Returning customer-month:** an active customer whose first purchase was in an earlier calendar month inside the window. Their next-month purchase rate tracks repeat behaviour of the active returning base.
- **Revenue mix:** revenue from month-0 customers (new) vs customers who bought earlier in the window (returning) in each calendar month.

Both retention lines use the same monthly calendar, and the final month has no next month, so it is excluded from the next-month rates.
"""
    ),
    code(
        """
new_ret = new_vs_returning_monthly(invoices)
new_ret.monthly.to_csv(EXPORT_DIR / "new_vs_returning_monthly.csv", index=False)

nr_summary = new_ret.summary
nr_display = pd.DataFrame(
    [
        ("New customers observed", f"{nr_summary['new_customers_total']:,}", "Distinct first-purchase customers in the window"),
        ("New-customer M1 retention", f"{nr_summary['new_m1_retention']:.1%}", "New customers who buy again the next calendar month"),
        ("Returning next-month retention", f"{nr_summary['returning_next_month_retention']:.1%}", "Active returning customers who buy again the next month"),
        ("Returning revenue share", f"{nr_summary['returning_revenue_share']:.1%}", "Share of revenue from customers past their first purchase month"),
        ("Returning customer-month share", f"{nr_summary['returning_customer_share']:.1%}", "Share of active customer-months from returning customers"),
        ("Months observed", f"{nr_summary['months_observed']}", "Calendar months in the view"),
    ],
    columns=["Metric", "Value", "Definition"],
)
display(nr_display)

new_returning_retention_chart(new_ret.monthly).show(renderer=PLOT_RENDERER)
"""
    ),
    code(
        """
new_returning_revenue_chart(new_ret.monthly).show(renderer=PLOT_RENDERER)
"""
    ),
    md(
        """
New buyers retain far worse than the existing base: new-customer M1 retention is **23.1%**, while active returning customers buy again the next month at **41.9%**. Returning customers generate **82.6%** of revenue and **77.0%** of active customer-months. This does not mean acquisition is unimportant — it means the first two months are where the biggest retention gap appears, and where the three insights below focus.
"""
    ),
    md(
        """
## 7. Three business insights to lift month-2 retention

All three insights use the full cleaned dataset and the same **month-2-eligible cohort basis** behind the 23.3% headline: 23 cohorts observed through month 2, covering 5,659 customers, of whom 1,317 were active in month 2. Each insight ends with an action and a holdout-based measurement plan; they are testable hypotheses, not causal claims.
"""
    ),
    code(
        """
evidence = compute_insight_evidence(invoices, cohort_orders=cohort_orders, retention=retention)
effect = evidence["multi_order_effect"]
q4 = evidence["q4_2010"]
other = evidence["other_mature"]
quartiles = evidence["spend_quartiles"].copy()
market_ctx = evidence["market_context"]

print("=== INSIGHT 1 · Engineer a second order inside month 0 ===")
print(f"Month-2 retention with 2+ orders in month 0: {effect['multi_m2_retention']:.1%} (n={effect['multi_customers']:,})")
print(f"Month-2 retention with 1 order in month 0:    {effect['single_m2_retention']:.1%} (n={effect['single_customers']:,})")
print(f"Lift: {effect['lift']:.2f}x | Overall repeat rate: {evidence['repeat_rate']:.1%}")
print()
print("=== INSIGHT 2 · Treat Q4 cohorts with a January activation sprint ===")
print(f"Q4 2010 M2 retention: {q4['m2_retention']:.1%} ({int(q4['active'])} of {int(q4['customers']):,} customers; {q4['cohorts']} cohorts)")
print(f"Other mature cohorts M2 retention: {other['m2_retention']:.1%} ({int(other['active'])} of {int(other['customers']):,} customers; {other['cohorts']} cohorts)")
q4_detail = q4["detail"].copy()
q4_detail.index = q4_detail.index.map(lambda d: pd.Timestamp(d).strftime("%b %Y"))
print("Q4 2010 month detail:")
display(q4_detail.assign(cohort_m2=q4_detail["cohort_m2"].map(lambda v: f"{v:.1%}")).rename(columns={"active_m2": "active in M2", "cohort_customers": "cohort customers", "cohort_m2": "M2 retention"}))
q4_detail.to_csv(EXPORT_DIR / "q4_2010_detail.csv")
print()
print("=== INSIGHT 3 · Match onboarding to first-basket value ===")
quartiles_display = quartiles.copy()
quartiles_display["m2_retention"] = quartiles_display["m2_retention"].map(lambda v: f"{v:.1%}")
quartiles_display["avg_first_month_spend"] = quartiles_display["avg_first_month_spend"].map(lambda v: f"GBP {v:,.2f}")
display(quartiles_display.rename(columns={"spend_quartile": "First-month spend quartile", "customers": "Customers", "m2_retention": "M2 retention", "avg_first_month_spend": "Avg month-0 spend"}))
quartiles.to_csv(EXPORT_DIR / "first_month_spend_quartiles.csv", index=False)
print(f"UK: {market_ctx['uk_customers']:,} customers ({market_ctx['uk_customer_share']:.1%}), {market_ctx['uk_revenue_share']:.1%} of revenue, M2 retention {market_ctx['uk_m2_retention']:.1%}")
print(f"Germany: {market_ctx['germany_customers']} customers, M2 retention {market_ctx['germany_m2_retention']:.1%}")
print(f"France: {market_ctx['france_customers']} customers, M2 retention {market_ctx['france_m2_retention']:.1%}")
print()
print("=== Concentration context ===")
print(f"Top 5% of customers by revenue:  {evidence['top_5pct_revenue_share']:.1%} of revenue")
print(f"Top 10% of customers by revenue: {evidence['top_10pct_revenue_share']:.1%} of revenue")
"""
    ),
    code(
        """
# Guardrail: the written insight cards must stay aligned with the computed evidence.
assert f"{evidence['overall_m2_retention']:.1%}" == "23.3%"
assert f"{effect['multi_m2_retention']:.1%}" == "39.3%" and f"{effect['single_m2_retention']:.1%}" == "20.3%"
assert f"{effect['lift']:.2f}x" == "1.94x"
assert f"{q4['m2_retention']:.1%}" == "11.4%" and f"{other['m2_retention']:.1%}" == "25.2%"
assert f"{quartiles.iloc[0]['m2_retention']:.1%}" == "14.6%" and f"{quartiles.iloc[-1]['m2_retention']:.1%}" == "32.6%"
assert f"{market_ctx['uk_m2_retention']:.1%}" == "23.2%"
assert f"{market_ctx['germany_m2_retention']:.1%}" == "35.3%"
assert f"{market_ctx['france_m2_retention']:.1%}" == "31.8%"

for card in INSIGHT_CARDS:
    print(f"[{card['number']}] {card['kicker']} — {card['title']}")
    print(f"  Thesis:   {card['thesis']}")
    print(f"  Evidence: {card['evidence']}")
    print(f"  Action:   {card['action']}")
    print(f"  Measure:  {card['measure']}")
    print()
print("All insight guardrails passed.")
"""
    ),
    md(
        """
### Insight detail and caveats

**1. Engineer a second order inside month 0.** Customers with 2+ orders in their first month retain at **39.3%** in month 2 (n=877) vs **20.3%** for single-order first months (n=4,782) — a **1.94×** lift. Overall **72.4%** of customers eventually place another order, so the first two months look like an acceleration problem rather than a lifetime-value problem. *Action:* a 30-day second-purchase journey (welcome series, time-bound bundle or next-order incentive, reminder before month 1 closes), prioritising single-order first-month customers. *Measure:* incremental month-2 retention vs a holdout and the share of month-0 customers placing a second order. *Caveat:* this is an association; customers with higher intent may self-select into a second order.

**2. Treat Q4 cohorts with a January activation sprint.** Q4 2010 cohorts retained **11.4%** at month 2 (89 of 778) vs **25.2%** for other mature cohorts (1,228 of 4,881 across 20 cohorts). October 2010: 14.6%; November 2010: 9.2%; December 2010: 5.3% (n=76). *Action:* pre-build a January onboarding and win-back sequence for Q4 first-time buyers (relevant January offers, category discovery, second-order incentive); review Q4 2011 once its month-2 window is complete. *Measure:* Q4 2011 month-2 retention vs the 11.4% Q4 2010 baseline and the 25.2% non-Q4 baseline. *Caveat:* Q4 cohorts may differ in customer mix (gift buyers, one-off seasonal shoppers); a single pre-period is not proof of seasonality.

**3. Match onboarding to first-basket value.** Month-2 retention climbs from **14.6%** in the lowest first-month spend quartile (avg £119.82) to **20.3%**, **25.6%** and **32.6%** in the top quartile (avg £1,301.81). The UK is 91.0% of customers and 82.8% of revenue with 23.2% month-2 retention, vs 35.3% in Germany and 31.8% in France. *Action:* tier onboarding — low-spend first orders get a low-threshold second-purchase offer, mid-tier gets bundles, high-value buyers get personal follow-up and early access; pilot in the UK core market where the absolute opportunity is largest. *Measure:* month-2 retention and 60-day revenue per customer by first-month spend tier with a holdout. *Caveat:* spend tier correlates with customer type (wholesale vs retail) and is not causal; quartiles are computed within cohort to avoid seasonality/mix distortion.
"""
    ),
    md(
        r"""
## 8. Definitions, limitations and reproducibility

### Definitions
| Term | Definition |
|---|---|
| Cleaned order | One invoice for one customer on one date; line items summed to revenue. |
| Active customer (month) | Customer with at least one cleaned invoice in that calendar month. |
| Cohort | Group of customers by their first purchase month inside the current view. |
| Month 0 | First purchase month; M1 is the next calendar month. |
| Customer retention (m) | Active customers in month m ÷ cohort size. |
| Revenue retention (m) | Cohort revenue in month m ÷ cohort revenue in month 0 (can exceed 100%). |
| Historical LTV | Cumulative revenue per customer over all observed months to date. |
| Same-age LTV (m) | Cumulative revenue per customer through month m, compared only across cohorts observed through month m. |
| New vs returning | New = first purchase month inside the view; returning = first purchase in an earlier month inside the view. |

### Limitations
- **Historical LTV, not prediction.** It measures revenue actually observed; it does not forecast future CLV. Recent cohorts are immature. Dec 2011 is a partial month (data ends 9 Dec 2011), and Nov 2011 has not reached month 2.
- **Left-censoring.** The dataset starts on 1 Dec 2009, so the Dec 2009 cohort's first purchase may predate the window. In the app, filters are applied before cohort assignment, so selecting a later start date re-bases cohorts to the first purchase inside the selected window; customers with earlier purchases become "new" again.
- **Cancellations are dropped, not netted.** Original positive invoices whose returns were cancelled are not reversed, so revenue can be overstated for returned goods. Negative quantities are already captured by cancellation and missing-customer rules (0 additional rows removed).
- **Wholesale concentration and small samples.** The top 5% of customers by revenue generate 52.0% of revenue (top 10%: 64.0%); EIRE has 5 customers but 567 orders and £616,571 revenue. 37 of 41 markets have fewer than 30 customers. Revenue retention above 100% is often a few large wholesale orders in a small cohort.
- **Seasonality and mix.** Two years cover two Q4 periods, and Q4 2011 is only partially observed. Country comparisons reflect different customer mixes and wholesale/retail splits.
- **Correlation is not causation.** The three insights are hypotheses with proposed holdout tests, not estimated causal lift.
- **Unvalidated qualitative fields.** Cleaning keeps only rows with Customer ID, invoice, date, quantity, price and country; no product-category analysis is included here.

### Rebuild everything
```powershell
.\.venv\Scripts\python.exe scripts\build_data.py
.\.venv\Scripts\python.exe scripts\build_notebook.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\streamlit.exe run app.py
```

### Outputs written by this notebook
`data/exports/` receives `headline_metrics.csv`, `weighted_retention_curve.csv`, `cohort_ltv_m12.csv`, `overall_ltv_curve.csv`, `country_summary.csv`, `new_vs_returning_monthly.csv`, `q4_2010_detail.csv` and `first_month_spend_quartiles.csv`.
"""
    ),
]

notebook = nbformat.v4.new_notebook(
    cells=cells,
    metadata={
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python"},
    },
)

NOTEBOOK_PATH.parent.mkdir(parents=True, exist_ok=True)
client = NotebookClient(
    notebook,
    timeout=600,
    kernel_name="python3",
    resources={"metadata": {"path": str(NOTEBOOK_PATH.parent)}},
)
client.execute()
nbformat.write(notebook, NOTEBOOK_PATH)
print(f"Wrote {NOTEBOOK_PATH} ({NOTEBOOK_PATH.stat().st_size:,} bytes)")
