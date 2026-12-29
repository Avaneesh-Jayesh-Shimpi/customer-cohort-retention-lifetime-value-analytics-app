# Deployment guide — Streamlit Community Cloud

**Current status: deployed** at <https://customer-cohort-retention-lifetime-value-analytics-app-magu3eh.streamlit.app/> (Streamlit Community Cloud, main file path `app.py`). The steps below remain as a reference for redeploying or recreating the app, followed by the post-deploy smoke checklist. The demo video is the only remaining guideline deliverable.

---

## Prerequisites

- A GitHub account with permission to create a repository.
- A [Streamlit Community Cloud](https://share.streamlit.io) account (free tier is sufficient).
- This repository, with the cleaned data committed in `data/` (the app only reads `data/cleaned_invoices.csv` and `data/cleaning_report.json` — about 1 MB total; no secrets or environment variables are required).

## Step 1 — Push the repository to GitHub

The project was built on a local branch (`master`) with no remote configured. From the project root:

```powershell
git status                       # confirm the working tree is clean
git remote add origin https://github.com/<your-username>/customer-cohort-retention-ltv.git
git branch -M main
git push -u origin main
```

> `.gitignore` excludes the raw archive (`online+retail+ii.zip`), virtual environments, caches and secrets. Do not commit the raw archive or `.venv`.

Verify the repository contains:

- `app.py`, `assets/`, `.streamlit/config.toml`
- `src/` (analysis modules)
- `data/cleaned_invoices.csv`, `data/cleaned_transactions.parquet`, `data/cleaning_report.json`, `data/exports/`
- `notebooks/cohort_analysis.ipynb`
- `requirements.txt` (runtime dependencies used by Streamlit Cloud)
- `docs/` (screenshots and written documentation)

## Step 2 — Create the Streamlit app

1. Sign in at <https://share.streamlit.io> with GitHub.
2. Click **Create app** → **Deploy a public app from GitHub** (or **Yup, I have an app**).
3. Fill in:
   - **Repository:** `<your-username>/customer-cohort-retention-ltv`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL:** choose a memorable subdomain, e.g. `customer-cohort-ltv` → `https://customer-cohort-ltv.streamlit.app`
4. Click **Deploy**. First build takes 2–4 minutes (installs `requirements.txt`).
5. Open the app and smoke-test it:
   - Default view shows 25 cohorts, 5,878 customers, 36,969 orders, **23.3%** month-2 retention.
   - Change **Markets** to Germany and check the view narrows to 107 customers; click **Reset filters**.
   - Set dates to 1 Nov 2011 – 9 Dec 2011 and confirm the LTV comparison is fixed at M1 with the callout.
   - Set dates to 1 Dec 2011 – 9 Dec 2011 and confirm the comparison is fixed at M0 with no errors.
   - Download the cohort LTV CSV from **Insights & data → Exports**.
   - Open the **Insights & data** tab and confirm the three insight cards render.
6. Copy the live URL into the README's **Live app** section and check `docs/screenshots/01_overview.png` still matches the deployed design.

## Step 3 — Configuration notes

- **Python version:** select **3.11** or **3.12** in Streamlit Cloud's advanced settings if prompted. The app works on Python 3.13 locally; 3.11/3.12 are the safest cloud runtimes.
- **Dependencies:** `requirements.txt` only (pandas, numpy, pyarrow, plotly, streamlit, openpyxl). Dev/notebook tools live in `requirements-dev.txt` and are not installed on Cloud.
- **Secrets:** none required. Do not add any.
- **Theme:** `.streamlit/config.toml` sets the light theme palette. The custom CSS is read from `assets/styles.css` inside `app.py`, so no extra config is needed.
- **Caching:** `app.py` loads and precomputes from `data/cleaned_invoices.csv` with Streamlit caching; filtering and cohort rebuilds are cache-friendly for the small dataset.
- **Memory:** the app dataset is 36,969 rows (≈4 MB CSV); the 512 MB / 1 GB Community Cloud tier is ample.

## Step 4 — (Optional) CI

`.github/workflows/tests.yml` runs `pytest` on every push and pull request to `main`. It does not require the raw archive or network access. If you rename the branch, update the workflow trigger.

## Step 5 — Post-deploy checks

- **App visibility:** make sure the app is public on Streamlit Community Cloud (`Share` → make app public / workspace access) so reviewers are not sent to a `share.streamlit.io` sign-in page.
- **README:** the live URL is already recorded under **Live app** — update it if the app URL changes, and add the demo video URL under **Demo video** once recorded.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `FileNotFoundError: data/cleaned_invoices.csv` | Ensure `data/cleaned_invoices.csv` and `data/cleaning_report.json` are committed (`.gitignore` only excludes raw archives, not `data/*.csv`). |
| `ModuleNotFoundError: src` | Keep **Main file path** as `app.py` at the repository root; `app.py` resolves `src` relative to its own directory. |
| Build fails installing dependencies | Check the Python version (use 3.11/3.12) and redeploy after **Manage app → Reboot**. |
| Blank page or stale UI after changes | Push to GitHub, then choose **Rerun** / **Reboot app** in Streamlit Cloud. |
| Charts fail to render | Confirm `plotly` is in `requirements.txt`; custom charts are returned as `go.Figure` objects, so no extra Plotly frontend package is needed. |
