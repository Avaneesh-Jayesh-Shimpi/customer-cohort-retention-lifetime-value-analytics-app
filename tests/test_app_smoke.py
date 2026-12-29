"""Headless Streamlit AppTest smoke tests for the dashboard."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app.py"


def new_app() -> AppTest:
    at = AppTest.from_file(str(APP_PATH), default_timeout=120)
    at.run()
    assert not at.exception
    return at


def markdown_text(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def set_dates(at: AppTest, start: date, end: date) -> None:
    at.date_input(key="start_date").set_value(start)
    at.date_input(key="end_date").set_value(end)
    at.run()
    assert not at.exception


def test_sidebar_expand_control_stays_available_when_collapsed():
    """The Streamlit toolbar hosts the expand-sidebar button; keep it mounted."""
    css = (ROOT / "assets" / "styles.css").read_text(encoding="utf-8")
    compact = re.sub(r"\s+", " ", css)
    toolbar_rule = re.search(r'\[data-testid="stToolbar"\]\s*\{([^}]*)\}', compact)
    assert toolbar_rule is None or "display: none" not in toolbar_rule.group(1)
    assert '[data-testid="stExpandSidebarButton"]' in css


# ---------------------------------------------------------------------------
# Default full-data view
# ---------------------------------------------------------------------------
def test_default_view_renders_headline_and_insights():
    at = new_app()
    text = markdown_text(at)

    assert "Cohort retention &amp; lifetime value" in text
    for value in ("23.3%", "23.1%", "72.4%", "£2,956", "£470", "6.3×"):
        assert value in text
    assert "25</b> monthly cohorts" in text
    assert "M0–M24" in text
    assert [tab.label for tab in at.tabs] == [
        "Retention heatmaps",
        "Retention curves",
        "Cohort LTV",
        "Segments",
        "Insights & data",
    ]
    assert [(s.key, s.value) for s in at.slider] == [("horizon_0e0f4abb", 12)]

    # Written insights are rendered on the final tab.
    for phrase in (
        "Engineer a second order inside month 0",
        "Treat Q4 cohorts with a January activation sprint",
        "Match onboarding to first-basket value",
    ):
        assert phrase in text


def test_default_tables_have_all_cohorts_markets_and_blank_handling():
    at = new_app()
    assert len(at.dataframe) == 2
    ltv, markets = at.dataframe[0].value, at.dataframe[1].value

    assert ltv.shape == (25, 12)
    assert markets.shape == (41, 12)
    assert "LTV @ M12" in ltv.columns

    # Only cohorts observed through month 12 get a same-age LTV value.
    assert int((ltv["LTV @ M12"] != "—").sum()) == 13
    assert ltv.loc[0, "Cohort"] == "Dec 2009"
    assert ltv.loc[0, "LTV @ M12"] == "£5,317"
    assert ltv.loc[12, "Cohort"] == "Dec 2010"
    assert ltv.loc[12, "LTV @ M12"] == "£824"

    # Latest cohorts show an em dash instead of "None" for unreached ages.
    assert ltv.loc[23, "M2 retention"] == "—"
    assert ltv.loc[24, "M1 retention"] == "—" and ltv.loc[24, "M2 retention"] == "—"
    assert not ltv.astype(str).apply(lambda col: col.str.contains("None")).any().any()
    assert not markets.astype(str).apply(lambda col: col.str.contains("None")).any().any()
    assert markets.loc[0, "Market"] == "United Kingdom"
    assert markets.loc[0, "M2 retention"] == "23.2%"
    eire = markets.loc[markets["Market"] == "EIRE"].iloc[0]
    assert (eire["Customers"], eire["Orders"]) == (5, 567)
    assert "37 of 41 markets have fewer than 30 customers" in markdown_text(at)


# ---------------------------------------------------------------------------
# Edge views: shorter windows fix the LTV horizon
# ---------------------------------------------------------------------------
def test_two_month_window_fixes_comparison_at_month_one():
    at = new_app()
    set_dates(at, date(2011, 11, 1), date(2011, 12, 9))
    text = markdown_text(at)

    assert not at.slider
    assert "Nov 2011 – Dec 2011" in text
    assert "2</b> monthly cohorts" in text
    assert "Comparison fixed at month 1 for this two-month view." in text
    assert "LTV @ M1" in at.dataframe[0].value.columns
    assert "LTV @ M1" in at.dataframe[1].value.columns


def test_single_month_window_fixes_comparison_at_month_zero():
    at = new_app()
    set_dates(at, date(2011, 12, 1), date(2011, 12, 9))
    text = markdown_text(at)

    assert not at.slider
    assert "Dec 2011" in text
    assert "1</b> monthly cohort" in text
    assert "Comparison fixed at month 0 for this single-month view." in text
    assert "LTV @ M0" in at.dataframe[0].value.columns
    assert "Needs one month of cohort history" in text
    assert "Needs two months of cohort history" in text


def test_horizon_slider_changes_same_age_column():
    at = new_app()
    at.slider[0].set_value(2)
    at.run()
    assert not at.exception
    assert "LTV @ M2" in at.dataframe[0].value.columns
    assert "LTV @ M2" in at.dataframe[1].value.columns
    assert "23.3%" in markdown_text(at)


# ---------------------------------------------------------------------------
# Filtering, resets and validation
# ---------------------------------------------------------------------------
def test_market_filter_and_reset_restore_the_full_view():
    at = new_app()
    at.multiselect(key="country_filter").set_value(["Germany"])
    at.run()
    assert not at.exception
    text = markdown_text(at)
    assert "Germany" in text
    assert "107" in text
    assert len(at.dataframe[1].value) == 1
    assert at.dataframe[1].value.iloc[0]["Market"] == "Germany"
    assert at.dataframe[1].value.iloc[0]["M2 retention"] == "35.3%"

    at.button(key="reset_filters").click()
    at.run()
    assert not at.exception
    assert at.multiselect(key="country_filter").value == []
    assert at.date_input(key="start_date").value == date(2009, 12, 1)
    assert at.date_input(key="end_date").value == date(2011, 12, 9)
    assert len(at.dataframe[1].value) == 41
    assert "All 41 markets" in markdown_text(at)


def test_inverted_dates_are_reported_without_crashing():
    at = new_app()
    set_dates(at, date(2011, 12, 9), date(2011, 11, 1))
    assert any("Start date must be on or before end date." in e.value for e in at.error)
    # The sidebar stays available so the user can correct the dates.
    assert at.date_input(key="start_date").value == date(2011, 12, 9)
    assert at.button(key="reset_filters")


def test_empty_date_window_is_reported_without_crashing():
    at = new_app()
    set_dates(at, date(2009, 12, 25), date(2009, 12, 25))
    assert any("No orders match the selected filters." in e.value for e in at.error)
    assert at.date_input(key="start_date").value == date(2009, 12, 25)
    assert at.button(key="reset_filters")
