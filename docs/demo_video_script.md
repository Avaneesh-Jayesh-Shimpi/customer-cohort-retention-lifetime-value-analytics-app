# 2-minute demo video script

**Status: not recorded yet.** The script and shot list below are ready, but the build environment has no screen-recording or voice assets, so the video itself is still to be captured. Once recorded, upload it (YouTube unlisted / Loom / Google Drive) and replace the placeholder in the README's **Demo video** section.

- **Target length:** 2:00 (hard stop at 2:10).
- **Resolution:** 1920×1080 (or 1440×900 scaled to 1080p), browser zoom 100%, clean Chrome profile, bookmarks bar hidden.
- **App state to start:** fresh `streamlit run app.py`, full dataset defaults, **Retention heatmaps** tab active, reset filters clicked, mouse cursor visible but moved out of the way.
- **Tone:** confident, plain English, numbers over adjectives. No jargon without a one-line translation.

---

## Preparation checklist

1. Start the app and wait for the page to finish loading (`http://localhost:8501`).
2. Check the default view shows: 25 monthly cohorts · 5,878 customers · 36,969 orders · £17.37M revenue; KPI row with £2,956 / £470 / 6.3× / 23.1% / **23.3%** / 72.4%.
3. Close the sidebar date pickers and any Streamlit toolbar menus. Do not show browser tabs with credentials or personal data.
4. Have a second browser tab ready with the repository open at `README.md` (optional for the closing shot).
5. Do a 15-second test recording to check frame rate and voice level.

---

## Shot list and voiceover

### 0:00 – 0:15 · Hook and context (15s)

**Visual:** App hero at top of page. Slow scroll from the title "Cohort retention & lifetime value" to the KPI cards. Cursor highlights the Month-2 retention card.

**Voiceover:**
> "This is Online Retail II: two years of orders from a UK-based online gift retailer — over a million raw transaction rows. I cleaned it down to thirty-seven thousand orders from five thousand eight hundred and seventy-eight customers, and built a dashboard that answers one question: how many customers come back after they first buy?"

### 0:15 – 0:35 · Headline numbers (20s)

**Visual:** Keep KPI row in frame. Hover/indicate each card in order: Historical LTV £2,956 → AOV £470 → Orders/customer 6.3× → Month-1 23.1% → Month-2 **23.3%** → Repeat rate 72.4%.

**Voiceover:**
> "Here's the headline. Average historical LTV is two thousand nine hundred and fifty-six pounds, average order value four hundred and seventy, and customers order six point three times on average. Only twenty-three point one percent of new customers buy again the next month, and twenty-three point three percent are active in month two. Yet seventy-two percent eventually place another order. So the gap is not lifetime value — it's the first sixty days."

### 0:35 – 0:55 · Customer and revenue heat maps (20s)

**Visual:** Scroll slightly to the Customer retention heat map. Pointer moves across a few rows: Dec 2009 · 955 → M1 35%, M2 33% → age out to M24. Then scroll to the Revenue retention card and hover one cell above 100% (e.g. May 2011 M7 330%).

**Voiceover:**
> "Each row is an acquisition cohort — customers grouped by their first purchase month — and each column is months since that first purchase. Month zero is always one hundred percent. Blank cells are months the cohort hasn't reached yet. On the right, revenue retention tells you how much of the first-month revenue comes back. It can exceed one hundred percent because a few returning wholesale accounts can outspend the whole acquisition month."

### 0:55 – 1:15 · Retention curves and filter interaction (20s)

**Visual:** Click **Retention curves** tab. Show the weighted average and three cohort lines; point at the dotted Month 2 line. Then open the sidebar **Markets** multiselect, pick `Germany`, show the view re-render around Germany, then click **Reset filters**.

**Voiceover:**
> "The curves tab overlays selected cohorts against the cohort-size-weighted average. The dotted line is month two, where the written insights focus. Filters rebuild everything: pick Germany and cohorts are recalculated from each customer's first purchase inside that market and date window — not just filtered from the global cohorts. Reset puts us back to all forty-one markets."

### 1:15 – 1:35 · Same-age LTV comparison (20s)

