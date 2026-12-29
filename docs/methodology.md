# Methodology, definitions and limitations

This document is the reference for how every number in the dashboard, notebook and written insights is produced. The executed analysis is in [`notebooks/cohort_analysis.ipynb`](../notebooks/cohort_analysis.ipynb), the pipeline code is in [`src/`](../src), and the Streamlit app is [`app.py`](../app.py).

---

## 1. Data source

- **Dataset:** [UCI Machine Learning Repository — Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) (Chen, 2012).
- **Original files:** `online_retail_II.xlsx`, two yearly sheets: `Year 2009-2010` (525,461 rows) and `Year 2010-2011` (541,910 rows).
- **Raw rows:** 1,067,371 spanning transactions from 1 Dec 2009 to 9 Dec 2011.
- **What a row is:** one line item on an invoice — stock code, description, quantity, invoice timestamp, unit price, customer ID and country. There is no product category, cost or margin field.
- **Currency:** GBP (£). Revenue is quantity × price summed across the line items of an invoice.
- **Raw archive policy:** `online+retail+ii.zip` is not committed (see `.gitignore`). The cleaned outputs in `data/` are committed so the app, notebook and tests run without the raw files; `scripts/build_data.py --download` can fetch the archive again if needed.

### Cleaning audit (full data)

The sheets are concatenated and cleaning is applied in this order:

| Step | Rule | Rows removed |
|---|---|---:|
| 0 | Raw rows across both yearly sheets | — |
| 1 | Exact duplicate rows across both sheets (includes the 1–9 Dec 2010 overlap) | 34,335 |
| 2 | Malformed rows (missing/unparseable invoice, date, quantity, price or country) | 0 |
| 3 | Cancelled invoices (`Invoice` starts with `C`) | 19,104 |
| 4 | Missing `Customer ID` (cannot be attributed to a customer) | 234,437 |
| 5 | Non-positive quantity (`Quantity <= 0`) | 0 |
| 6 | Non-positive price (`Price <= 0`) — **extra guard** beyond the brief | 70 |
|  | **Clean line items** | **779,425 kept (73.0% of raw)** |

Notes:

- Negative quantities are already captured by the cancelled-invoice and missing-customer steps, which is why step 5 removes 0 additional rows on the full data. The explicit rule remains as a guard for synthetic or filtered inputs and is covered by unit tests.
- The price guard removes 70 free/zero-price adjustment lines so every cleaned order has positive revenue.
- **Cancellations are dropped, not netted.** Original positive invoices whose returns were removed stay in revenue, so revenue may be overstated for returned goods. This is a deliberate, documented limitation.
- Clean line items are aggregated to **36,969 invoices (orders)** in `data/cleaned_invoices.csv`. Line-item revenue is £17,374,804.27; order-level revenue after rounding each invoice to pence is £17,374,804.25 (a £0.02 rounding difference). The app and notebook use the order-level file; the cleaning report records the line-level total.
- Artifacts written by `scripts/build_data.py`:
  - `data/cleaned_transactions.parquet` — 779,425 cleaned line items, the cleaned transaction dataset.
  - `data/cleaned_invoices.csv` — 36,969 cleaned orders, the only dataset the Streamlit app reads.
  - `data/cleaning_report.json` — row counts, rules and headline totals.

---

## 2. Cohort construction and filters

- **Filters first.** The date range and market selection are applied to the order dataset **before** cohorts are assigned. A cohort is therefore the first purchase month *inside the current filtered window and market*.
- **Why this matters:** selecting a later start date re-bases cohorts to first purchases inside that window. A customer who bought before the window starts is treated as "new" again on their first in-window purchase. This keeps every chart internally consistent with the filters, but a filtered view is different from looking at the full-history cohorts restricted to that segment. The default full-data view is the reference view used for the written insights.
- **Cohort (`cohort_month`):** the calendar month of a customer's first order in the active view. Month 0 is that month; the first purchase month.
- **Month index (`month_index`):** whole calendar months between the order month and `cohort_month` (`0` in the acquisition month, `1` in the next calendar month, and so on). It is not days-since-first-order.
- **View window:** the latest month in the filtered data determines the maximum observed age. The full data runs Dec 2009 – Dec 2011, with Dec 2011 partial (ends 9 Dec 2011), giving 25 cohorts and a maximum age of 24 months.

