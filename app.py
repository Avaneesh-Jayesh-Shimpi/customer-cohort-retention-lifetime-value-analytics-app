"""Streamlit dashboard for Customer Cohort Retention & Lifetime Value Analytics."""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from src.charts import (
    AMBER,
    ROSE,
    TEAL,
    cohort_heatmap,
    cohort_label,
    ltv_trajectory_chart,
    market_bar_chart,
    new_returning_retention_chart,
    new_returning_revenue_chart,
    retention_curve_chart,
)
from src.cohorts import assign_cohorts, filter_invoices, validate_invoices
from src.exceptions import DataValidationError, EmptyDataError
from src.insights import INSIGHT_CARDS
from src.ltv import (
    LtvResult,
    cohort_ltv_curves,
    cohort_ltv_table,
    overall_ltv_curve,
)
from src.retention import (
    RetentionResult,
    build_retention_matrices,
    overall_retention_curve,
    retention_long_table,
    weighted_retention_at_age,
)
from src.segments import (
    NewReturningResult,
    country_retention_summary,
    new_vs_returning_monthly,
)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
INVOICES_PATH = DATA_DIR / "cleaned_invoices.csv"
REPORT_PATH = DATA_DIR / "cleaning_report.json"
CSS_PATH = ROOT / "assets" / "styles.css"

PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}
METRIC_OPTIONS = ["Customer retention", "Revenue retention"]
SEGMENT_OPTIONS = ["By country", "New vs returning"]
CURRENCY = "£"

st.set_page_config(
    page_title="Cohort Retention & LTV | Online Retail II",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# Formatting and HTML helpers
# ---------------------------------------------------------------------------
def fmt_int(value) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{int(round(float(value))):,}"


def fmt_money(value, decimals: int = 0) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{CURRENCY}{float(value):,.{decimals}f}"


def fmt_pct(value, decimals: int = 1) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value) * 100:.{decimals}f}%"


def fmt_compact_money(value) -> str:
    if value is None or pd.isna(value):
        return "—"
    value = float(value)
    if abs(value) >= 1_000_000_000:
        return f"{CURRENCY}{value / 1_000_000_000:.2f}B"
    if abs(value) >= 1_000_000:
        return f"{CURRENCY}{value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"{CURRENCY}{value / 1_000:.1f}k"
    return f"{CURRENCY}{value:,.0f}"


def date_window_label(start, end) -> str:
    start = pd.Timestamp(start)
    end = pd.Timestamp(end)
    if start.year == end.year and start.month == end.month:
        return start.strftime("%b %Y")
    return f"{start.strftime('%b %Y')} – {end.strftime('%b %Y')}"


def filter_signature(start_date, end_date, countries: list[str]) -> str:
    raw = f"{start_date}|{end_date}|{'|'.join(sorted(countries))}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:8]


def file_stub(start_date, end_date, countries: list[str]) -> str:
    start = pd.Timestamp(start_date).strftime("%Y%m%d")
    end = pd.Timestamp(end_date).strftime("%Y%m%d")
    markets = "all-markets" if not countries else f"{len(countries)}-markets"
    return f"{start}_{end}_{markets}"


def card_header(
    eyebrow: str,
    title: str,
    desc: str = "",
    badge: str | None = None,
    badge_class: str = "",
    eyebrow_class: str = "",
) -> str:
    safe_title = html.escape(title)
    desc_html = f'<p class="card-desc">{html.escape(desc)}</p>' if desc else ""
    badge_html = (
        f'<div class="card-badge {badge_class}">{html.escape(str(badge))}</div>'
        if badge
        else ""
    )
    return (
        '<div class="card-head"><div>'
        f'<div class="card-eyebrow {eyebrow_class}">{html.escape(eyebrow)}</div>'
        f'<div class="card-title">{safe_title}</div>'
        f"{desc_html}</div>{badge_html}</div>"
    )


def kpi_cards_html(cards: list[dict[str, object]]) -> str:
    chunks = []
    for card in cards:
        accent = " accent" if card.get("accent") else ""
        chunks.append(
            f'<div class="kpi-card{accent}">'
            f'<div class="kpi-label">{html.escape(str(card["label"]))}</div>'
            f'<div class="kpi-value">{html.escape(str(card["value"]))}</div>'
            f'<div class="kpi-sub">{html.escape(str(card["sub"]))}</div>'
            "</div>"
        )
    return f'<div class="kpi-grid">{"".join(chunks)}</div>'


def mini_kpi_cards_html(cards: list[dict[str, str]]) -> str:
    chunks = []
    for card in cards:
        colour = f" {card['colour']}" if card.get("colour") else ""
        chunks.append(
            '<div class="mini-kpi">'
            f'<div class="label">{html.escape(card["label"])}</div>'
            f'<div class="value{colour}">{card["value"]}</div>'
            f'<div class="sub">{card["sub"]}</div>'
            "</div>"
        )
    return f'<div class="mini-kpi-grid">{"".join(chunks)}</div>'


def insights_html() -> str:
    cards = []
    for insight in INSIGHT_CARDS:
        cards.append(
            f'<div class="insight-card {insight["accent"]}">'
            f'<div class="insight-num">{html.escape(insight["number"])}</div>'
            '<div class="insight-body">'
            f'<div class="insight-kicker">{html.escape(insight["kicker"])}</div>'
            f'<div class="insight-title">{html.escape(insight["title"])}</div>'
            f'<p class="insight-thesis">{html.escape(insight["thesis"])}</p>'
            '<div class="insight-grid">'
            f'<div><span>Evidence</span><p>{html.escape(insight["evidence"])}</p></div>'
            f'<div><span>Action</span><p>{html.escape(insight["action"])}</p></div>'
            f'<div><span>Measure</span><p>{html.escape(insight["measure"])}</p></div>'
            "</div></div></div>"
        )
    return f'<div class="insight-stack">{"".join(cards)}</div>'


