import json
import os
import shutil
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

os.makedirs("app_data", exist_ok=True)
os.makedirs("tableau_exports", exist_ok=True)

print("Loading PySpark features + Module 1/2 tables...")
df = pd.read_parquet("data_out/pyspark_features.parquet")
invoices = pd.read_parquet("data/invoices.parquet")
delivery = pd.read_parquet("data/delivery_events.parquet")
disputes = pd.read_parquet("data/disputes_chargebacks.parquet")

df = df.merge(
    invoices[[
        "txn_id", "invoice_uploaded", "upload_delay_hours",
        "gstin_valid", "merchant_name_match", "amount_match", "date_match",
        "item_sku_present", "invoice_verification_status",
    ]],
    on="txn_id",
    how="left",
)
df = df.merge(
    delivery[[
        "txn_id", "courier_partner", "courier_status", "actual_delivery_days",
        "pin_code_match", "otp_verified", "issue_raised", "issue_type",
        "hours_to_issue_report", "settlement_window_hours",
        "escrow_outcome_sim", "late_dispute_after_release",
    ]],
    on="txn_id",
    how="left",
)

cb_txns = set(disputes["txn_id"])
df["has_chargeback"] = df["txn_id"].isin(cb_txns).astype(np.int8)

# Module 1: Closed-Loop Cash-Out Rule Score
m1_cat_mismatch = ((df["txn_to_peer_ticket_ratio"] >= 4.0) & (df["amount_inr"] >= 15000)).astype(float)
m1_repeat_card = (df["same_card_merchant_30d_cnt"] >= 2).astype(float)
m1_round_cluster = (df["merchant_30d_round_ratio"] >= 0.18).astype(float)

m1_rule = (
    df["card_stress_flag"] * 28.0
    + df["is_kiting_window"] * 18.0
    + df["is_round_or_thresh"] * 20.0
    + m1_cat_mismatch * 18.0
    + m1_repeat_card * 14.0
    + m1_round_cluster * 12.0
    + (df["card_stress_flag"] * m1_cat_mismatch) * 10.0
    - ((df["historical_trust_score"] >= 82.0) & (df["card_stress_flag"] == 0)).astype(float) * 14.0
)
df["cashout_rule_score"] = np.clip(m1_rule, 0, 100).round(2)

# Module 2: Heavy Discount / Non-Delivery / Fire-Sale Rule Score
is_onl = (df["channel"] == "ONLINE").astype(float)
m2_long_ship = (df["promised_delivery_days"] >= 14).astype(float)
m2_very_long_ship = (df["promised_delivery_days"] >= 25).astype(float)
m2_peer_gap_hi = (df["discount_vs_peer_gap"] >= 20.0).astype(float)
m2_fire_jump = (df["discount_jump_30d"] >= 15.0).astype(float)
m2_festive_trusted_relief = (
    (df["is_festive_season"] == 1)
    & (df["historical_trust_score"] >= 75.0)
    & (df["promised_delivery_days"] <= 10)
    & (df["weak_digital_footprint_flag"] == 0)
).astype(float)

m2_rule = is_onl * (
    df["discount_above_margin_flag"] * 24.0
    + m2_peer_gap_hi * 20.0
    + m2_long_ship * 22.0
    + m2_very_long_ship * 10.0
    + df["weak_digital_footprint_flag"] * 24.0
    + m2_fire_jump * 24.0
    + df["shipping_pin_mismatch_flag"] * 8.0
    - m2_festive_trusted_relief * 28.0
)
df["discount_rule_score"] = np.clip(m2_rule, 0, 100).round(2)

df["primary_risk_module"] = np.where(
    df["cashout_rule_score"] >= df["discount_rule_score"],
    "MODULE_1_CASHOUT",
    "MODULE_2_HEAVY_DISCOUNT",
)
df["rule_risk_score"] = np.maximum(df["cashout_rule_score"], df["discount_rule_score"]).round(2)

# Unsupervised ML Anomaly Score (Isolation Forest)
ml_features = [
    "amount_inr", "discount_pct", "promised_delivery_days", "card_util_at_txn_pct",
    "min_due_only_months_6m", "days_to_due_date", "txn_to_peer_ticket_ratio",
    "discount_vs_peer_gap", "merchant_30d_round_ratio", "same_card_merchant_30d_cnt",
    "merchant_30d_avg_promised_days", "discount_jump_30d",
    "weak_digital_footprint_flag", "historical_trust_score",
]

X = df[ml_features].fillna(0.0).to_numpy(dtype=float)
X_scaled = StandardScaler().fit_transform(X)

print("Training Isolation Forest anomaly model...")
iso = IsolationForest(
    n_estimators=150, max_samples=20000, contamination=0.065, random_state=42, n_jobs=-1
)
iso.fit(X_scaled)
raw_anom = -iso.decision_function(X_scaled)
p1, p99 = np.percentile(raw_anom, [1, 99])
df["ml_anomaly_score"] = np.clip((raw_anom - p1) / max(p99 - p1, 1e-6) * 100.0, 0.0, 100.0).round(2)