**Visual:** Click **Cohort LTV** tab. Show the Fair comparison slider at M12, the four mini cards (Best £5,317 Dec 2009 · Lowest £824 Dec 2010 · Median £1,318 · Historical £2,956) and the trajectory chart. Then scroll to the LTV table, pointing at the M12 column and the em dashes for younger cohorts.

**Voiceover:**
> "Because older cohorts have had more time to spend, historical LTV flatters them. So the LTV tab compares cohorts at the same age. At month twelve, thirteen cohorts are eligible. December 2009 is best at five thousand three hundred and seventeen pounds per customer; December 2010 is lowest at eight hundred and twenty-four. The table keeps both historical LTV and same-age LTV side by side, with dashes for cohorts that haven't reached the comparison age yet."

### 1:35 – 1:50 · Segments: country and new vs returning (15s)

**Visual:** Click **Segments** tab. Briefly show the country bar chart (Germany 35.3%, France 31.8%, UK 23.2%). Click **New vs returning** and show the two charts: next-month retention (new 23.1% vs returning 41.9%) and the revenue mix (returning 82.6% of revenue).

**Voiceover:**
> "Segments show where retention is strongest. Germany and France retain better at month two than the UK — though the UK is ninety-one percent of customers, so that's where the absolute opportunity is. New customers retain at twenty-three percent next month versus forty-two percent for returning buyers, and returning customers drive eighty-three percent of revenue."

### 1:50 – 2:10 · Three insights and close (20s)

**Visual:** Click **Insights & data** tab. Scroll just enough to show the three numbered insight cards. Then scroll down to the cleaning audit and exports row, hover the "Cohort LTV table" download button, and end on the hero or cards.

**Voiceover:**
> "Three evidence-backed moves. One: customers who place a second order in their first month retain at thirty-nine percent in month two versus twenty percent — so we launch a thirty-day second-purchase journey. Two: Q4 cohorts retain at eleven percent versus twenty-five percent for the rest of the year — so Q4 buyers get a January activation sprint. Three: month-two retention rises from fifteen percent in the lowest first-month spend quartile to thirty-three percent in the highest — so onboarding is tiered by first-basket value. Every insight pairs with a holdout test and a measurement plan. Data quality is audited line by line, and filtered cohort tables download as CSV. Thanks for watching."

---

## Recording and editing notes

- **Screen capture (Windows):** Xbox Game Bar (`Win+G`) or OBS Studio (Display Capture, 1080p 30 fps). Record browser only; do not include the Streamlit terminal.
- **Voice:** record separately in Audacity if possible, then align to the shot list. Keep total voiceover under ~285 words of the ~330 available for 2:00 — pauses are fine.
- **Edits:** add a subtle lower-third with each tab name ("Retention heatmaps", "Cohort LTV", etc.) and zoom-in callouts on 23.3% and £5,317 vs £824. Use a cursor highlight effect for clicks.
- **Captions:** burn in or upload an SRT so the demo works muted. Suggested chapter titles:
  - 0:00 Problem and data
  - 0:15 Headline metrics
  - 0:35 Retention heat maps
  - 0:55 Curves and live filters
  - 1:15 Same-age LTV
  - 1:35 Segments
  - 1:50 Three insights and close
- **Do not show:** API keys, personal browser tabs, local file paths, or the raw dataset archive name beyond mentioning UCI Online Retail II.
- **After upload:** put the URL in the README **Demo video** section and in the repository description.

---

## Short version (30 seconds, for LinkedIn / portfolio)

> "I analysed two years of Online Retail II orders — thirty-seven thousand cleaned orders, nearly six thousand customers. Month-two retention sits at twenty-three point three percent, while seventy-two percent of customers eventually reorder. Using a Streamlit dashboard with cohort heat maps, retention curves and same-age LTV, I identified three plays to lift month-two retention: engineer a second order in the first month, run a January sprint for Q4 cohorts, and tier onboarding by first-basket value."

**Suggested visual:** a 30-second silent screen capture of the heat maps → curves → LTV comparison → insights tab, with on-screen text of the three numbers (23.3%, 1.94×, 14.6% → 32.6%).
