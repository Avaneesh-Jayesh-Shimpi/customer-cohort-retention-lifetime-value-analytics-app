<img src="assets/icon.svg" width="64" height="64" alt="">

# Customer Cohort Retention & Lifetime Value Analytics

**From 1.07M raw retail transactions to an interactive cohort dashboard and three evidence-backed retention plays.**

![Python](https://img.shields.io/badge/Python-3.11%2B-1C1917?style=flat-square&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.69-E11D48?style=flat-square&logo=streamlit&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-3.x-0F766E?style=flat-square&logo=pandas&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-custom%20charts-1C1917?style=flat-square&logo=plotly&logoColor=white)
![Notebook](https://img.shields.io/badge/notebook-executed-0F766E?style=flat-square&logo=jupyter&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest%20%2B%20AppTest-E11D48?style=flat-square)

![Dashboard overview](docs/screenshots/01_overview.png)

## Live app and demo video

**Status: both are prepared but blocked in the build environment.**

| Deliverable | Status | Why / what is ready |
|---|---|---|
| **Live Streamlit app** | **Not deployed yet — blocked** | No GitHub remote push access or Streamlit Community Cloud account credentials were available here. The repo is deployment-ready; follow [docs/deployment.md](docs/deployment.md). Placeholder URL: `https://<your-app>.streamlit.app`. |
| **2-minute demo video** | **Not recorded yet — blocked** | Requires screen recording / voice-over assets. A complete timed shot list and voiceover script is ready in [docs/demo_video_script.md](docs/demo_video_script.md). Placeholder: `https://<your-video-link>`. |

Everything else runs locally today: `streamlit run app.py`, the executed notebook, cleaned data, exports and the test suite.

## The problem

An online retailer acquires customers every month, but most new customers never reach the point of a second purchase. The business needs to know:

1. **How many customers come back** in the months after their first purchase, by acquisition cohort and by month since acquisition?
2. **How much revenue those cohorts are worth** — and how to compare them fairly when older cohorts have had more time to spend?
3. **Where retention is weakest** (which cohorts, countries and customer types), and what concrete, measurable actions could lift month-2 retention?

This project answers those questions end-to-end: a cleaning audit, cohort construction, customer and revenue retention heat maps, retention curves, same-age LTV, country and new-vs-returning segments, three business insights, an executed analysis notebook and a Streamlit dashboard. The headline result is **23.3% month-2 retention** (1,317 of 5,659 customers in 23 eligible cohorts), even though **72.4%** of customers eventually place another order.

## Data source and cleaning

- **Dataset:** [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) — transactions of a UK-based, non-store online retailer from **1 Dec 2009 to 9 Dec 2011**. Two yearly sheets (`Year 2009-2010`, `Year 2010-2011`) with 1,067,371 line items. Revenue is in GBP.
- **Raw archive:** `online+retail+ii.zip` is not committed (see `.gitignore`). Cleaned outputs are committed so the app, notebook and tests run without it. Rebuild with `python scripts/build_data.py --download` if needed.

### Cleaning audit

Rules applied in order: concatenate the two sheets → remove exact duplicate rows → drop malformed rows → drop cancelled invoices (`C…`) → drop missing `Customer ID`s → drop non-positive quantities → drop non-positive prices (an extra guard beyond the brief).

| Step | Rule | Rows removed |
|---|---|---:|
| 0 | Raw rows across both yearly sheets | — |
| 1 | Exact duplicates (includes the 1–9 Dec 2010 sheet overlap) | 34,335 |
| 2 | Malformed rows | 0 |
| 3 | Cancelled invoices (`C…`) | 19,104 |
| 4 | Missing Customer IDs | 234,437 |
| 5 | Non-positive quantity (`Quantity <= 0`) | 0 |
| 6 | Non-positive price (`Price <= 0`) — extra guard | 70 |
|  | **Clean line items** | **779,425 (73.0% of raw)** |

- Negative quantities are already captured by the cancelled-invoice and missing-customer rules, which is why rule 5 removes 0 additional rows on the full data.
- **Cancellations are dropped, not netted:** original positive invoices whose returns were cancelled remain in revenue. This is a documented limitation.
- Clean line items are aggregated to **36,969 invoices (orders)** covering **5,878 customers** in **41 markets**. Line-item revenue is **£17,374,804.27**; order-level revenue after rounding each invoice to pence is **£17,374,804.25** (a £0.02 rounding difference).
- `data/cleaned_transactions.parquet` — 779,425 cleaned line items (the cleaned transaction dataset). `data/cleaned_invoices.csv` — 36,969 cleaned orders, the only data source the Streamlit app reads. `data/cleaning_report.json` — full audit.

## Approach

1. **Cleaning and audit.** Every removed row is counted and saved to `data/cleaning_report.json`; the notebook and dashboard show the same audit table.
2. **Filter first, then build cohorts.** The date range and markets are applied before cohort assignment. A customer joins the cohort of their **first purchase month inside the current view**; `month_index` is whole calendar months since that month.
3. **Retention heat maps.** Customer retention = active customers in month *m* ÷ cohort size; revenue retention = cohort revenue in month *m* ÷ month-0 cohort revenue (it can exceed 100%). Blank cells are months a cohort has not reached yet.
4. **Retention curves and weighted averages.** Selected cohorts are overlaid against the cohort-size-weighted average at each age; the eligible cohort set changes with age as newer cohorts mature.
5. **LTV at the same age.** Historical LTV is cumulative revenue per customer over all observed months. Because that favours older cohorts, the dashboard compares cohorts at a common age (default M12, where 13 cohorts are eligible) and shows both metrics side by side. Historical LTV is **not** a predictive CLV model.
6. **Segments.** Country cohorts are rebuilt inside each market and the current date window. New vs returning is derived from behaviour: new = first purchase month in the view; returning = active customer whose first purchase was in an earlier month.
7. **Evidence and guardrails.** The three month-2 insights are computed on the full cleaned data with one consistent month-2-eligible basis; the notebook asserts the narrative numbers against recomputed values so they cannot silently drift.

Full definitions, formulas and limitations: [docs/methodology.md](docs/methodology.md).

## Headline results

Full cleaned dataset (Dec 2009 – Dec 2011; 25 cohorts; maximum cohort age 24 months):

| Metric | Value | Definition |
|---|---:|---|
| Revenue (order level) | **£17.37M** | Sum of cleaned order revenue (£17,374,804.25; line level £17,374,804.27) |
| Customers | **5,878** | Unique cleaned customer IDs |
| Orders | **36,969** | Unique cleaned invoices |
| Average order value | **£470** | Revenue ÷ orders (£469.98) |
| Purchase frequency | **6.3×** | Orders ÷ customers (6.29) |
| Historical LTV | **£2,956** | All observed revenue ÷ customers (£2,955.90); not a forecast |
| Repeat rate | **72.4%** | Customers with 2+ orders at any point in the window |
| Month-1 retention | **23.1%** | 1,354 of 5,850 customers across 24 eligible cohorts |
| **Month-2 retention** | **23.3%** | **1,317 of 5,659 customers across 23 eligible cohorts** |
| New-customer M1 retention | 23.1% | New customers buying again the next month |
| Returning next-month retention | 41.9% | Active returning customers buying again the next month |
| Returning revenue share | 82.6% | Share of revenue from customers past their first purchase month |

**Cohort LTV at a common age of 12 months** (13 eligible cohorts: Dec 2009 – Dec 2010):

| Cohort | Customers | AOV | Orders/customer | M12 LTV per customer | Historical LTV (25 months for Dec 2009) |
|---|---:|---:|---:|---:|---:|
| **Dec 2009 (best)** | 955 | £555 | 16.1 | **£5,317** | £8,917 |
| **Dec 2010 (lowest)** | 76 | £401 | 2.1 | **£824** | £824 |
| Median eligible cohort | — | — | — | **£1,318** | — |

Dec 2009 is both the largest and oldest cohort and is **left-censored** (the data starts on 1 Dec 2009, so some purchases may predate the window). Dec 2010 is a small holiday cohort and the weakest at M12, consistent with the Q4 seasonal pattern in Insight 2.

## Three business insights to lift month-2 retention

All figures use the full cleaned data and the same month-2-eligible basis behind the 23.3% headline. They are **testable hypotheses with holdout measurement plans**, not causal claims. Full write-up: [docs/insights_summary.md](docs/insights_summary.md).

### 1. Engineer a second order inside month 0

- **Evidence:** Customers with **2+ orders in month 0** retain at **39.3%** in month 2 (n=877) vs **20.3%** for single-order first months (n=4,782) — a **1.94×** lift. Overall **72.4%** of customers eventually reorder, so the early gap looks like an acceleration problem rather than a lifetime-value problem.
- **Action:** Launch a 30-day second-purchase journey for single-order first-month customers: welcome series, a time-bound bundle or next-order incentive, and a reminder before month 1 closes.
- **Measure:** Incremental month-2 retention for treated vs holdout, plus the share of month-0 customers placing a second order within 30 days.
- **Caveat:** Association, not causation — higher-intent or wholesale customers may self-select into a second order.

### 2. Treat Q4 cohorts with a January activation sprint

- **Evidence:** Q4 2010 cohorts retained **11.4%** at month 2 (89 of 778) vs **25.2%** for other mature cohorts (1,228 of 4,881 across 20 cohorts). October 2010: 14.6%; November 2010: 9.2%; December 2010: 5.3% (n=76).
- **Action:** Pre-build a January onboarding and win-back sequence for Q4 first-time buyers: relevant January offers, category discovery and a second-order incentive. Start with December first-time buyers, where drop-off is steepest.
- **Measure:** Q4 2011 and future Q4 cohorts' month-2 retention vs the 11.4% Q4 2010 and 25.2% non-Q4 baselines, with a holdout on the sprint.
- **Caveat:** One pre-period and possible customer-mix differences (gift buyers, seasonal shoppers); Q4 2011 month 2 falls outside the data window.

### 3. Match onboarding to first-basket value

- **Evidence:** Month-2 retention climbs from **14.6%** in the lowest first-month spend quartile (avg £119.82) to **20.3%**, **25.6%** and **32.6%** in the top quartile (avg £1,301.81). The **UK** is **91.0%** of customers and **82.8%** of revenue with **23.2%** month-2 retention, vs **35.3%** in Germany and **31.8%** in France on much smaller bases (107 and 95 customers).
- **Action:** Tier onboarding — low-spend first orders get a low-threshold second-purchase offer, mid-tier gets bundles and replenishment reminders, high-value buyers get personal follow-up and early access. Pilot in the UK where the absolute opportunity is largest.
- **Measure:** Month-2 retention and 60-day revenue per customer by first-month spend tier, with a holdout.
- **Caveat:** Spend tier correlates with customer type and intent; within-cohort quartiles reduce seasonality/mix distortion but do not prove causation.

**Concentration context:** the top 5% of customers by revenue generate **52.0%** of revenue (top 10%: **63.9%**). EIRE has 5 customers but 567 orders and £616,571 revenue. 37 of 41 markets have fewer than 30 customers, so market rates outside the major markets are directional.

## Dashboard features

- **Retention heat maps** — customer retention (0–100%) and revenue retention (capped 0–150% colour scale, can exceed 100%) by cohort and month since first purchase, with hover detail and cohort sizes in row labels.
- **Retention curves** — overlay any cohorts (defaults to the three largest) against the size-weighted average; toggle customer vs revenue retention; dotted month-2 reference line.
- **Cohort LTV** — same-age comparison slider (default M12; adapts when the view is shorter), best/lowest/median cards, cumulative LTV trajectory chart and a full cohort table pairing historical and same-age LTV.
- **Segments** — country view (top 10 markets with ≥10 customers, full market table, small-sample callout) and new-vs-returning view (next-month retention and monthly revenue mix).
- **Filters** — start/end date and market multiselect (41 markets); cohorts, retention and LTV rebuild inside the filtered view; reset button restores the full view.
- **Business insights, methodology and data audit** — all three insight cards, definitions and the cleaning audit in one tab.
- **CSV downloads** — filtered cohort LTV table, long-format retention matrices and cleaned order-level data, all reflecting the current filters and LTV horizon.
- **Caching and tests** — data loading and repeated filter computations are cached; pipeline, artifact/evidence and headless AppTest smoke tests cover the core behaviour.

## Screenshots

### Customer and revenue retention heat maps

![Customer retention heat map](docs/screenshots/02_customer_retention_heatmap.png)

![Revenue retention heat map](docs/screenshots/03_revenue_retention_heatmap.png)

### Retention curves

![Retention curves](docs/screenshots/04_retention_curves.png)

### Same-age cohort LTV

![Cohort LTV comparison](docs/screenshots/05_ltv_comparison.png)

![Cohort LTV table](docs/screenshots/06_ltv_table.png)

### Segments and insights

![Segments by country](docs/screenshots/07_segments_by_country.png)

![New vs returning customers](docs/screenshots/09_new_vs_returning.png)

![Three business insights](docs/screenshots/10_insights.png)

<details>
<summary><b>More screenshots</b> — market table, cleaning audit, exports</summary>

![Market cohorts table](docs/screenshots/08_market_table.png)

![Cleaning audit](docs/screenshots/11_cleaning_audit.png)

![CSV exports](docs/screenshots/12_exports.png)

</details>

## Tech stack

| Layer | Tools |
|---|---|
| Language | Python 3.11+ (built and tested on 3.13) |
| Data processing | pandas, NumPy, PyArrow (Parquet), openpyxl (raw Excel ingestion) |
| Analysis | Custom modules in `src/` for cleaning, cohorts, retention, LTV, segments, insights and Plotly charts |
| App | Streamlit 1.69 with custom CSS design system and Plotly `graph_objects` charts |
| Notebook | Jupyter (`nbformat`, `nbclient`, `nbconvert`, `ipykernel`) — `notebooks/cohort_analysis.ipynb` executed end-to-end |
| Testing / CI | pytest, Streamlit `AppTest`, GitHub Actions workflow (`.github/workflows/tests.yml`) |
| Deployment target | Streamlit Community Cloud (see [docs/deployment.md](docs/deployment.md)) |

## Project structure

```text
.
├── app.py                          # Streamlit dashboard (reads data/cleaned_invoices.csv)
├── assets/
│   ├── icon.svg
│   └── styles.css                  # light theme, dark hero, rose/teal palette
├── .streamlit/config.toml          # Streamlit theme and server settings
├── src/
│   ├── cleaning.py                 # rules, dedup, invoice aggregation
│   ├── cohorts.py                  # filter, validation, cohort assignment
│   ├── retention.py                # customer/revenue retention matrices & curves
│   ├── ltv.py                      # cohort LTV, same-age horizon, trajectories
│   ├── segments.py                 # country summary and new-vs-returning
│   ├── insights.py                 # evidence computation + INSIGHT_CARDS
│   ├── charts.py                   # Plotly heat maps, curves, bars, LTV charts
│   └── exceptions.py
├── scripts/
│   ├── build_data.py               # raw zip/xlsx -> cleaned parquet + invoices + report
│   └── build_notebook.py           # generate and execute cohort_analysis.ipynb
├── data/
│   ├── cleaned_transactions.parquet
│   ├── cleaned_invoices.csv
│   ├── cleaning_report.json
│   └── exports/                    # CSVs written by the executed notebook
├── notebooks/cohort_analysis.ipynb # executed analysis (29 cells, 8 Plotly charts)
├── docs/
│   ├── methodology.md              # definitions, formulas, limitations
│   ├── insights_summary.md         # 3 insights: thesis, evidence, action, measure, caveats
│   ├── deployment.md               # Streamlit Cloud deployment steps
│   ├── demo_video_script.md        # 2-minute shot list and voiceover script
│   └── screenshots/                # 12 final UI screenshots
├── tests/
│   ├── test_pipeline.py            # unit tests for cleaning, cohorts, retention, LTV, segments
│   ├── test_artifacts.py           # data/report consistency, notebook, exports, evidence, links
│   └── test_app_smoke.py           # AppTest default, edge windows, filters, validation
├── requirements.txt                # runtime dependencies (Streamlit Cloud)
├── requirements-dev.txt            # testing + notebook tooling
└── online+retail+ii.zip            # raw archive (not committed)
```

## Installation and running locally

**Prerequisites:** Python 3.11+ (tested on 3.13). No Node.js, database or API keys required.

### 1. Set up the environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt    # includes runtime + notebook/test tools
# or, runtime only: pip install -r requirements.txt
```

### 2. Run the dashboard

```powershell
streamlit run app.py
```

Open <http://localhost:8501>. The app reads the committed cleaned data; no raw archive is needed. To run on a different port: `streamlit run app.py --server.port 8502`.

### 3. Open or rebuild the notebook

```powershell
# Re-execute from scratch and rewrite data/exports/*.csv (requires requirements-dev.txt)
python scripts/build_notebook.py

# Or launch Jupyter and open the executed notebook
jupyter lab notebooks/cohort_analysis.ipynb
```

The notebook has 29 cells, 15 executed code cells, 8 Plotly charts and exports 8 CSV files to `data/exports/`. Its final cell asserts the headline and insight figures against recomputed values.

### 4. Rebuild cleaned data from the raw archive (optional)

```powershell
# If online+retail+ii.zip is in the project root, data/, or data/raw/:
python scripts/build_data.py

# Or download it from UCI into data/raw/ and rebuild:
python scripts/build_data.py --download
```

Outputs: `data/cleaned_transactions.parquet`, `data/cleaned_invoices.csv`, `data/cleaning_report.json`.

### 5. Run the tests

```powershell
python -m pytest -q
```

Coverage includes cleaning rules, cohort assignment and month indexing, retention matrices (including 0% observed months vs blank unobserved months), revenue retention >100%, same-age LTV and horizon edges, country and new-vs-returning segments, filter validation, cleaning report/data consistency, notebook execution and insight guardrails, README/notebook image links, and headless AppTest runs of the dashboard (default, two-month, single-month, horizon slider, market filter + reset, inverted dates, empty date window).

## Notebook and exports

The executed analysis notebook is [`notebooks/cohort_analysis.ipynb`](notebooks/cohort_analysis.ipynb). It walks through cleaning audit → headline metrics → customer/revenue heat maps → retention curves → LTV table and trajectory → country and new-vs-returning segments → insight evidence and guardrail assertions → definitions, limitations and reproduction steps.

The notebook writes reproducible exports to `data/exports/`:

| File | Contents |
|---|---|
| `headline_metrics.csv` | Headline KPIs with definitions |
| `weighted_retention_curve.csv` | Size-weighted customer retention by month index |
| `cohort_ltv_m12.csv` | Full cohort LTV table with M12 same-age LTV |
| `overall_ltv_curve.csv` | Size-weighted cumulative LTV by cohort age |
| `country_summary.csv` | All 41 markets: customers, orders, revenue, AOV, frequency, LTV, retention |
| `new_vs_returning_monthly.csv` | Monthly new/returning customers, next-month rates and revenue mix |
| `q4_2010_detail.csv` | Q4 2010 cohort month-by-month month-2 detail |
| `first_month_spend_quartiles.csv` | Month-2 retention by within-cohort first-month spend quartile |

## Deployment

The project is ready for **Streamlit Community Cloud**; no secrets are required and `requirements.txt` contains only runtime dependencies. Step-by-step instructions, smoke-test checklist and troubleshooting are in [docs/deployment.md](docs/deployment.md). In brief: push the repo to GitHub, create a Streamlit Cloud app pointing at `app.py` on the `main` branch, deploy, then replace the placeholder live URL at the top of this README. The GitHub Actions workflow in `.github/workflows/tests.yml` runs the test suite on pushes and pull requests.

## Limitations

- **Historical LTV is not a prediction.** It measures revenue actually observed, not future CLV. Newer cohorts are immature, and Dec 2011 is a partial month (data ends 9 Dec 2011).
- **Same-age comparison is necessary for fair cohort ranking.** Historical LTV favours older cohorts; the dashboard's same-age LTV column uses a common horizon (default M12, 13 eligible cohorts) and only includes cohorts that have reached it.
- **Left-censoring at Dec 2009.** The dataset begins on 1 Dec 2009, so the Dec 2009 cohort's first purchase may predate the window. In filtered views cohorts are rebuilt from first purchases inside the filter window, so filtered results are conditional on that rule.
- **Cancellations are dropped, not netted.** Original orders whose returns were cancelled remain in revenue; revenue can be overstated for returned goods.
- **Wholesale concentration and small samples.** The top 5% of customers generate 52.0% of revenue (top 10%: 63.9%). EIRE has 5 customers but 567 orders and £616,571 revenue. 37 of 41 markets have fewer than 30 customers, so their rates and LTVs are directional and revenue retention above 100% often reflects a few large orders in a small cohort.
- **Seasonality and partial periods.** Only two Q4 periods are covered and Q4 2011 is incomplete; Insight 2 rests on a single Q4 2010 pre-period.
- **Correlation is not causation.** The three insights are testable hypotheses; each proposed action includes a holdout measurement plan.
- **No product, margin or marketing data.** The source has no cost, category, campaign or channel fields, so analysis stays at customer/order/country level and revenue is not profit.

Full definitions, formula details and the complete limitations list: [docs/methodology.md](docs/methodology.md).

## Resume bullet

> **Customer Cohort Retention & Lifetime Value Analytics** — Cleaned 1.07M raw UCI Online Retail II transaction rows into 36,969 orders across 5,878 customers and built an end-to-end cohort analytics dashboard (Python, pandas, Plotly, Streamlit) with customer/revenue retention heat maps, retention curves, same-age LTV and country/new-vs-returning segments; identified **23.3% month-2 retention** despite a 72.4% eventual repeat rate, and delivered three evidence-backed retention plays (1.94× month-2 retention lift for customers placing a second order in month 0; 11.4% vs 25.2% month-2 retention for Q4 vs other cohorts; 14.6% → 32.6% month-2 retention across first-month spend quartiles) with an executed Jupyter notebook and automated tests.

Shorter variant:

> Built a Streamlit cohort retention and LTV analytics app on UCI Online Retail II (36,969 cleaned orders, 5,878 customers), surfacing **23.3% month-2 retention** and three evidence-backed plays to improve early customer retention.

## Documentation

- [docs/methodology.md](docs/methodology.md) — cleaning rules, definitions, formulas, LTV and segment logic, limitations
- [docs/insights_summary.md](docs/insights_summary.md) — the three business insights in full with evidence tables, actions, measures and caveats
- [docs/deployment.md](docs/deployment.md) — Streamlit Community Cloud deployment guide and smoke-test checklist
- [docs/demo_video_script.md](docs/demo_video_script.md) — 2-minute demo video script, shot list and recording checklist
- [notebooks/cohort_analysis.ipynb](notebooks/cohort_analysis.ipynb) — executed analysis notebook

## Dataset citation

Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository. <https://doi.org/10.24432/C5CG6D>. Dataset usage is subject to UCI Machine Learning Repository terms.
