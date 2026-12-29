# Three business insights to lift month-2 retention

**Basis:** full cleaned UCI Online Retail II orders (Dec 2009 – Dec 2011; 36,969 orders, 5,878 customers, £17.37M revenue). All three insights use the same month-2-eligible cohort basis as the headline: **23 cohorts observed through month 2, 5,659 customers, 1,317 active in month 2 → 23.3% month-2 retention**. Month-1 retention is 23.1% (1,354 of 5,850 across 24 cohorts).

Each insight is a testable hypothesis, not a causal claim. The actions pair with a holdout measurement plan, and the notebook re-computes and asserts the numbers below.

![Insights tab](screenshots/10_insights.png)

---

## Insight 1 — Engineer a second order inside month 0

**Kicker:** First-60-day activation · **Status:** highest-priority test

**Thesis.** Month-2 retention is 23.3%, yet customers who place a second order in their first month retain at nearly twice the rate. The problem in the first two months looks like an activation-speed problem, not a lifetime-value problem.

**Evidence (month-2-eligible customers, n = 5,659).**

| First-month behaviour | Customers | Active in month 2 | Month-2 retention |
|---|---:|---:|---:|
| 1 order in month 0 | 4,782 | 972 | **20.3%** |
| 2+ orders in month 0 | 877 | 345 | **39.3%** |
| **Lift** |  |  | **1.94×** |

Overall repeat rate is **72.4%** of customers eventually placing a second order at any point in the window. So most customers do come back eventually; the gap is concentrated in the first two months, when a second order is strongly associated with still being active at month 2.

**Action.** Launch a 30-day second-purchase journey aimed at single-order first-month customers:

- a short welcome/onboarding series that explains the range and how to reorder;
- a time-bound bundle or next-order incentive that expires before month 1 closes;
- a reminder before the first month ends with a relevant, easy repeat basket.

**How to measure.** Randomise eligible first-time buyers to the journey vs business-as-usual holdout. Primary metric: incremental month-2 retention and the share of month-0 customers placing a second order within 30 days. Guardrails: margin after incentive and 60-day revenue per customer.

**Caveats.** This is an association: customers with higher intent may self-select into a second order. Wholesale accounts order more often by nature, and the effect may partly reflect customer type. The pilot must separate the behavioural effect from that mix.

---

## Insight 2 — Treat Q4 cohorts with a January activation sprint

**Kicker:** Seasonal cohort playbook · **Status:** schedule before next Q4

**Thesis.** Holiday-season acquisition cohorts retain far worse by month 2 than cohorts acquired in the rest of the year. Their month-2 measurement falls in January–February, when attention and budgets reset.

**Evidence (mature cohorts observed through month 2).**

| Group | Cohorts | Customers | Active in month 2 | Month-2 retention |
|---|---:|---:|---:|---:|
| Q4 2010 (Oct, Nov, Dec) | 3 | 778 | 89 | **11.4%** |
| All other mature cohorts | 20 | 4,881 | 1,228 | **25.2%** |

Q4 2010 month by month:

| Cohort | Customers | Active in month 2 | Month-2 retention |
|---|---:|---:|---:|
| Oct 2010 | 377 | 55 | 14.6% |
| Nov 2010 | 325 | 30 | 9.2% |
| Dec 2010 | 76 | 4 | 5.3% |
| **Q4 2010** | **778** | **89** | **11.4%** |

**Action.** Pre-build a January onboarding and win-back sequence for Q4 first-time buyers:

- hold budget for early January rather than spending it all in November/December;
- January-relevant offers, category discovery and a second-order incentive;
- a specific play for December first-time buyers (highest drop-off: 5.3% at month 2), with the January onboarding journey starting immediately after acquisition.

**How to measure.** Track Q4 2011 and future Q4 cohorts' month-2 retention against the 11.4% Q4 2010 baseline and the 25.2% non-Q4 baseline, with a holdout on the January sprint. Also monitor whether Q4 cohort quality differs (e.g. share of single-order buyers).

**Caveats.** Q4 cohorts may differ in customer mix (gift buyers, one-off seasonal shoppers, wholesale timing). A single Q4 2010 pre-period is not proof of seasonality; Q4 2011 M2 matures in early 2012, outside the data window, so validation needs future data.

