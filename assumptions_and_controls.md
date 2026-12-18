# Data Governance, Controls & Modeling Assumptions

## 1. Synthetic Data Disclosure
Because real card-network transaction data is proprietary and restricted, this platform uses a reproducible 6-table synthetic closed-loop dataset (1,000 merchants, 5,000 cardholders, ~105,000 transactions over 6 months).
* **Elevated Fraud Prevalence (~6.5%):** Real payment networks typically experience <1% fraud. Synthetic fraud density is intentionally elevated so ML anomaly calibration, 3-Strike trajectories, and threshold trade-off curves can be meaningfully stress-tested.
* **Hard-Negative Traps:** 3,000 legitimate festival heavy-discount and bulk high-ticket orders are injected specifically to measure False Positive / Insult Rate.

## 2. PII Protection & Responsible AI
* **Zero Raw PII Storage:** Cardholder names, mobile numbers, emails, and merchant GSTINs/phones are irreversibly masked using salted SHA-256 hashing before storage.
* **Automated DQ Gate (dq_checks.py):** Verifies automated checks across Primary Keys, Foreign Keys, temporal ordering, mathematical price-discount consistency, and regex scans confirming zero raw email/phone leaks.
* **Responsible GenAI Boundary:** The GenAI Investigation Copilot receives only anonymized behavioral metrics and numeric risk flags — never personal identifiers.

## 3. Financial Simulation Assumptions
* **Blended MDR:** Configurable in UI (default 2.5%).
* **Loss Recovery on Flagged Fraud:** Default 85% (reflects prevented payouts/escrow holds).
* **Merchant Defamation & Churn Protection:** Yellow-lane Module 1 applies a 3-Strike Warning/Reserve policy (1st offense warning + payout clear; 2nd offense 20% rolling reserve) so genuine small merchants are not wrongly starved of working capital.