def cleaning_table_html(report: dict | None) -> str:
    if not report:
        return '<div class="callout neutral">Cleaning report not found. Rebuild data with scripts/build_data.py.</div>'
    raw_rows = int(report.get("raw_rows", 0))

    def removed(count) -> str:
        count = int(count)
        return f"−{count:,}" if count > 0 else "0"

    rows = [
        ("Raw rows across both yearly sheets", f"{raw_rows:,}", ""),
        ("Exact duplicates removed", removed(report.get("duplicates_removed", 0)), ""),
        ("Cancelled invoices removed (C…)", removed(report.get("cancelled_invoices_removed", 0)), ""),
        ("Missing Customer IDs removed", removed(report.get("missing_customer_ids_removed", 0)), ""),
        ("Negative quantity removed", removed(report.get("nonpositive_quantity_removed", 0)), ""),
        ("Non-positive price removed", removed(report.get("nonpositive_price_removed", 0)), ""),
    ]
    invalid = int(report.get("invalid_rows_removed", 0))
    if invalid:
        rows.append(("Malformed records removed", removed(invalid), ""))
    rows.extend(
        [
            ("Clean line items", f"{int(report.get('clean_rows', 0)):,}", "total"),
            ("Cleaned orders", f"{int(report.get('invoices', 0)):,}", ""),
            ("Unique customers", f"{int(report.get('customers', 0)):,}", ""),
            ("Markets", f"{int(report.get('countries', 0)):,}", ""),
        ]
    )
    body = "".join(
        f'<tr class="{cls}"><td>{html.escape(step)}</td><td>{value}</td></tr>'
        for step, value, cls in rows
    )
    return (
        '<table class="clean-table"><thead><tr><th>Cleaning step</th>'
        f'<th>Rows</th></tr></thead><tbody>{body}</tbody></table>'
    )


# ---------------------------------------------------------------------------
# Cached data and analysis
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_invoice_data(path: str) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["invoice_date"])
    return validate_invoices(frame)