---

## Insight 3 — Match onboarding to first-basket value

**Kicker:** Value-tiered onboarding · **Status:** pilot in the UK

**Thesis.** Higher first-month spend is associated with stronger month-2 retention, so a single retention playbook leaves low-value first orders behind. The biggest absolute opportunity sits in the UK core market.

**Evidence (month-2-eligible customers, n = 5,659; quartiles computed within each cohort).**

| First-month spend quartile | Customers | Avg month-0 spend | Month-2 retention |
|---|---:|---:|---:|
| Q1 lowest | 1,424 | £119.82 | **14.6%** |
| Q2 | 1,411 | £246.45 | **20.3%** |
| Q3 | 1,404 | £392.51 | **25.6%** |
| Q4 highest | 1,420 | £1,301.81 | **32.6%** |

Market context (full cleaned data):

| Market | Customers | Share of customers | Share of revenue | Month-2 retention |
|---|---:|---:|---:|---:|
| United Kingdom | 5,350 | 91.0% | 82.8% | **23.2%** |
| Germany | 107 | 1.8% | 2.4% | 35.3% |
| France | 95 | 1.6% | 2.0% | 31.8% |

The UK is 91.0% of customers and 82.8% of revenue, so a two-point UK improvement moves far more customers than matching Germany's rate elsewhere. Germany and France show higher month-2 rates but on small bases (107 and 95 customers) and different customer mixes.

**Action.** Tier onboarding by first-month spend:

- **Lowest spend / single low-value first order:** a low-threshold second-purchase offer with clear next-step product recommendations, reducing the barrier to a second order.
- **Mid-tier:** curated bundles and replenishment reminders.
- **High-value buyers:** personal follow-up, account management where appropriate, and early access / priority service.
- **Pilot in the UK**, where the absolute number of at-risk customers is largest.

**How to measure.** Randomise first-time UK buyers within each spend tier to tiered onboarding vs the current journey. Primary metrics: month-2 retention and 60-day revenue per customer by tier; guardrails: incentive cost and margin. Compare against the tier baselines above (14.6% / 20.3% / 25.6% / 32.6%).

**Caveats.** Spend tier correlates with customer type (wholesale vs retail) and intent; it is not causal. Within-cohort quartiles remove seasonality and cohort-mix distortion, but not unobserved differences between customers. Germany, France and other small markets have fewer than 30–110 customers, so their rates are directional.

---

## Context: retention is concentrated by value

- **The top 5% of customers by revenue generate 52.0% of revenue; the top 10% generate 63.9%.** EIRE alone has 5 customers but 567 orders and £616,571 revenue.
- **Returning customers drive most of the business:** 82.6% of revenue and 77.0% of active customer-months come from customers past their first purchase month. Active returning customers buy again the next month at 41.9%, vs 23.1% for new customers.
- **37 of 41 markets have fewer than 30 customers**, so cross-market comparisons outside the UK, Germany and France should be treated as directional.

This is why the three plays focus on the first 60 days: the gap between new and returning behaviour is largest early, and a small improvement in month-2 retention compounds across a base where a tiny share of customers carries most of the revenue.

---

## Definitions and limitations

Definitions (cohort, M0/M1/M2, retention, revenue retention, historical vs same-age LTV, new vs returning) and the full limitations list — historical LTV is not prediction, same-age comparison, dropped-not-netted cancellations, left-censored Dec 2009, small-sample markets, seasonality and correlation vs causation — are documented in [`methodology.md`](methodology.md). Key caveats for these insights:

- **Historical LTV is not a forecast.** Dec 2009 is left-censored and older cohorts have had more time to spend; the same-age M12 comparison (13 eligible cohorts) is the fair cohort ranking.
- **Dropped cancellations are not netted**, so revenue can be overstated for returned goods.
- **Correlation is not causation.** Every action above needs a holdout test before being scaled.

## Reproduce

```powershell
.\.venv\Scripts\python.exe scripts\build_notebook.py   # recomputes evidence and asserts the figures above
.\.venv\Scripts\python.exe -m pytest -q               # includes evidence-vs-narrative checks
```

The same three insights appear in the app's **Insights & data** tab and in Section 7 of [`cohort_analysis.ipynb`](../notebooks/cohort_analysis.ipynb).
