# Closed-Loop Merchant Financial Crime & Risk Intelligence Platform

An end-to-end **Merchant Acquiring & Card Issuing (Closed-Loop) Financial Crime Analytics** platform built to solve the core payment-network trade-off: **maximizing fraud prevention while minimizing customer/merchant friction (Insult Rate) and protecting MDR revenue.**

## Business Problems Solved

### Module 1: Cash-Out Collusion Defense (*"Upload Bill to Settle"*)
* **Closed-Loop Signals:** Combines cardholder credit stress (>=82% utilization, minimum-due history, billing due-date kiting) with merchant signals (round/threshold amounts like Rs. 50,000 / Rs. 49,500, peer category ticket mismatch, repeat same-card swipes).
* **Dual-Sided Enforcement:**
  * **Valid GST Bill Uploaded (within 24h):** Settles as a normal purchase (45-day interest-free period + reward points preserved).
  * **No Bill / Fake Bill:** Cardholder transaction converts to **Cash Advance** (Day-1 interest + fee + points clawback), while Merchant triggers a fair **3-Strike Policy** (1st Yellow = Warning + Payout Clear + Watchlist to avoid defamation; 2nd Yellow = 80/20 Rolling Reserve; Red Lane = Strict Hold).

### Module 2: Heavy Discount & Non-Delivery Scam Defense (*"Verify Delivery + 6-Hr Auto-Release"*)
* **Signals:** Category margin mismatch (e.g., 50%+ off electronics), off-season isolated discounting vs. peer median, long shipping promises, weak external footprint (new domain, few reviews), and distressed merchant "fire sale" spikes.
* **Selective Escrow:** Trusted seasonal sales clear on normal T+1. High-risk discount orders hold payout until **Verified Courier Delivery + PIN Match + Customer OTP**, then **auto-release after 6 hours** if no issue is raised (with a 36-hr fallback for non-OTP doorstep drops and a Trust Score upgrade loop).

## Tech Stack & Architecture
* **Data Generation & Governance:** Python (NumPy, Pandas), SHA-256 PII masking, automated DQ checks (`01_data_gen/`).
* **Scalable Feature Engineering:** PySpark distributed rolling 30-day windows & peer-group percentiles (`02_pyspark_pipeline/`).
* **Cloud SQL Logic:** BigQuery Standard SQL views (`03_bigquery_sql/`) + live runnable DuckDB SQL console inside the web app.
* **Hybrid ML Risk Scoring:** Domain rule engine blended with Unsupervised **Isolation Forest** anomaly detection (`04_ml_and_simulation/`).
* **Live Decisioning & GenAI App:** Streamlit + Plotly + Gemini API Investigation Copilot with zero-downtime template fallback (`app.py`).
* **Executive BI Exports:** Pre-aggregated tables ready for Tableau Public (`tableau_exports/`).

## Run Locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