@st.cache_data(show_spinner=False)
def load_cleaning_report(path: str) -> dict | None:
    report_path = Path(path)
    if not report_path.exists():
        return None
    return json.loads(report_path.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def compute_base_analysis(invoices: pd.DataFrame) -> dict:
    cohorts = assign_cohorts(invoices)
    retention = build_retention_matrices(cohorts)
    curves = cohort_ltv_curves(cohorts)
    overall_ltv = overall_ltv_curve(cohorts)
    new_returning = new_vs_returning_monthly(invoices)
    return {
        "cohorts": cohorts,
        "retention": retention,
        "curves": curves,
        "overall_ltv": overall_ltv,
        "new_returning": new_returning,
    }


@st.cache_data(show_spinner=False)
def compute_ltv_table(cohort_orders: pd.DataFrame, horizon: int) -> LtvResult:
    return cohort_ltv_table(cohort_orders, horizon=horizon)


@st.cache_data(show_spinner=False)
def compute_market_summary(invoices: pd.DataFrame, horizon: int) -> pd.DataFrame:
    return country_retention_summary(invoices, horizon=horizon)


def build_ltv_export(result: LtvResult) -> pd.DataFrame:
    table = result.table.copy()
    table["cohort_month"] = pd.to_datetime(table["cohort_month"]).dt.strftime("%Y-%m")
    table["horizon_months"] = result.horizon
    columns = [
        "cohort_month",
        "customers",
        "orders",
        "total_revenue",
        "aov",
        "purchase_frequency",
        "historical_ltv",
        "repeat_rate",
        "m1_retention",
        "m2_retention",
        "observed_months",
        "ltv_at_horizon",
        "horizon_months",
    ]
    return table[columns]


def build_retention_export(retention: RetentionResult) -> pd.DataFrame:
    customer = retention_long_table(retention, "customer")[
        ["cohort_month", "month_index", "cohort_customers", "retention_pct", "value"]
    ].rename(
        columns={
            "retention_pct": "customer_retention_pct",
            "value": "active_customers",
        }
    )
    revenue = retention_long_table(retention, "revenue")[
        ["cohort_month", "month_index", "retention_pct", "value"]
    ].rename(
        columns={"retention_pct": "revenue_retention_pct", "value": "monthly_revenue"}
    )
    merged = customer.merge(
        revenue, on=["cohort_month", "month_index"], how="outer"
    )
    merged["active_customers"] = merged["active_customers"].astype("Int64")
    return merged.sort_values(["cohort_month", "month_index"]).reset_index(drop=True)


def reset_filters(start_default, end_default) -> None:
    st.session_state["start_date"] = start_default
    st.session_state["end_date"] = end_default
    st.session_state["country_filter"] = []


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    word = singular if int(count) == 1 else (plural_form or f"{singular}s")
    return f"{int(count):,} {word}"


def csv_bytes(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8-sig")


# ---------------------------------------------------------------------------
# Page setup and data
# ---------------------------------------------------------------------------
if CSS_PATH.exists():
    st.markdown(f"<style>{CSS_PATH.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

if not INVOICES_PATH.exists():
    st.markdown(
        """
        <div class="hero">
          <div class="hero-top"><div>
            <div class="hero-kicker"><span class="dot"></span>Customer analytics · Online Retail II</div>
            <h1>Cohort retention &amp; lifetime value</h1>
            <p class="hero-sub">The app data file is missing. Build the cleaned dataset first, then reload this page.</p>
          </div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.error(f"Cleaned dataset not found at `{INVOICES_PATH}`.")
    st.markdown("Run the build script from the project root:")
    st.code(r".\.venv\Scripts\python.exe scripts\build_data.py", language="powershell")
    st.stop()

try:
    raw_invoices = load_invoice_data(str(INVOICES_PATH))
except Exception as exc:  # pragma: no cover - defensive app boundary
    st.error(f"Could not load `data/cleaned_invoices.csv`: {exc}")
    st.info("Rebuild the dataset with `python scripts/build_data.py` and refresh the page.")
    st.stop()

report = load_cleaning_report(str(REPORT_PATH))
min_date = raw_invoices["invoice_date"].min().date()
max_date = raw_invoices["invoice_date"].max().date()
all_countries = sorted(raw_invoices["country"].dropna().unique().tolist())

# ---------------------------------------------------------------------------
# Sidebar: brand and filters (rendered before analysis so errors stay fixable)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        """
        <div class="side-brand">
          <div class="side-logo">CC</div>
          <div>
            <div class="side-name">Cohort Lab</div>
            <div class="side-sub">Retention &amp; lifetime value</div>
          </div>
        </div>
        <div class="side-kicker">Filters</div>
        """,
        unsafe_allow_html=True,
    )
    start_date = st.date_input(
        "Start date",
        value=min_date,
        min_value=min_date,
        max_value=max_date,
        format="DD/MM/YYYY",
        key="start_date",
    )
    end_date = st.date_input(
        "End date",
        value=max_date,
        min_value=min_date,
        max_value=max_date,
        format="DD/MM/YYYY",
        key="end_date",
    )
    selected_countries = st.multiselect(
        "Markets",
        options=all_countries,
        default=[],
        placeholder="All markets",
        key="country_filter",
        help="Leave empty to include every market. Selecting markets rebuilds cohorts within those markets.",
    )
    if selected_countries:
        st.caption(f"{len(selected_countries)} of {len(all_countries)} markets selected")
    else:
        st.caption(f"All {len(all_countries)} markets included")
    st.button(
        "Reset filters",
        on_click=reset_filters,
        args=(min_date, max_date),
        width="stretch",
        key="reset_filters",
    )
    st.markdown(
        """
        <div class="side-block">
          <div class="label">How cohorts are built</div>
          <p>Filters apply first. Each customer joins the cohort of their first purchase inside the selected window and market, then every later order is measured in months since that purchase.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# Filter and compute
# ---------------------------------------------------------------------------
try:
    filtered_invoices = filter_invoices(
        raw_invoices,
        start_date=start_date,
        end_date=end_date,
        countries=selected_countries,
    )
except (DataValidationError, EmptyDataError) as exc:
    st.error(f"**Filter problem:** {exc}")
    st.info("Adjust the date range or markets in the sidebar and try again.")
    st.stop()
except Exception as exc:  # pragma: no cover - defensive app boundary
    st.error(f"Unexpected filter error: {exc}")
    st.stop()

filter_sig = filter_signature(start_date, end_date, selected_countries)
file_slug = file_stub(start_date, end_date, selected_countries)

try:
    with st.spinner("Rebuilding cohorts for the current filters..."):
        base = compute_base_analysis(filtered_invoices)
        retention: RetentionResult = base["retention"]
        cohorts: pd.DataFrame = base["cohorts"]
        ltv_curves: pd.DataFrame = base["curves"]
        overall_ltv: pd.DataFrame = base["overall_ltv"]
        new_returning: NewReturningResult = base["new_returning"]

        max_age = retention.max_age
        default_horizon = min(12, max_age) if max_age >= 1 else 0
        horizon_key = f"horizon_{filter_sig}"
        if max_age >= 1:
            horizon = int(st.session_state.get(horizon_key, default_horizon))
            horizon = max(1, min(max_age, horizon))
        else:
            horizon = 0

        ltv_result = compute_ltv_table(cohorts, horizon)
        market_summary = compute_market_summary(filtered_invoices, horizon)
except Exception as exc:  # pragma: no cover - defensive app boundary
    st.error(f"Could not compute the analysis for these filters: {exc}")
    st.info("Try a wider date range or reset the filters.")
    st.stop()

# Exports used in the sidebar and download centre
ltv_export = build_ltv_export(ltv_result)
retention_export = build_retention_export(retention)
orders_export = filtered_invoices.copy()
orders_export["invoice_date"] = orders_export["invoice_date"].dt.strftime("%Y-%m-%d")

with st.sidebar:
    st.markdown('<div class="side-kicker" style="margin-top:16px;">Export current view</div>', unsafe_allow_html=True)
    st.download_button(
        "Download cohort table (CSV)",
        data=csv_bytes(ltv_export),
        file_name=f"cohort_ltv_{file_slug}.csv",
        mime="text/csv",
        key="dl_ltv_sidebar",
        width="stretch",
    )
    clean_row_count = f"{int(report.get('clean_rows', 0)):,}" if report else "unknown"
    st.markdown(
        f"""
        <div class="side-foot">
          Data: UCI Online Retail II · {clean_row_count} cleaned line items aggregated to order level.<br>
          LTV is historical cumulative revenue per customer, not a prediction.
        </div>
        """,
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# Hero and KPI cards
# ---------------------------------------------------------------------------
active_customers = int(filtered_invoices["customer_id"].nunique())
active_orders = int(filtered_invoices["invoice"].nunique())
total_revenue = float(filtered_invoices["revenue"].sum())
historical_ltv = total_revenue / active_customers if active_customers else float("nan")
aov = total_revenue / active_orders if active_orders else float("nan")
purchase_frequency = active_orders / active_customers if active_customers else float("nan")
repeat_rate = float(
    (filtered_invoices.groupby("customer_id")["invoice"].nunique() > 1).mean()
)

m1_stats = weighted_retention_at_age(retention, 1)
m2_stats = weighted_retention_at_age(retention, 2)

window_label = date_window_label(
    filtered_invoices["invoice_date"].min(), filtered_invoices["invoice_date"].max()
)
if not selected_countries:
    market_label = f"All {len(all_countries)} markets"
elif len(selected_countries) == 1:
    market_label = selected_countries[0]
else:
    market_label = f"{len(selected_countries)} markets"

cohort_count = len(retention.cohorts)
cohort_word = "cohort" if cohort_count == 1 else "cohorts"
hero_html = f"""
<div class="hero">
  <div class="hero-top">
    <div>
      <div class="hero-kicker"><span class="dot"></span>Customer analytics · Online Retail II</div>
      <h1>Cohort retention &amp; lifetime value</h1>
      <p class="hero-sub">See how long each acquisition cohort keeps buying — and what it is worth at the same age. Cohorts rebuild from the first purchase inside your current filters.</p>
    </div>
    <div class="hero-stamp">
      <div class="stamp-label">Active view</div>
      <div class="stamp-value">{html.escape(window_label)}</div>
      <div class="stamp-sub">{html.escape(market_label)}</div>
    </div>
  </div>
  <div class="hero-pills">
    <span class="pill"><b>{cohort_count:,}</b> monthly {cohort_word}</span>
    <span class="pill"><b>{active_customers:,}</b> customers</span>
    <span class="pill"><b>{active_orders:,}</b> orders</span>
    <span class="pill"><b>{fmt_compact_money(total_revenue)}</b> revenue</span>
  </div>
</div>
"""
st.markdown(hero_html, unsafe_allow_html=True)

kpi_cards = [
    {
        "label": "LTV / customer",
        "value": fmt_money(historical_ltv),
        "sub": "All observed revenue ÷ customers",
    },
    {
        "label": "Avg. order value",
        "value": fmt_money(aov),
        "sub": "Revenue ÷ cleaned orders",
    },
    {
        "label": "Orders / customer",
        "value": f"{purchase_frequency:.1f}×" if pd.notna(purchase_frequency) else "—",
        "sub": "Purchase frequency",
    },
    {
        "label": "Month-1 retention",
        "value": fmt_pct(m1_stats["retention"]),
        "sub": (
            f"Weighted across {plural(int(m1_stats['eligible_cohorts']), 'mature cohort')}"
            if m1_stats["eligible_cohorts"]
            else "Needs one month of cohort history"
        ),
    },
    {
        "label": "Month-2 retention",
        "value": fmt_pct(m2_stats["retention"]),
        "sub": (
            f"Weighted across {plural(int(m2_stats['eligible_cohorts']), 'mature cohort')}"
            if m2_stats["eligible_cohorts"]
            else "Needs two months of cohort history"
        ),
        "accent": True,
    },
    {
        "label": "Repeat rate",
        "value": fmt_pct(repeat_rate),
        "sub": "Customers with 2+ orders in view",
    },
]
st.markdown(kpi_cards_html(kpi_cards), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab_heat, tab_curves, tab_ltv, tab_segments, tab_data = st.tabs(
    [
        "Retention heatmaps",
        "Retention curves",
        "Cohort LTV",
        "Segments",
        "Insights & data",
    ]
)

# ---------------------------------------------------------------------------
# 1. Retention heat maps
# ---------------------------------------------------------------------------
with tab_heat:
    with st.container(border=True):
        st.markdown(
            card_header(
                "Customer retention",
                "How many customers come back?",
                "Share of each acquisition cohort with at least one cleaned invoice in each month after its first purchase. Month 0 is the first purchase month by definition, so every cohort starts at 100%. Cohort size follows the · in each row label.",
                badge=f"{plural(cohort_count, 'cohort')} · M0–M{max_age}",
                badge_class="rose",
            ),
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            cohort_heatmap(retention, "customer"),
            width="stretch",
            theme=None,
            config=PLOTLY_CONFIG,
            key="chart_heat_customer",
        )
        st.markdown(
            '<div class="card-footer-note">Blank cells are months the cohort has not reached yet. Hover any cell for active-customer counts.</div>',
            unsafe_allow_html=True,
        )

    with st.container(border=True):
        st.markdown(
            card_header(
                "Revenue retention",
                "How much revenue comes back?",
                "Monthly revenue from each cohort divided by that cohort’s revenue in month 0. Values above 100% mean the customers still buying are spending more than the cohort did at acquisition; the colour scale caps at 150%.",
                badge="Can exceed 100%",
                badge_class="teal",
                eyebrow_class="teal",
            ),
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            cohort_heatmap(retention, "revenue"),
            width="stretch",
            theme=None,
            config=PLOTLY_CONFIG,
            key="chart_heat_revenue",
        )
        st.markdown(
            '<div class="card-footer-note">Hover any cell for monthly revenue and the month-0 revenue baseline. High values in small cohorts often come from a handful of wholesale orders.</div>',
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# 2. Retention curves
# ---------------------------------------------------------------------------
with tab_curves:
    with st.container(border=True):
        head_col, metric_col = st.columns([2.4, 1], vertical_alignment="top")
        with head_col:
            st.markdown(
                card_header(
                    "Cohort comparison",
                    "Retention curves at the same age",
                    "Overlay selected cohorts against the cohort-size-weighted average. The dotted vertical line marks month 2, the focus of the written insights.",
                    badge=f"M0–M{max_age}",
                ),
                unsafe_allow_html=True,
            )
        with metric_col:
            metric_choice = st.segmented_control(
                "Retention metric",
                options=METRIC_OPTIONS,
                default="Customer retention",
                key="curve_metric",
                required=True,
                label_visibility="collapsed",
                width="stretch",
            )

        curve_labels = [
            f"{cohort_label(cohort)} ({int(size):,})"
            for cohort, size in retention.cohort_sizes.items()
        ]
        label_to_cohort = dict(zip(curve_labels, retention.cohort_sizes.index))
        default_cohorts = (
            retention.cohort_sizes.sort_values(ascending=False).head(3).index.tolist()
        )
        default_labels = [
            label for label in curve_labels if label_to_cohort[label] in default_cohorts
        ]

        selected_curve_labels = st.multiselect(
            "Cohorts to compare",
            options=curve_labels,
            default=default_labels,
            key=f"curve_cohorts_{filter_sig}",
            placeholder="Choose one or more cohorts",
            help="Defaults to the three largest cohorts in the current view. The weighted average line is always shown.",
        )
        selected_curve_cohorts = [
            label_to_cohort[label] for label in selected_curve_labels if label in label_to_cohort
        ]
        metric = "customer" if metric_choice != "Revenue retention" else "revenue"
        st.plotly_chart(
            retention_curve_chart(retention, selected_curve_cohorts, metric=metric),
            width="stretch",
            theme=None,
            config=PLOTLY_CONFIG,
            key="chart_retention_curves",
        )
        st.markdown(
            '<div class="card-footer-note">The weighted average changes with each month’s eligible cohorts, so it reflects the cohorts old enough to be observed at that age. Lines stop at each cohort’s latest observed month.</div>',
            unsafe_allow_html=True,
        )

    if max_age < 2:
        st.markdown(
            '<div class="callout neutral">This view does not yet include a full month-2 window. Widen the date range to compare month-2 retention across cohorts.</div>',
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# 3. Cohort LTV
# ---------------------------------------------------------------------------
with tab_ltv:
    with st.container(border=True):
        head_col, slider_col = st.columns([2.25, 1], vertical_alignment="center")
        with head_col:
            if max_age >= 2:
                horizon_desc = (
                    f"Newer cohorts have had less time to spend, so the headline comparison uses cumulative revenue per customer up to month {horizon} and only includes cohorts old enough to reach that age."
                )
            elif max_age == 1:
                horizon_desc = (
                    "Only two calendar months are in the current view, so every cohort is compared at month 1 — the only same-age horizon that applies to all of them. Widen the date range to unlock later horizons."
                )
            else:
                horizon_desc = (
                    "Only one calendar month is in the current view, so the same-age comparison is limited to month 0 — acquisition-month revenue per customer. Widen the date range to unlock later horizons."
                )
            st.markdown(
                card_header(
                    "Fair comparison",
                    "Compare cohorts at the same age",
                    horizon_desc,
                    badge=f"{plural(ltv_result.eligible_cohorts, 'eligible cohort')}",
                    badge_class="teal",
                    eyebrow_class="teal",
                ),
                unsafe_allow_html=True,
            )
        with slider_col:
            if max_age >= 2:
                st.slider(
                    "LTV comparison age (months since first purchase)",
                    min_value=1,
                    max_value=max_age,
                    value=default_horizon,
                    step=1,
                    key=horizon_key,
                    help="Choose the common age at which cohorts are compared. Only cohorts observed for at least this many months are eligible.",
                )
            elif max_age == 1:
                st.markdown(
                    '<div class="callout neutral" style="margin:0;">Comparison fixed at month 1 for this two-month view.</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div class="callout neutral" style="margin:0;">Comparison fixed at month 0 for this single-month view.</div>',
                    unsafe_allow_html=True,
                )

    if ltv_result.best is not None and ltv_result.worst is not None:
        best = ltv_result.best
        worst = ltv_result.worst
        ltv_cards = [
            {
                "label": f"Best cohort · M{horizon}",
                "value": fmt_money(best["ltv_at_horizon"]),
                "colour": "teal",
                "sub": (
                    f"{cohort_label(best['cohort_month'])} · {int(best['customers']):,} customers<br>"
                    f"AOV {fmt_money(best['aov'])} · {best['purchase_frequency']:.1f} orders/customer"
                ),
            },
            {
                "label": f"Lowest cohort · M{horizon}",
                "value": fmt_money(worst["ltv_at_horizon"]),
                "colour": "rose",
                "sub": (
                    f"{cohort_label(worst['cohort_month'])} · {int(worst['customers']):,} customers<br>"
                    f"AOV {fmt_money(worst['aov'])} · {worst['purchase_frequency']:.1f} orders/customer"
                ),
            },
            {
                "label": f"Cohort median · M{horizon}",
                "value": fmt_money(ltv_result.median_ltv_at_horizon),
                "colour": "",
                "sub": f"Across {plural(ltv_result.eligible_cohorts, 'cohort')} with M{horizon} history",
            },
            {
                "label": "Historical LTV",
                "value": fmt_money(historical_ltv),
                "colour": "",
                "sub": "All observed revenue ÷ customers; newer cohorts are still immature",
            },
        ]
        st.markdown(mini_kpi_cards_html(ltv_cards), unsafe_allow_html=True)

    eligible_table = ltv_result.table.loc[ltv_result.table["ltv_at_horizon"].notna()].copy()
    eligible_labels = [
        f"{cohort_label(row.cohort_month)} ({int(row.customers):,})"
        for row in eligible_table.itertuples()
    ]
    label_to_cohort_ltv = {
        f"{cohort_label(row.cohort_month)} ({int(row.customers):,})": row.cohort_month
        for row in eligible_table.itertuples()
    }
    if not eligible_table.empty:
        default_names: list[str] = []
        if ltv_result.best is not None:
            default_names.append(
                f"{cohort_label(ltv_result.best['cohort_month'])} ({int(ltv_result.best['customers']):,})"
            )
        if ltv_result.worst is not None:
            default_names.append(
                f"{cohort_label(ltv_result.worst['cohort_month'])} ({int(ltv_result.worst['customers']):,})"
            )
        for cohort in (
            eligible_table.sort_values("customers", ascending=False)["cohort_month"].head(2).tolist()
        ):
            size = int(eligible_table.loc[eligible_table["cohort_month"] == cohort, "customers"].iloc[0])
            default_names.append(f"{cohort_label(cohort)} ({size:,})")
        default_ltv_labels = [name for name in eligible_labels if name in set(default_names)]

        with st.container(border=True):
            st.markdown(
                card_header(
                    "LTV trajectory",
                    "Cumulative revenue per customer by cohort age",
                    "Each coloured line is one cohort; the dashed line is the cohort-size-weighted average across all cohorts observed at each age. The dotted line marks the selected comparison age.",
                    badge=f"Comparison age · M{horizon}",
                    eyebrow_class="teal",
                ),
                unsafe_allow_html=True,
            )
            selected_ltv_labels = st.multiselect(
                "Cohorts to plot",
                options=eligible_labels,
                default=default_ltv_labels,
                key=f"ltv_cohorts_{filter_sig}_{horizon}",
                placeholder="Choose eligible cohorts",
                help="Only cohorts that have reached the selected comparison age are listed here.",
            )
            selected_ltv_cohorts = [
                label_to_cohort_ltv[name] for name in selected_ltv_labels if name in label_to_cohort_ltv
            ]
            st.plotly_chart(
                ltv_trajectory_chart(
                    ltv_curves,
                    overall_ltv,
                    selected_ltv_cohorts,
                    horizon=horizon,
                ),
                width="stretch",
                theme=None,
                config=PLOTLY_CONFIG,
                key="chart_ltv_trajectory",
            )
            st.markdown(
                '<div class="card-footer-note">Revenue is cumulative and historical. LTV at month 0 is acquisition-month order value per customer; later months add repeat spend.</div>',
                unsafe_allow_html=True,
            )

    with st.container(border=True):
        st.markdown(
            card_header(
                "Cohort LTV table",
                "Every cohort, side by side",
                "Historical LTV uses all observed months and therefore favours older cohorts. Use the same-age LTV column to compare cohorts fairly; “—” means the cohort has not yet reached the comparison age.",
                badge=f"{plural(len(ltv_result.table), 'cohort')}",
            ),
            unsafe_allow_html=True,
        )
        display_table = pd.DataFrame(
            {
                "Cohort": [cohort_label(c) for c in ltv_result.table["cohort_month"]],
                "Customers": ltv_result.table["customers"].astype(int),
                "Orders": ltv_result.table["orders"].astype(int),
                "Revenue": ltv_result.table["total_revenue"],
                "AOV": ltv_result.table["aov"],
                "Orders/cust.": ltv_result.table["purchase_frequency"],
                "Historical LTV": ltv_result.table["historical_ltv"],
                "Repeat rate": ltv_result.table["repeat_rate"] * 100.0,
                "M1 retention": [fmt_pct(value) for value in ltv_result.table["m1_retention"]],
                "M2 retention": [fmt_pct(value) for value in ltv_result.table["m2_retention"]],
                f"LTV @ M{horizon}": [
                    fmt_money(value) if pd.notna(value) else "—"
                    for value in ltv_result.table["ltv_at_horizon"]
                ],
                "Months": ltv_result.table["observed_months"].astype(int),
            }
        )
        st.dataframe(
            display_table,
            hide_index=True,
            width="stretch",
            height=min(960, 46 + 35 * len(display_table)),
            row_height=34,
            column_config={
                "Cohort": st.column_config.TextColumn("Cohort", width=82),
                "Customers": st.column_config.NumberColumn("Customers", format="%,d", width=80),
                "Orders": st.column_config.NumberColumn("Orders", format="%,d", width=70),
                "Revenue": st.column_config.NumberColumn("Revenue", format="£%,.0f", width=94),
                "AOV": st.column_config.NumberColumn("AOV", format="£%,.0f", width=70),
                "Orders/cust.": st.column_config.NumberColumn("Orders/cust.", format="%.1f", width=86),
                "Historical LTV": st.column_config.NumberColumn("Historical LTV", format="£%,.0f", width=100),
                "Repeat rate": st.column_config.NumberColumn("Repeat rate", format="%.1f%%", width=80),
                "M1 retention": st.column_config.TextColumn("M1 retention", width=82),
                "M2 retention": st.column_config.TextColumn("M2 retention", width=82),
                f"LTV @ M{horizon}": st.column_config.TextColumn(f"LTV @ M{horizon}", width=88),
                "Months": st.column_config.NumberColumn("Months", format="%d", width=64),
            },
            key=f"table_ltv_{filter_sig}_{horizon}",
        )
        st.markdown(
            '<div class="card-footer-note">Repeat rate = share of cohort customers with 2+ orders at any point in the observation window. “—” marks M1 retention, M2 retention or same-age LTV when a cohort has not reached that age yet; Months is the number of months from first purchase to the latest month in view.</div>',
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# 4. Segments
# ---------------------------------------------------------------------------
with tab_segments:
    segment_view = st.segmented_control(
        "Segment view",
        options=SEGMENT_OPTIONS,
        default="By country",
        key="segment_view",
        required=True,
        label_visibility="collapsed",
    )
    if segment_view is None:
        segment_view = "By country"

    if segment_view == "By country":
        metric_map = {
            "M2 retention": ("m2_retention", "M2 retention", "pct"),
            f"LTV @ M{horizon}": ("ltv_at_horizon", f"LTV @ M{horizon}", "money"),
            "M1 retention": ("m1_retention", "M1 retention", "pct"),
            "Repeat rate": ("repeat_rate", "Repeat rate", "pct"),
        }
        market_metric = st.segmented_control(
            "Market metric",
            options=list(metric_map.keys()),
            default="M2 retention",
            key=f"market_metric_{horizon}",
            required=True,
            label_visibility="collapsed",
        )
        if market_metric is None or market_metric not in metric_map:
            market_metric = "M2 retention"
        metric_column, metric_label, metric_type = metric_map[market_metric]

        with st.container(border=True):
            st.markdown(
                card_header(
                    "Market comparison",
                    "Where do cohorts retain best?",
                    "Top 10 markets by revenue with at least 10 customers in the current view. Cohorts are rebuilt inside each market, so every market is compared on its own first-purchase cohorts and the current date window.",
                    badge=f"{plural(len(market_summary), 'market')} in view",
                    eyebrow_class="teal",
                ),
                unsafe_allow_html=True,
            )
            st.plotly_chart(
                market_bar_chart(
                    market_summary,
                    column=metric_column,
                    metric_label=metric_label,
                    value_type=metric_type,
                    top_n=10,
                    min_customers=10,
                ),
                width="stretch",
                theme=None,
                config=PLOTLY_CONFIG,
                key="chart_market_bars",
            )
            st.markdown(
                '<div class="card-footer-note">Bar labels include the market’s customer count. Markets with fewer than 10 customers are excluded from this chart but remain in the table below; small-sample rates can swing sharply.</div>',
                unsafe_allow_html=True,
            )

        with st.container(border=True):
            st.markdown(
                card_header(
                    "Market cohorts",
                    "All markets in the current view",
                    "Metrics use orders in the selected date range and markets. M1 and M2 retention are cohort-size-weighted across each market’s cohorts old enough to be observed; same-age LTV uses the current comparison age.",
                    badge=f"LTV horizon · M{horizon}",
                ),
                unsafe_allow_html=True,
            )
            market_table = pd.DataFrame(
                {
                    "Market": market_summary["country"],
                    "Customers": market_summary["customers"].astype(int),
                    "Orders": market_summary["orders"].astype(int),
                    "Revenue": market_summary["revenue"],
                    "Rev. share": market_summary["revenue_share"] * 100.0,
                    "AOV": market_summary["aov"],
                    "Orders/cust.": market_summary["purchase_frequency"],
                    "Historical LTV": market_summary["historical_ltv"],
                    "Repeat rate": [fmt_pct(value) for value in market_summary["repeat_rate"]],
                    "M1 retention": [fmt_pct(value) for value in market_summary["m1_retention"]],
                    "M2 retention": [fmt_pct(value) for value in market_summary["m2_retention"]],
                    f"LTV @ M{horizon}": [
                        fmt_money(value) if pd.notna(value) else "—"
                        for value in market_summary["ltv_at_horizon"]
                    ],
                }
            )
            st.dataframe(
                market_table,
                hide_index=True,
                width="stretch",
                height=min(640, 46 + 35 * len(market_table)),
                row_height=34,
                column_config={
                    "Market": st.column_config.TextColumn("Market", width=110),
                    "Customers": st.column_config.NumberColumn("Customers", format="%,d", width=78),
                    "Orders": st.column_config.NumberColumn("Orders", format="%,d", width=68),
                    "Revenue": st.column_config.NumberColumn("Revenue", format="£%,.0f", width=90),
                    "Rev. share": st.column_config.NumberColumn("Rev. share", format="%.1f%%", width=80),
                    "AOV": st.column_config.NumberColumn("AOV", format="£%,.0f", width=66),
                    "Orders/cust.": st.column_config.NumberColumn("Orders/cust.", format="%.1f", width=86),
                    "Historical LTV": st.column_config.NumberColumn("Historical LTV", format="£%,.0f", width=100),
                    "Repeat rate": st.column_config.TextColumn("Repeat rate", width=78),
                    "M1 retention": st.column_config.TextColumn("M1 retention", width=82),
                    "M2 retention": st.column_config.TextColumn("M2 retention", width=82),
                    f"LTV @ M{horizon}": st.column_config.TextColumn(f"LTV @ M{horizon}", width=86),
                },
                key=f"table_markets_{filter_sig}_{horizon}",
            )
            small_markets = int((market_summary["customers"] < 30).sum())
            if small_markets:
                eire_note = ""
                if "EIRE" in set(market_summary["country"]):
                    eire_customers = int(
                        market_summary.loc[market_summary["country"] == "EIRE", "customers"].iloc[0]
                    )
                    eire_note = (
                        f" EIRE, for example, has {eire_customers:,} customers but large wholesale orders."
                    )
                st.markdown(
                    f'<div class="callout neutral"><b>Small samples:</b> {small_markets} of {len(market_summary)} markets have fewer than 30 customers. Their rates and LTVs are directional; small cohorts can swing sharply.{eire_note}</div>',
                    unsafe_allow_html=True,
                )

    else:
        nr_summary = new_returning.summary
        nr_monthly = new_returning.monthly
        st.markdown(
            mini_kpi_cards_html(
                [
                    {
                        "label": "New-customer M1 retention",
                        "value": fmt_pct(nr_summary["new_m1_retention"]),
                        "colour": "amber",
                        "sub": "First-time buyers who purchase again the next month",
                    },
                    {
                        "label": "Returning next-month retention",
                        "value": fmt_pct(nr_summary["returning_next_month_retention"]),
                        "colour": "teal",
                        "sub": "Active returning customers who buy again the next month",
                    },
                    {
                        "label": "Returning revenue share",
                        "value": fmt_pct(nr_summary["returning_revenue_share"]),
                        "colour": "",
                        "sub": "Share of revenue from repeat purchases in the window",
                    },
                    {
                        "label": "Returning customer share",
                        "value": fmt_pct(nr_summary["returning_customer_share"]),
                        "colour": "",
                        "sub": "Share of active customer-months from returning customers",
                    },
                ]
            ),
            unsafe_allow_html=True,
        )

        left_col, right_col = st.columns(2)
        with left_col:
            with st.container(border=True):
                st.markdown(
                    card_header(
                        "Retention · new vs returning",
                        "Next-month retention",
                        "New customers are measured from their first purchase month; returning customers are active buyers whose first purchase was earlier in the window.",
                        badge="Next-month rate",
                        eyebrow_class="amber",
                    ),
                    unsafe_allow_html=True,
                )
                st.plotly_chart(
                    new_returning_retention_chart(nr_monthly),
                    width="stretch",
                    theme=None,
                    config=PLOTLY_CONFIG,
                    key="chart_new_returning_retention",
                )
        with right_col:
            with st.container(border=True):
                st.markdown(
                    card_header(
                        "Revenue mix · new vs returning",
                        "Who is driving monthly revenue?",
                        "Share of each month’s cleaned revenue coming from customers on their first purchase month versus customers who bought earlier in the window.",
                        badge="100% stacked",
                        eyebrow_class="teal",
                    ),
                    unsafe_allow_html=True,
                )
                st.plotly_chart(
                    new_returning_revenue_chart(nr_monthly),
                    width="stretch",
                    theme=None,
                    config=PLOTLY_CONFIG,
                    key="chart_new_returning_revenue",
                )

        st.markdown(
            '<div class="callout info"><b>How to read it:</b> a new customer is in month 0 of their cohort; a returning customer first purchased in an earlier calendar month inside the current filters. The new-customer line is therefore classic M1 retention, while the returning line tracks the next-month repeat rate of the active returning base. Both are measured on the same monthly calendar.</div>',
            unsafe_allow_html=True,
        )
        if nr_summary["months_observed"] < 2:
            st.markdown(
                '<div class="callout neutral">Select a date range spanning at least two months to compare next-month retention.</div>',
                unsafe_allow_html=True,
            )

# ---------------------------------------------------------------------------
# 5. Insights & data
# ---------------------------------------------------------------------------
with tab_data:
    st.markdown(
        """
        <div style="margin: 2px 0 13px 2px;">
          <div class="card-eyebrow">Business insights</div>
          <div class="card-title" style="font-size:1.38rem;">Three moves to lift month-2 retention</div>
          <p class="card-desc" style="max-width: 860px;">Written from the full cleaned Online Retail II dataset (Dec 2009 – Dec 2011). Treat them as testable hypotheses: each action pairs with a holdout-based measurement plan.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(insights_html(), unsafe_allow_html=True)

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
    audit_col, def_col = st.columns([1, 1])
    with audit_col:
        with st.container(border=True):
            st.markdown(
                card_header(
                    "Data quality",
                    "Cleaning audit",
                    "Every removed row is counted. Outputs are the exact inputs behind the current dashboard.",
                    badge="UCI Online Retail II",
                ),
                unsafe_allow_html=True,
            )
            st.markdown(cleaning_table_html(report), unsafe_allow_html=True)
            st.markdown(
                '<div class="card-footer-note">Two yearly workbooks overlap for 1–9 Dec 2010; exact-row de-duplication removes those repeats. Negative-quantity lines were already captured by the cancelled-invoice and missing-customer steps. Cancellations are dropped rather than netted, so original orders whose returns were removed remain in revenue.</div>',
                unsafe_allow_html=True,
            )
    with def_col:
        with st.container(border=True):
            st.markdown(
                card_header(
                    "Methodology",
                    "Definitions used throughout",
                    "These choices keep cohort comparisons consistent and explainable.",
                    badge="Read me",
                    eyebrow_class="teal",
                ),
                unsafe_allow_html=True,
            )
            st.markdown(
                """
                <ul class="definition-list">
                  <li><b>Active customer:</b> a customer with at least one cleaned invoice in a calendar month.</li>
                  <li><b>Month 0:</b> the customer’s first purchase month inside the current filters — the cohort month.</li>
                  <li><b>Customer retention:</b> active customers from a cohort in month <i>m</i> ÷ cohort size.</li>
                  <li><b>Revenue retention:</b> cohort revenue in month <i>m</i> ÷ cohort revenue in month 0. It can exceed 100%.</li>
                  <li><b>LTV:</b> historical cumulative revenue per customer, not a prediction. Same-age LTV compares cohorts only once they have reached the selected month.</li>
                  <li><b>Filters:</b> date range and markets are applied before cohort assignment, so cohorts are rebuilt from the first purchase inside the filtered view.</li>
                  <li><b>New vs returning:</b> new customers first purchased in a month inside the window; returning customers first purchased in an earlier month.</li>
                </ul>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown(
            card_header(
                "Exports",
                "Take the analysis with you",
                "Downloads reflect the current date range, market selection and LTV comparison age. All files are UTF-8 CSV so they open cleanly in Excel, Sheets or Python.",
                badge=window_label,
                badge_class="teal",
                eyebrow_class="teal",
            ),
            unsafe_allow_html=True,
        )
        dl1, dl2, dl3 = st.columns(3)
        with dl1:
            st.download_button(
                "Cohort LTV table",
                data=csv_bytes(ltv_export),
                file_name=f"cohort_ltv_{file_slug}.csv",
                mime="text/csv",
                type="primary",
                width="stretch",
                key="dl_ltv_main",
                help="One row per cohort with AOV, purchase frequency, retention and same-age LTV.",
            )
        with dl2:
            st.download_button(
                "Retention matrices (long)",
                data=csv_bytes(retention_export),
                file_name=f"retention_matrices_{file_slug}.csv",
                mime="text/csv",
                width="stretch",
                key="dl_retention_main",
                help="Customer and revenue retention by cohort and month in tidy long format.",
            )
        with dl3:
            st.download_button(
                "Filtered cleaned orders",
                data=csv_bytes(orders_export),
                file_name=f"cleaned_orders_{file_slug}.csv",
                mime="text/csv",
                width="stretch",
                key="dl_orders_main",
                help="Order-level cleaned data behind the current filters.",
            )
        st.markdown(
            '<div class="card-footer-note">The cohort table includes the current comparison age as <b>horizon_months</b>; empty LTV-at-horizon cells mean the cohort has not yet reached that age.</div>',
            unsafe_allow_html=True,
        )

st.markdown(
    '<div class="footer-note">Built with Python, pandas, Plotly and Streamlit · Data: UCI Online Retail II (cleaned) · Historical cohort LTV, not a predictive CLV model.</div>',
    unsafe_allow_html=True,
)