df["final_risk_score"] = np.clip(
    0.72 * df["rule_risk_score"] + 0.28 * df["ml_anomaly_score"], 0.0, 100.0
).round(2)

roc_auc = roc_auc_score(df["is_fraud_gt"], df["final_risk_score"])
pr_auc = average_precision_score(df["is_fraud_gt"], df["final_risk_score"])
print(f"Hybrid Risk Score -> ROC-AUC: {roc_auc:.4f} | PR-AUC: {pr_auc:.4f}")

# 3-Lane Routing + Module 1 (3-Strike) + Module 2 (6-Hr Escrow)
YELLOW_TH, RED_TH = 50.0, 80.0
df["risk_lane"] = np.select(
    [df["final_risk_score"] >= RED_TH, df["final_risk_score"] >= YELLOW_TH],
    ["RED", "YELLOW"],
    default="GREEN",
)

df = df.sort_values("txn_timestamp").reset_index(drop=True)
m1_flagged = (df["risk_lane"].isin(["YELLOW", "RED"])) & (df["primary_risk_module"] == "MODULE_1_CASHOUT")
m1_inv_failed = m1_flagged & (df["invoice_verification_status"].isin(["NO_UPLOAD_24H", "FAKE_OR_MISMATCH"]))
df["merchant_strike_num"] = m1_inv_failed.astype(int).groupby(df["merchant_id"]).cumsum()
df.loc[~m1_inv_failed, "merchant_strike_num"] = 0

df["module1_action"] = np.select(
    [
        ~m1_flagged,
        df["invoice_verification_status"] == "VALID_MATCH",
        df["risk_lane"] == "RED",
        df["merchant_strike_num"] == 1,
        df["merchant_strike_num"] >= 2,
    ],
    [
        "NOT_TRIGGERED",
        "BILL_VERIFIED_SETTLE_NORMAL",
        "RED_PAYOUT_HOLD_AND_CASH_ADVANCE",
        "STRIKE_1_WARNING_CLEAR_AND_CASH_ADVANCE",
        "STRIKE_2_PLUS_20PCT_RESERVE_AND_CASH_ADVANCE",
    ],
    default="PENDING_24H_INVOICE",
)

m2_flagged = (
    (df["risk_lane"].isin(["YELLOW", "RED"]))
    & (df["primary_risk_module"] == "MODULE_2_HEAVY_DISCOUNT")
    & (df["channel"] == "ONLINE")
)
df["module2_action"] = np.where(
    ~m2_flagged,
    "NORMAL_T_PLUS_1",
    df["escrow_outcome_sim"].fillna("HOLD_PENDING_DELIVERY"),
)

# Policy Trade-Off Simulator Curve
MDR_RATE = 0.025
OPS_COST_RED = 350.0
OPS_COST_YELLOW = 45.0
CHURN_FACTOR_YELLOW = 0.08
CHURN_FACTOR_RED = 0.35
LOSS_RECOVERY_RATE = 0.85

tradeoff_rows = []
fraud_m = df["is_fraud_gt"] == 1
gen_m = ~fraud_m
trap_m = df["is_hard_negative_trap"] == 1
total_fraud_inr = float(df.loc[fraud_m, "amount_inr"].sum())

for y_th in range(35, 76, 5):
    for r_th in range(max(y_th + 10, 65), 96, 5):
        is_red = df["final_risk_score"] >= r_th
        is_yel = (df["final_risk_score"] >= y_th) & (~is_red)
        is_flag = is_red | is_yel

        caught_fraud_inr = float(df.loc[is_flag & fraud_m, "amount_inr"].sum()) * LOSS_RECOVERY_RATE
        fraud_catch_rate = float((is_flag & fraud_m).sum() / max(fraud_m.sum(), 1) * 100.0)
        insult_rate = float((is_flag & gen_m).sum() / max(gen_m.sum(), 1) * 100.0)
        trap_insult_rate = float((is_flag & trap_m).sum() / max(trap_m.sum(), 1) * 100.0)

        mdr_lost = (
            float(df.loc[is_yel & gen_m, "amount_inr"].sum()) * MDR_RATE * CHURN_FACTOR_YELLOW
            + float(df.loc[is_red & gen_m, "amount_inr"].sum()) * MDR_RATE * CHURN_FACTOR_RED
        )
        ops_cost = float(is_red.sum()) * OPS_COST_RED + float(is_yel.sum()) * OPS_COST_YELLOW
        net_benefit = caught_fraud_inr - mdr_lost - ops_cost

        tradeoff_rows.append({
            "yellow_threshold": int(y_th),
            "red_threshold": int(r_th),
            "green_pct": round(float((~is_flag).mean() * 100), 2),
            "yellow_pct": round(float(is_yel.mean() * 100), 2),
            "red_pct": round(float(is_red.mean() * 100), 2),
            "fraud_catch_rate_pct": round(fraud_catch_rate, 2),
            "insult_rate_pct": round(insult_rate, 2),
            "hard_trap_insult_pct": round(trap_insult_rate, 2),
            "fraud_saved_inr": round(caught_fraud_inr, 2),
            "total_fraud_exposure_inr": round(total_fraud_inr, 2),
            "mdr_lost_inr": round(mdr_lost, 2),
            "ops_cost_inr": round(ops_cost, 2),
            "net_benefit_inr": round(net_benefit, 2),
        })