---

## 3. Retention definitions

| Metric | Formula | Notes |
|---|---|---|
| **Active customer in month m** | Customer has ≥ 1 cleaned invoice in that calendar month | Multiple orders in one month count once |
| **Customer retention at month m** | Active customers from the cohort in month m ÷ cohort size | M0 is 100% by construction. M1 is next-month retention; M2 is month-2 retention |
| **Revenue retention at month m** | Cohort revenue in month m ÷ cohort revenue in month 0 | Can exceed 100%; capped colour scale is 150% in the app heat map |
| **Customer retention heat map** | Cohort × month-index matrix of customer retention | Blank cells are months a cohort has not reached yet (not zeros) |
| **Revenue retention heat map** | Cohort × month-index matrix of revenue retention | High values in small cohorts are often a few wholesale orders |
| **Weighted retention at age m** | Σ active customers in month m across eligible cohorts ÷ Σ cohort sizes across eligible cohorts | "Eligible" = cohorts observed at month m. Used for headline M1 / M2 |
| **Overall retention curve** | Customer: Σ active ÷ Σ eligible cohort sizes at each age. Revenue: Σ cohort revenue at m ÷ Σ eligible cohort month-0 revenue | Eligible cohorts change with age; this is a period-weighted average, not one fixed cohort mix |
| **Repeat rate** | Share of customers with ≥ 2 orders in the active view | 72.4% on full data |

A cohort with an observed but empty month is a real **0%**; a month the cohort has not reached yet is **missing/blank**.

---

## 4. Lifetime value (LTV)

LTV here is **historical revenue per customer**, not a predictive CLV model.

| Metric | Formula | Notes |
|---|---|---|
| **Historical LTV** | Total observed revenue ÷ customers | Uses every observed month; favours older cohorts because they have had more time to buy |
| **AOV** | Total revenue ÷ orders | Average order value, not average item value |
| **Purchase frequency** | Orders ÷ customers | Average orders per customer |
| **Same-age LTV at month m** | Cumulative revenue per customer through month m | Compared only across cohorts observed through month m |
| **Cohort median at month m** | Median of same-age LTV across eligible cohorts | Reduces influence of one large cohort |
| **Best / lowest cohort at month m** | Max / min same-age LTV across eligible cohorts | Labels include cohort size and AOV |

In the app, the comparison age defaults to `min(12, max observed age)`. A slider is shown when the view spans at least two months of cohort age (`max_age >= 2`) and allows ages 1…`max_age`. Two-month views are fixed at M1 and single-month views at M0, with an on-screen callout. At horizon M12 on full data, **13 cohorts** (Dec 2009 – Dec 2010) are eligible.

**Why historical LTV is still shown:** it is the lifetime value observed to date and answers "how much has each cohort spent in total?". The table pairs it with the same-age LTV column and explicit labels so the two are not confused. Historical LTV (£2,956) is higher than median M12 same-age LTV (£1,318) because the oldest, largest cohort (Dec 2009) has 25 months of history and contributes a large share of revenue.

---

## 5. Country and new-vs-returning segments

### By country

- Orders are grouped by `country`; **cohorts are rebuilt within each market** and current date window, then all retention and LTV metrics are computed per market exactly as they are overall.
- The bar chart shows the top 10 markets by revenue with at least 10 customers. The table lists every market in view.
- Markets with fewer than 30 customers are small samples; 37 of 41 markets fall below that threshold on full data. Rates and LTVs for these markets are directional, not reliable estimates.

### New vs returning

There is no native new/returning flag in the source data, so both groups are defined from behaviour inside the current view:

- **New customer-month:** a customer in their first purchase month (cohort month 0). Their next-month purchase rate is classic **M1 retention**.
- **Returning customer-month:** an active customer whose first purchase was in an earlier calendar month inside the view. Their next-month purchase rate tracks repeat behaviour of the active returning base.
- **Revenue mix:** each calendar month's revenue split between month-0 customers (new) and customers who bought earlier in the window (returning).
- Both next-month rates use the same monthly calendar. The final month has no next month and is excluded from next-month rates.

