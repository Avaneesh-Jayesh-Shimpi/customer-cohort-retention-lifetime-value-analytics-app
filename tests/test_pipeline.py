"""Unit tests for the cohort retention and LTV analytics pipeline."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from src.cleaning import build_invoice_dataset, clean_transactions
from src.cohorts import assign_cohorts, filter_invoices
from src.exceptions import DataValidationError, EmptyDataError
from src.ltv import cohort_ltv_curves, cohort_ltv_table, overall_ltv_curve
from src.retention import (
    build_retention_matrices,
    overall_retention_curve,
    retention_long_table,
    weighted_retention_at_age,
)
from src.segments import country_retention_summary, new_vs_returning_monthly


def raw_row(
    invoice,
    stock_code,
    quantity,
    invoice_date,
    price,
    customer_id,
    country="United Kingdom",
    description="Item",
):
    return {
        "Invoice": invoice,
        "StockCode": stock_code,
        "Description": description,
        "Quantity": quantity,
        "InvoiceDate": invoice_date,
        "Price": price,
        "Customer ID": customer_id,
        "Country": country,
    }


def sample_invoices() -> pd.DataFrame:
    """Five customers across four acquisition cohorts (Jan-Apr 2023)."""
    rows = [
        # Cohort Jan: A, B
        ("1001", 1, "United Kingdom", "2023-01-05", 100.0),
        ("1002", 1, "United Kingdom", "2023-01-20", 50.0),
        ("1003", 1, "United Kingdom", "2023-02-10", 60.0),
        ("1004", 1, "United Kingdom", "2023-04-01", 40.0),
        ("1005", 2, "United Kingdom", "2023-01-10", 200.0),
        ("1006", 2, "United Kingdom", "2023-03-05", 300.0),
        # Cohort Feb: C (Germany)
        ("1007", 3, "Germany", "2023-02-15", 150.0),
        ("1008", 3, "Germany", "2023-03-15", 70.0),
        ("1009", 3, "Germany", "2023-04-10", 30.0),
        # Cohort Mar: D (Germany)
        ("1010", 4, "Germany", "2023-03-20", 50.0),
        # Cohort Apr: E (France)
        ("1011", 5, "France", "2023-04-05", 80.0),
    ]
    return pd.DataFrame(
        rows, columns=["invoice", "customer_id", "country", "invoice_date", "revenue"]
    ).assign(invoice_date=lambda df: pd.to_datetime(df["invoice_date"]))


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------
def test_clean_transactions_applies_all_rules():
    valid = raw_row(1001, "A1", 2, "2023-01-15 10:00:00", 5.0, 1.0)
    raw = pd.DataFrame(
        [
            valid,
            raw_row(1001, "A2", 1, "2023-01-15 10:00:00", 10.0, 1.0),  # second line
            valid,  # exact duplicate
            raw_row("C1002", "A1", 2, "2023-01-16", 5.0, 1.0),  # cancelled
            raw_row(1003, "A1", -1, "2023-01-17", 5.0, 1.0),  # negative quantity
            raw_row(1004, "A1", 1, "2023-01-18", 5.0, None),  # missing customer
            raw_row(1005, "A1", 1, "2023-01-19", 0.0, 1.0),  # free / zero price
            raw_row(1006, "A1", 1, "not-a-date", 5.0, 1.0),  # invalid date
            raw_row(1007, "A1", 1, "2023-02-01", 7.5, 2.0),  # valid
        ]
    )

    clean, counts = clean_transactions(raw)

    assert counts["duplicates_removed"] == 1
    assert counts["invalid_rows_removed"] == 1
    assert counts["cancelled_invoices_removed"] == 1
    assert counts["missing_customer_ids_removed"] == 1
    assert counts["nonpositive_quantity_removed"] == 1
    assert counts["nonpositive_price_removed"] == 1
    assert len(clean) == 3
    assert set(clean["invoice"]) == {"1001", "1007"}
    assert clean["revenue"].sum() == pytest.approx(27.5)
    assert clean["customer_id"].dtype == "int64"
    assert str(clean["invoice_date"].dtype).startswith("datetime64")


def test_clean_transactions_handles_numeric_invoice_and_customer_strings():
    raw = pd.DataFrame(
        [
            raw_row(536365, "85123A", 6, "2010-12-01 08:26:00", 2.55, "17850.0"),
        ]
    )
    clean, counts = clean_transactions(raw)
    assert len(clean) == 1
    assert clean.loc[0, "invoice"] == "536365"
    assert clean.loc[0, "customer_id"] == 17850
    assert sum(counts.values()) == 0


def test_build_invoice_dataset_aggregates_lines_per_order():
    raw = pd.DataFrame(
        [
            raw_row(1001, "A1", 2, "2023-01-15 10:00:00", 5.0, 1.0),
            raw_row(1001, "A2", 1, "2023-01-15 10:00:00", 10.0, 1.0),
            raw_row(1002, "A1", 3, "2023-02-01 11:00:00", 2.0, 2.0),
        ]
    )
    clean, _ = clean_transactions(raw)
    orders = build_invoice_dataset(clean)

    assert len(orders) == 2
    first = orders.loc[orders["invoice"] == "1001"].iloc[0]
    assert first["revenue"] == pytest.approx(20.0)
    assert first["units"] == 3
    assert first["lines"] == 2
    assert first["invoice_date"] == pd.Timestamp("2023-01-15")


def test_clean_transactions_rejects_empty_input():
    with pytest.raises(EmptyDataError):
        clean_transactions(pd.DataFrame())


# ---------------------------------------------------------------------------
# Cohorts and retention
# ---------------------------------------------------------------------------
def test_assign_cohorts_and_month_index():
    orders = assign_cohorts(sample_invoices())
    a = orders.loc[orders["customer_id"] == 1]
    assert a["cohort_month"].nunique() == 1
    assert a["cohort_month"].iloc[0] == pd.Timestamp("2023-01-01")
    assert a["month_index"].tolist() == [0, 0, 1, 3]
    assert orders["month_index"].min() == 0


def test_retention_matrices_customer_and_revenue():
    cohorts = assign_cohorts(sample_invoices())
    result = build_retention_matrices(cohorts)

    assert result.max_age == 3
    assert list(result.cohort_sizes.index.strftime("%Y-%m")) == [
        "2023-01",
        "2023-02",
        "2023-03",
        "2023-04",
    ]
    assert result.cohort_sizes.tolist() == [2, 1, 1, 1]

    jan = pd.Timestamp("2023-01-01")
    feb = pd.Timestamp("2023-02-01")
    mar = pd.Timestamp("2023-03-01")
    apr = pd.Timestamp("2023-04-01")

    # Customer retention
    assert result.customer_retention.loc[jan, 0] == pytest.approx(1.0)
    assert result.customer_retention.loc[jan, 1] == pytest.approx(0.5)
    assert result.customer_retention.loc[jan, 2] == pytest.approx(0.5)
    assert result.customer_retention.loc[jan, 3] == pytest.approx(0.5)
    assert result.customer_retention.loc[feb, 1] == pytest.approx(1.0)
    assert result.customer_retention.loc[feb, 2] == pytest.approx(1.0)
    assert math.isnan(result.customer_retention.loc[feb, 0 + 3])
    # Cohort Mar has an observed but empty month 1 -> 0%, not NaN
    assert result.customer_retention.loc[mar, 1] == pytest.approx(0.0)
    assert math.isnan(result.customer_retention.loc[mar, 2])
    assert math.isnan(result.customer_retention.loc[apr, 1])

    # Revenue retention
    assert result.revenue.loc[jan, 0] == pytest.approx(350.0)
    assert result.revenue_retention.loc[jan, 1] == pytest.approx(60.0 / 350.0)
    assert result.revenue_retention.loc[jan, 2] == pytest.approx(300.0 / 350.0)
    assert result.revenue_retention.loc[feb, 1] == pytest.approx(70.0 / 150.0)
    assert result.revenue_retention.loc[mar, 1] == pytest.approx(0.0)
    assert math.isnan(result.revenue_retention.loc[apr, 1])

    age1 = weighted_retention_at_age(result, 1)
    assert age1["active"] == 2
    assert age1["eligible_customers"] == 4
    assert age1["eligible_cohorts"] == 3
    assert age1["retention"] == pytest.approx(0.5)

    overall_rev = overall_retention_curve(result, "revenue").set_index("month_index")
    assert overall_rev.loc[1, "rate"] == pytest.approx(130.0 / 550.0)
    assert overall_rev.loc[3, "rate"] == pytest.approx(40.0 / 350.0)

    long_customer = retention_long_table(result, "customer")
    assert len(long_customer) == 4 + 3 + 2 + 1
    assert long_customer["retention_pct"].max() == pytest.approx(100.0)


def test_retention_supports_a_revenue_retention_above_100_percent():
    invoices = pd.DataFrame(
        [
            ("1", 1, "UK", "2023-01-01", 100.0),
            ("2", 1, "UK", "2023-02-01", 250.0),
        ],
        columns=["invoice", "customer_id", "country", "invoice_date", "revenue"],
    )
    invoices["invoice_date"] = pd.to_datetime(invoices["invoice_date"])
    result = build_retention_matrices(assign_cohorts(invoices))
    assert result.revenue_retention.iloc[0, 1] == pytest.approx(2.5)
    assert result.customer_retention.iloc[0, 1] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# LTV
# ---------------------------------------------------------------------------
def test_cohort_ltv_table_and_same_age_comparison():
    cohorts = assign_cohorts(sample_invoices())
    ltv = cohort_ltv_table(cohorts, horizon=2)
    table = ltv.table.set_index("cohort_month")

    jan = pd.Timestamp("2023-01-01")
    feb = pd.Timestamp("2023-02-01")
    mar = pd.Timestamp("2023-03-01")
    apr = pd.Timestamp("2023-04-01")

    assert table.loc[jan, "customers"] == 2
    assert table.loc[jan, "orders"] == 6
    assert table.loc[jan, "total_revenue"] == pytest.approx(750.0)
    assert table.loc[jan, "aov"] == pytest.approx(125.0)
    assert table.loc[jan, "purchase_frequency"] == pytest.approx(3.0)
    assert table.loc[jan, "historical_ltv"] == pytest.approx(375.0)
    assert table.loc[jan, "repeat_rate"] == pytest.approx(1.0)
    assert table.loc[jan, "m1_retention"] == pytest.approx(0.5)
    assert table.loc[jan, "m2_retention"] == pytest.approx(0.5)
    assert table.loc[jan, "ltv_at_horizon"] == pytest.approx(355.0)
    assert table.loc[jan, "observed_months"] == 4

    assert table.loc[feb, "ltv_at_horizon"] == pytest.approx(250.0)
    assert table.loc[feb, "m2_retention"] == pytest.approx(1.0)
    # March cohort has not yet reached month 2
    assert math.isnan(table.loc[mar, "m2_retention"])
    assert math.isnan(table.loc[mar, "ltv_at_horizon"])
    assert table.loc[mar, "m1_retention"] == pytest.approx(0.0)
    # April cohort has only month 0
    assert table.loc[apr, "observed_months"] == 1
    assert math.isnan(table.loc[apr, "m1_retention"])

    assert ltv.eligible_cohorts == 2
    assert ltv.best["cohort_month"] == jan
    assert ltv.best["ltv_at_horizon"] == pytest.approx(355.0)
    assert ltv.worst["cohort_month"] == feb
    assert ltv.worst["ltv_at_horizon"] == pytest.approx(250.0)
    assert ltv.median_ltv_at_horizon == pytest.approx((355.0 + 250.0) / 2)


def test_cohort_ltv_curves_and_overall_curve():
    cohorts = assign_cohorts(sample_invoices())
    curves = cohort_ltv_curves(cohorts)
    jan = pd.Timestamp("2023-01-01")

    jan_curve = curves.loc[curves["cohort_month"] == jan].set_index("month_index")[
        "cumulative_ltv"
    ]
    assert jan_curve.loc[0] == pytest.approx(175.0)
    assert jan_curve.loc[1] == pytest.approx(205.0)
    assert jan_curve.loc[2] == pytest.approx(355.0)
    assert jan_curve.loc[3] == pytest.approx(375.0)
    assert len(curves) == 4 + 3 + 2 + 1

    overall = overall_ltv_curve(cohorts).set_index("month_index")
    assert overall.loc[0, "cumulative_ltv"] == pytest.approx(126.0)
    assert overall.loc[1, "cumulative_ltv"] == pytest.approx(170.0)
    assert overall.loc[2, "cumulative_ltv"] == pytest.approx(320.0)
    assert overall.loc[3, "cumulative_ltv"] == pytest.approx(375.0)


def test_ltv_rejects_invalid_horizon():
    cohorts = assign_cohorts(sample_invoices())
    with pytest.raises(DataValidationError):
        cohort_ltv_table(cohorts, horizon=-1)
    with pytest.raises(DataValidationError):
        cohort_ltv_table(cohorts, horizon=1.5)


# ---------------------------------------------------------------------------
# Segments
# ---------------------------------------------------------------------------
def test_country_retention_summary():
    summary = country_retention_summary(sample_invoices(), horizon=2).set_index("country")

    assert summary.loc["Germany", "customers"] == 2
    assert summary.loc["Germany", "orders"] == 4
    assert summary.loc["Germany", "revenue"] == pytest.approx(300.0)
    assert summary.loc["Germany", "aov"] == pytest.approx(75.0)
    assert summary.loc["Germany", "purchase_frequency"] == pytest.approx(2.0)
    assert summary.loc["Germany", "historical_ltv"] == pytest.approx(150.0)
    assert summary.loc["Germany", "m1_retention"] == pytest.approx(0.5)
    assert summary.loc["Germany", "m2_retention"] == pytest.approx(1.0)
    # Only the February cohort has reached month 2
    assert summary.loc["Germany", "ltv_at_horizon"] == pytest.approx(250.0)
    assert summary.loc["Germany", "horizon_eligible_cohorts"] == 1

    # France has a single cohort that has not reached month 2
    assert math.isnan(summary.loc["France", "m2_retention"])
    assert math.isnan(summary.loc["France", "ltv_at_horizon"])

    # Ranked by revenue
    assert summary.index[0] == "United Kingdom"
    assert summary["revenue_share"].sum() == pytest.approx(1.0)


def test_new_vs_returning_monthly():
    result = new_vs_returning_monthly(sample_invoices())
    monthly = result.monthly.set_index("month")
    summary = result.summary

    jan = pd.Timestamp("2023-01-01")
    feb = pd.Timestamp("2023-02-01")
    mar = pd.Timestamp("2023-03-01")
    apr = pd.Timestamp("2023-04-01")

    assert monthly.loc[jan, "new_customers"] == 2
    assert monthly.loc[jan, "returning_customers"] == 0
    assert monthly.loc[jan, "new_next_month_retention"] == pytest.approx(0.5)

    assert monthly.loc[feb, "new_customers"] == 1
    assert monthly.loc[feb, "returning_customers"] == 1
    assert monthly.loc[feb, "returning_next_month_retention"] == pytest.approx(0.0)

    assert monthly.loc[mar, "new_customers"] == 1
    assert monthly.loc[mar, "returning_customers"] == 2
    assert monthly.loc[mar, "new_next_month_retention"] == pytest.approx(0.0)
    assert monthly.loc[mar, "returning_next_month_retention"] == pytest.approx(0.5)

    assert monthly.loc[apr, "new_customers"] == 1
    assert monthly.loc[apr, "returning_customers"] == 2
    assert math.isnan(monthly.loc[apr, "new_next_month_retention"])
    assert math.isnan(monthly.loc[apr, "returning_next_month_retention"])

    assert summary["new_m1_retention"] == pytest.approx(0.5)
    assert summary["returning_next_month_retention"] == pytest.approx(1.0 / 3.0)
    assert summary["returning_revenue_share"] == pytest.approx(500.0 / 1130.0)
    assert summary["returning_customer_share"] == pytest.approx(0.5)
    assert summary["new_customers_total"] == 5


# ---------------------------------------------------------------------------
# Filters and validation
# ---------------------------------------------------------------------------
def test_filter_invoices_by_date_and_country():
    invoices = sample_invoices()
    filtered = filter_invoices(
        invoices,
        start_date="2023-02-01",
        end_date="2023-03-31",
        countries=["Germany"],
    )
    assert len(filtered) == 3
    assert set(filtered["invoice_date"].dt.strftime("%Y-%m")) == {"2023-02", "2023-03"}
    # Cohort assignment is rebuilt within the selected window and market
    cohorts = assign_cohorts(filtered)
    assert cohorts["cohort_month"].nunique() == 2
    assert cohorts["month_index"].max() <= 1


def test_filter_validation_errors():
    invoices = sample_invoices()
    with pytest.raises(DataValidationError):
        filter_invoices(invoices, start_date="2023-04-01", end_date="2023-03-01")
    with pytest.raises(DataValidationError):
        filter_invoices(invoices, countries=["Atlantis"])
    with pytest.raises(EmptyDataError):
        filter_invoices(invoices, start_date="2024-01-01")
    with pytest.raises(EmptyDataError):
        filter_invoices(invoices, countries=["France"], start_date="2023-01-01", end_date="2023-03-01")