tradeoff_df = pd.DataFrame(tradeoff_rows)

# Export lightweight artifacts for Streamlit Cloud & Tableau Public
keep_cols = [
    "txn_id", "txn_timestamp", "merchant_id", "merchant_name", "cardholder_id",
    "mcc_category", "city", "channel", "list_price_inr", "discount_pct", "amount_inr",
    "is_festive_season", "promised_delivery_days", "card_util_at_txn_pct",
    "min_due_only_months_6m", "days_to_due_date", "historical_trust_score",
    "domain_age_days", "review_count", "avg_rating",
    "txn_to_peer_ticket_ratio", "discount_vs_peer_gap", "merchant_30d_round_ratio",
    "same_card_merchant_30d_cnt", "discount_jump_30d", "card_stress_flag",
    "is_kiting_window", "is_round_or_thresh", "discount_above_margin_flag",
    "weak_digital_footprint_flag", "cashout_rule_score", "discount_rule_score",
    "ml_anomaly_score", "final_risk_score", "primary_risk_module", "risk_lane",
    "invoice_verification_status", "gstin_valid", "merchant_name_match",
    "amount_match", "date_match", "item_sku_present", "merchant_strike_num",
    "module1_action", "courier_partner", "courier_status", "pin_code_match",
    "otp_verified", "issue_raised", "issue_type", "hours_to_issue_report",
    "settlement_window_hours", "escrow_outcome_sim", "module2_action",
    "has_chargeback", "is_hard_negative_trap", "is_fraud_gt", "fraud_type_gt",
]

df[keep_cols].to_parquet("app_data/scored_transactions.parquet", index=False, compression="gzip")
tradeoff_df.to_csv("app_data/policy_tradeoff_curve.csv", index=False)

df["_is_red"] = (df["risk_lane"] == "RED").astype(int)
df["_is_yel"] = (df["risk_lane"] == "YELLOW").astype(int)
df["_fraud_amt"] = np.where(df["is_fraud_gt"] == 1, df["amount_inr"], 0.0)

merchant_summary = (
    df.groupby(["merchant_id", "merchant_name", "mcc_category", "city", "channel_type"], as_index=False)
    .agg(
        total_txns=("txn_id", "count"),
        total_gmv_inr=("amount_inr", "sum"),
        avg_risk_score=("final_risk_score", "mean"),
        red_txns=("_is_red", "sum"),
        yellow_txns=("_is_yel", "sum"),
        max_strikes=("merchant_strike_num", "max"),
        avg_discount_pct=("discount_pct", "mean"),
        chargeback_cnt=("has_chargeback", "sum"),
        fraud_txns_gt=("is_fraud_gt", "sum"),
        historical_trust_score=("historical_trust_score", "first"),
    )
)
merchant_summary.to_csv("tableau_exports/merchant_risk_summary.csv", index=False)
merchant_summary.to_parquet("app_data/merchant_risk_summary.parquet", index=False)

df["txn_date"] = pd.to_datetime(df["txn_timestamp"]).dt.date
daily_summary = (
    df.groupby(["txn_date", "risk_lane", "primary_risk_module"], as_index=False)
    .agg(
        txn_cnt=("txn_id", "count"),
        gmv_inr=("amount_inr", "sum"),
        fraud_cnt=("is_fraud_gt", "sum"),
        fraud_inr=("_fraud_amt", "sum"),
    )
)
daily_summary.to_csv("tableau_exports/daily_risk_trends.csv", index=False)
tradeoff_df.to_csv("tableau_exports/policy_tradeoff_curve.csv", index=False)

for gfn in ["dq_report.json", "data_dictionary.csv"]:
    if os.path.exists(f"data/{gfn}"):
        shutil.copy(f"data/{gfn}", f"app_data/{gfn}")

default_raw = tradeoff_df[(tradeoff_df["yellow_threshold"] == 50) & (tradeoff_df["red_threshold"] == 80)].iloc[0].to_dict()
default_row = {k: (int(v) if isinstance(v, (np.integer, int)) else float(v)) for k, v in default_raw.items()}

metrics_meta = {
    "roc_auc": round(float(roc_auc), 4),
    "pr_auc": round(float(pr_auc), 4),
    "total_txns": int(len(df)),
    "total_merchants": int(df["merchant_id"].nunique()),
    "total_cardholders": int(df["cardholder_id"].nunique()),
    "default_policy_50_80": default_row,
}
with open("app_data/model_metrics.json", "w") as f:
    json.dump(metrics_meta, f, indent=2)

print("\n=== DEFAULT 3-LANE POLICY (Yellow >= 50, Red >= 80) ===")
for k, v in default_row.items():
    print(f"  {k:26s}: {v}")
print("\n=== LANE DISTRIBUTION (%) ===")
print(df["risk_lane"].value_counts(normalize=True).mul(100).round(2).to_string())