---

## 6. Basis for the three written insights

The insights are computed on the **full cleaned order dataset** and use the same month-2-eligible basis as the 23.3% headline: **23 cohorts observed through month 2, 5,659 customers, 1,317 active in month 2**.

- **Insight 1 (first-month orders):** among those 5,659 customers, split by number of orders in month 0 (1 vs 2+). Month-0 spend and orders come from the customer's acquisition month only.
- **Insight 2 (Q4 cohorts):** eligible cohorts are grouped into Q4 2010 (Oct, Nov, Dec 2010) vs all other eligible mature cohorts; each cohort's M2 retention is weighted by cohort size.
- **Insight 3 (first-month spend quartiles):** customers are split into within-cohort quartiles of month-0 spend (so seasonality and cohort mix do not drive the quartile boundaries), then M2 retention is compared across quartiles. Market context (UK, Germany, France) comes from the country summary.
- **Concentration context:** top 5% / top 10% of customers by total revenue are computed on all customers.

All three are **associations used to prioritise experiments**, not causal estimates. Each insight pairs its action with a holdout-based measurement plan.

---

## 7. Limitations

1. **Historical LTV is not prediction.** It measures revenue actually observed, not future CLV. Recent cohorts are immature, and Dec 2011 is a partial month (data ends 9 Dec 2011).
2. **Same-age comparison is required for cohort ranking.** Raw historical LTV mechanically favours older cohorts. M12 is the longest common age with enough cohorts (13); longer horizons cover fewer cohorts.
3. **Left-censoring at the start.** The dataset starts on 1 Dec 2009, so the Dec 2009 cohort's first purchase may predate the window. In filtered views, cohorts are re-based to first purchases inside the window (Section 2), so results are conditional on the filter.
4. **Cancellations are dropped, not netted.** Positive invoices whose returns were cancelled remain in revenue; revenue can be overstated for returned goods.
5. **Wholesale concentration.** The top 5% of customers by revenue generate 52.0% of revenue (top 10%: 63.9%). EIRE has 5 customers but 567 orders and £616,570.54 revenue. Revenue retention above 100% is often a few large wholesale orders in a small cohort. AOV and LTV for small markets are skewed by these accounts.
6. **Small samples.** 37 of 41 markets have fewer than 30 customers. Country rankings, especially outside the UK, Germany and France, are directional. Market comparisons also mix different wholesale/retail customer types.
7. **Seasonality and partial periods.** Two years cover two Q4 periods, and Q4 2011 is only partially observed (M2 for Nov–Dec 2011 is not complete). Insight 2 rests on a single Q4 2010 pre-period, so it is a hypothesis to test on Q4 2011 / future Q4 cohorts.
8. **Correlation is not causation.** Customers who order twice in month 0 or spend more may differ in unobserved intent, budget or customer type. The insights are testable priorities, not proven lifts.
9. **Definition dependence.** Results can change with alternative retention definitions (for example, netting returns or measuring by days rather than calendar months), alternative cohort reset rules under filters, or revenue rather than customer weighting. The definitions here are fixed and documented so numbers are reproducible.
10. **No product, margin or marketing data.** The source has no product category, cost, margin, campaign or channel fields, so analysis stays at customer/order/country level and revenue is not profit.

---

## 8. Reproducibility

```powershell
# 1. (Optional) rebuild cleaned data from the raw UCI archive
.\.venv\Scripts\python.exe scripts\build_data.py --download

# 2. Re-execute the analysis notebook and rewrite data/exports/*.csv
.\.venv\Scripts\python.exe scripts\build_notebook.py

# 3. Run the test suite
.\.venv\Scripts\python.exe -m pytest -q

# 4. Launch the dashboard
.\.venv\Scripts\streamlit.exe run app.py
```

The notebook's final cell asserts the headline figures quoted in the written insights, so a data or logic change that moves 23.3%, 39.3% / 20.3%, 11.4% / 25.2% or the quartile endpoints fails the build instead of silently drifting from the narrative.
