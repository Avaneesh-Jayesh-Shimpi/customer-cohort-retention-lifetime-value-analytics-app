"""Tests for the committed data artifacts, notebook, exports and documented evidence."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest

from src.cohorts import assign_cohorts
from src.insights import INSIGHT_CARDS, compute_insight_evidence
from src.retention import build_retention_matrices

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EXPORTS = DATA / "exports"
SCREENSHOTS = ROOT / "docs" / "screenshots"
NOTEBOOK = ROOT / "notebooks" / "cohort_analysis.ipynb"


@pytest.fixture(scope="module")
def report() -> dict:
    return json.loads((DATA / "cleaning_report.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def invoices() -> pd.DataFrame:
    return pd.read_csv(DATA / "cleaned_invoices.csv", parse_dates=["invoice_date"])


@pytest.fixture(scope="module")
def evidence(invoices: pd.DataFrame) -> dict:
    cohorts = assign_cohorts(invoices)
    retention = build_retention_matrices(cohorts)
    return compute_insight_evidence(invoices, cohort_orders=cohorts, retention=retention)


# ---------------------------------------------------------------------------
# Cleaning report and cleaned data
# ---------------------------------------------------------------------------
def test_cleaning_report_audits_the_raw_rows(report: dict):
    assert report["source_sheets"] == ["Year 2009-2010", "Year 2010-2011"]
    assert sum(report["sheet_rows"].values()) == report["raw_rows"] == 1_067_371
    assert report["duplicates_removed"] == 34_335
    assert report["invalid_rows_removed"] == 0
    assert report["cancelled_invoices_removed"] == 19_104
    assert report["missing_customer_ids_removed"] == 234_437
    assert report["nonpositive_quantity_removed"] == 0
    assert report["nonpositive_price_removed"] == 70
    assert report["clean_rows"] == 779_425

    removed = (
        report["duplicates_removed"]
        + report["invalid_rows_removed"]
        + report["cancelled_invoices_removed"]
        + report["missing_customer_ids_removed"]
        + report["nonpositive_quantity_removed"]
        + report["nonpositive_price_removed"]
    )
    assert report["raw_rows"] - removed == report["clean_rows"]


def test_cleaned_transactions_match_the_report(report: dict):
    transactions = pd.read_parquet(DATA / "cleaned_transactions.parquet")
    assert len(transactions) == report["clean_rows"]
    assert transactions["invoice"].nunique() == report["invoices"] == 36_969
    assert transactions["customer_id"].nunique() == report["customers"] == 5_878
    assert transactions["country"].nunique() == report["countries"] == 41
    assert transactions["revenue"].sum() == pytest.approx(report["total_revenue"], abs=0.01)
    assert (transactions["quantity"] > 0).all()
    assert (transactions["price"] > 0).all()
    assert not transactions["invoice"].astype(str).str.startswith("C").any()
    assert str(transactions["invoice_date"].min().date()) == report["date_min"]
    assert str(transactions["invoice_date"].max().date()) == report["date_max"]


def test_cleaned_invoices_are_the_app_dataset(report: dict, invoices: pd.DataFrame):
    assert len(invoices) == report["invoices"] == 36_969
    assert invoices["invoice"].is_unique
    assert invoices["customer_id"].nunique() == 5_878
    assert invoices["country"].nunique() == 41
    # Order revenue is rounded to pence, so the order sum can differ from the
    # line-item total by a few pennies.
    assert invoices["revenue"].sum() == pytest.approx(report["total_revenue"], abs=0.05)
    assert (invoices["revenue"] > 0).all()
    assert (invoices["units"] > 0).all()
    assert str(invoices["invoice_date"].min().date()) == "2009-12-01"
    assert str(invoices["invoice_date"].max().date()) == "2011-12-09"


# ---------------------------------------------------------------------------
# Notebook
# ---------------------------------------------------------------------------
def test_notebook_is_executed_without_errors():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code_cells) >= 12
    plotly_outputs = 0
    stream_text: list[str] = []
    for cell in code_cells:
        assert cell["execution_count"] is not None
        assert cell["outputs"], "every code cell should have executed outputs"
        for output in cell["outputs"]:
            assert output["output_type"] != "error", output.get("evalue")
            if output["output_type"] == "stream":
                stream_text.append("".join(output.get("text", [])))
            data = output.get("data", {})
            if "application/vnd.plotly.v1+json" in data:
                plotly_outputs += 1
    assert plotly_outputs >= 7
    combined = "\n".join(stream_text)
    assert "All insight guardrails passed." in combined
    assert "Month-2 retention: 23.3%" in combined or "23.3%" in combined


# ---------------------------------------------------------------------------
# Exported CSVs and documented insights
# ---------------------------------------------------------------------------
def test_exports_are_complete_and_consistent():
    expected = {
        "headline_metrics.csv",
        "weighted_retention_curve.csv",
        "cohort_ltv_m12.csv",
        "overall_ltv_curve.csv",
        "country_summary.csv",
        "new_vs_returning_monthly.csv",
        "q4_2010_detail.csv",
        "first_month_spend_quartiles.csv",
    }
    assert expected <= {p.name for p in EXPORTS.glob("*.csv")}

    headline = pd.read_csv(EXPORTS / "headline_metrics.csv").set_index("Metric")["Value"]
    assert headline["Customers"] == 5_878
    assert headline["Cleaned orders"] == 36_969
    assert f"{headline['Month-1 retention']:.1%}" == "23.1%"
    assert f"{headline['Month-2 retention']:.1%}" == "23.3%"

    ltv = pd.read_csv(EXPORTS / "cohort_ltv_m12.csv")
    assert len(ltv) == 25
    eligible = ltv.dropna(subset=["ltv_at_horizon"]).sort_values("ltv_at_horizon")
    assert len(eligible) == 13
    assert eligible.iloc[0]["cohort_month"].startswith("2010-12")
    assert eligible.iloc[0]["ltv_at_horizon"] == pytest.approx(823.81, abs=0.01)
    assert eligible.iloc[-1]["cohort_month"].startswith("2009-12")
    assert eligible.iloc[-1]["ltv_at_horizon"] == pytest.approx(5316.65, abs=0.01)
    assert eligible["ltv_at_horizon"].median() == pytest.approx(1317.79, abs=0.01)

    markets = pd.read_csv(EXPORTS / "country_summary.csv")
    assert len(markets) == 41
    assert int((markets["customers"] < 30).sum()) == 37
    eire = markets.set_index("country").loc["EIRE"]
    assert eire["customers"] == 5
    assert eire["orders"] == 567

    nr = pd.read_csv(EXPORTS / "new_vs_returning_monthly.csv")
    assert len(nr) == 25
    assert pd.read_csv(EXPORTS / "q4_2010_detail.csv").shape[0] == 3
    assert pd.read_csv(EXPORTS / "first_month_spend_quartiles.csv").shape[0] == 4


def test_computed_evidence_matches_documented_insights(evidence: dict):
    assert f"{evidence['overall_m1_retention']:.1%}" == "23.1%"
    assert f"{evidence['overall_m2_retention']:.1%}" == "23.3%"
    assert int(evidence["overall_m1_active"]) == 1_354
    assert int(evidence["overall_m2_active"]) == 1_317
    assert int(evidence["overall_m2_eligible"]) == 5_659

    effect = evidence["multi_order_effect"]
    assert effect["multi_customers"] == 877
    assert effect["single_customers"] == 4_782
    assert f"{effect['multi_m2_retention']:.1%}" == "39.3%"
    assert f"{effect['single_m2_retention']:.1%}" == "20.3%"
    assert f"{effect['lift']:.2f}x" == "1.94x"

    q4 = evidence["q4_2010"]
    other = evidence["other_mature"]
    assert (int(q4["active"]), int(q4["customers"]), q4["cohorts"]) == (89, 778, 3)
    assert (int(other["active"]), int(other["customers"]), other["cohorts"]) == (1_228, 4_881, 20)
    assert f"{q4['m2_retention']:.1%}" == "11.4%"
    assert f"{other['m2_retention']:.1%}" == "25.2%"

    quartiles = evidence["spend_quartiles"]
    assert [f"{v:.1%}" for v in quartiles["m2_retention"]] == ["14.6%", "20.3%", "25.6%", "32.6%"]
    ctx = evidence["market_context"]
    assert (ctx["uk_customers"], f"{ctx['uk_customer_share']:.1%}", f"{ctx['uk_revenue_share']:.1%}") == (
        5_350,
        "91.0%",
        "82.8%",
    )
    assert f"{ctx['uk_m2_retention']:.1%}" == "23.2%"
    assert f"{ctx['germany_m2_retention']:.1%}" == "35.3%"
    assert f"{ctx['france_m2_retention']:.1%}" == "31.8%"


def test_written_insight_cards_quote_the_computed_evidence():
    assert len(INSIGHT_CARDS) == 3
    card_text = " ".join(
        f"{card['title']} {card['thesis']} {card['evidence']} {card['action']} {card['measure']}"
        for card in INSIGHT_CARDS
    )
    for phrase in (
        "23.3%",
        "39.3%",
        "20.3%",
        "n=877",
        "n=4,782",
        "72.4%",
        "11.4%",
        "25.2%",
        "14.6%",
        "32.6%",
        "91.0%",
        "82.8%",
        "23.2%",
        "35.3%",
        "31.8%",
    ):
        assert phrase in card_text


# ---------------------------------------------------------------------------
# Documentation links
# ---------------------------------------------------------------------------
def _markdown_image_targets(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)


def test_readme_and_notebook_images_exist():
    readme = ROOT / "README.md"
    targets = _markdown_image_targets(readme)
    assert len([t for t in targets if "screenshots/" in t]) >= 6
    for target in targets:
        if target.startswith("http") or target.startswith("#"):
            continue
        assert (ROOT / target).exists(), f"README image missing: {target}"

    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "markdown":
            continue
        source = "".join(cell["source"])
        for target in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", source):
            if target.startswith("http"):
                continue
            assert (NOTEBOOK.parent / target).exists(), f"Notebook image missing: {target}"

    for doc in ("insights_summary.md", "demo_video_script.md", "deployment.md"):
        assert (ROOT / "docs" / doc).is_file()
    assert len(list(SCREENSHOTS.glob("*.png"))) >= 10
