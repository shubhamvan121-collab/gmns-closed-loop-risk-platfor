import json
import re
import pandas as pd

SNAPSHOT_DT = pd.Timestamp("2026-12-17 23:59:59")
DATA_DIR = "data"

merchants = pd.read_parquet(f"{DATA_DIR}/merchants.parquet")
cardholders = pd.read_parquet(f"{DATA_DIR}/cardholders.parquet")
txns = pd.read_parquet(f"{DATA_DIR}/transactions.parquet")
invoices = pd.read_parquet(f"{DATA_DIR}/invoices.parquet")
delivery = pd.read_parquet(f"{DATA_DIR}/delivery_events.parquet")
disputes = pd.read_parquet(f"{DATA_DIR}/disputes_chargebacks.parquet")

checks = []
def add_check(name, passed, detail):
    checks.append({"check": name, "status": "PASS" if passed else "FAIL", "detail": detail})

pk_specs = [
    ("merchants", merchants, "merchant_id"), ("cardholders", cardholders, "cardholder_id"),
    ("transactions", txns, "txn_id"), ("invoices", invoices, "invoice_id"),
    ("delivery_events", delivery, "delivery_id"), ("disputes_chargebacks", disputes, "dispute_id"),
]
for tname, df, pk in pk_specs:
    add_check(f"PK_{tname}.{pk}", int(df[pk].duplicated().sum()) == 0 and int(df[pk].isna().sum()) == 0, f"rows={len(df):,}")

m_set, c_set, t_set = set(merchants["merchant_id"]), set(cardholders["cardholder_id"]), set(txns["txn_id"])
add_check("FK_txns.merchant_id", set(txns["merchant_id"]).issubset(m_set), "OK")
add_check("FK_txns.cardholder_id", set(txns["cardholder_id"]).issubset(c_set), "OK")
add_check("FK_invoices.txn_id", set(invoices["txn_id"]).issubset(t_set), "OK")
add_check("FK_delivery.txn_id", set(delivery["txn_id"]).issubset(t_set), "OK")
add_check("FK_disputes.txn_id", set(disputes["txn_id"]).issubset(t_set), "OK")

add_check("COND_NULL_domain_age_days", int(merchants.loc[merchants["has_website"], "domain_age_days"].isna().sum()) == 0, "OK")
add_check("COND_NULL_shipping_pin_prefix", int(txns.loc[txns["channel"] == "ONLINE", "shipping_pin_prefix"].isna().sum()) == 0, "OK")
add_check("COND_NULL_delivery_ts", int(delivery.loc[delivery["courier_status"].isin(["DELIVERED", "FAKE_DELIVERED_WRONG_PIN"]), "delivery_ts"].isna().sum()) == 0, "OK")

max_err = float((txns["amount_inr"] - txns["list_price_inr"] * (1.0 - txns["discount_pct"] / 100.0)).abs().max())
add_check("MATH_price_discount_consistency", max_err <= 0.15, f"max_diff={max_err:.4f}")
add_check("RANGE_amount_positive", bool((txns["amount_inr"] > 0).all()), "OK")
add_check("RANGE_discount_pct", bool(txns["discount_pct"].between(0, 85).all()), "OK")
add_check("RANGE_card_util_pct", bool(cardholders["credit_util_pct"].between(0, 100).all()), "OK")
add_check("RANGE_merchant_rating", bool(merchants["avg_rating"].between(1, 5).all()), "OK")

add_check("TIME_txn_after_onboarding", int((txns["txn_timestamp"] < txns["merchant_id"].map(merchants.set_index("merchant_id")["onboarding_date"])).sum()) == 0, "OK")
add_check("TIME_txn_not_future", bool((txns["txn_timestamp"] <= SNAPSHOT_DT).all()), "OK")
add_check("TIME_dispute_after_txn", int((disputes["dispute_date"] < disputes["txn_id"].map(txns.set_index("txn_id")["txn_timestamp"].dt.normalize())).sum()) == 0, "OK")

email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
phone_re = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")
pii_hits = 0
for _, df, _ in pk_specs:
    for col in [c for c in df.select_dtypes(include=["object", "string"]).columns if "hash" not in c]:
        sv = df[col].dropna().astype(str)
        pii_hits += int(sv.str.contains(email_re, regex=True).sum()) + int(sv.str.contains(phone_re, regex=True).sum())
add_check("GOV_no_raw_pii_leaks", pii_hits == 0, f"hits={pii_hits}")

summary = {"snapshot_date": str(SNAPSHOT_DT), "total_checks": len(checks), "passed": sum(c["status"] == "PASS" for c in checks), "failed": sum(c["status"] == "FAIL" for c in checks), "checks": checks}
with open(f"{DATA_DIR}/dq_report.json", "w") as f:
    json.dump(summary, f, indent=2)

pii_notes = {
    "merchant_contact_hash": ("MASKED_PII", "SHA-256 salted hash"),
    "merchant_gstin_hash": ("MASKED_PII", "SHA-256 salted hash"),
    "cardholder_name_hash": ("MASKED_PII", "SHA-256 salted hash"),
    "phone_hash": ("MASKED_PII", "SHA-256 salted hash"),
    "email_hash": ("MASKED_PII", "SHA-256 salted hash"),
    "merchant_archetype_gt": ("EVAL_ONLY", "Ground truth - never model feature"),
    "cardholder_archetype_gt": ("EVAL_ONLY", "Ground truth - never model feature"),
    "is_fraud_gt": ("EVAL_ONLY", "Target label for validation only"),
    "fraud_type_gt": ("EVAL_ONLY", "Fraud typology for validation only"),
    "is_hard_negative_trap": ("EVAL_ONLY", "Genuine festive/bulk trap flag"),
}
dict_rows = []
for tname, df, _ in pk_specs:
    for col in df.columns:
        cls, note = pii_notes.get(col, ("INTERNAL", "Transactional / analytical field"))
        dict_rows.append({"table_name": tname, "column_name": col, "dtype": str(df[col].dtype), "null_pct": round(float(df[col].isna().mean() * 100), 2), "classification": cls, "governance_note": note})
pd.DataFrame(dict_rows).to_csv(f"{DATA_DIR}/data_dictionary.csv", index=False)

print(f"\nDQ CHECKS RESULT: {summary['passed']}/{summary['total_checks']} PASSED (failed={summary['failed']})")
assert summary["failed"] == 0, "DQ check failed!"
