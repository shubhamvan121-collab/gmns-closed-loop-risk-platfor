import json
import os
import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Closed-Loop Financial Crime & Risk Platform",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.2rem; padding-bottom: 2rem;}
    .metric-badge {
        background: #f0f4f8; border-left: 4px solid #006fcf;
        padding: 0.65rem 1rem; border-radius: 6px; margin-bottom: 0.8rem;
        font-size: 0.9rem; color: #1b2a4a;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def fmt_inr(val: float) -> str:
    sign = "-" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f} L"
    return f"{sign}₹{av:,.0f}"


@st.cache_data
def load_all_data():
def _resolve_repo_file(rel_path: str) -> str:
    base = os.path.basename(rel_path)
    for candidate in (rel_path, base, os.path.join("app_data", base)):
        if os.path.exists(candidate):
            return candidate
    return rel_path


@st.cache_data
def _resolve_repo_file(rel_path: str) -> str:
    base = os.path.basename(rel_path)
    for candidate in (rel_path, base, os.path.join("app_data", base)):
        if os.path.exists(candidate):
            return candidate
    return rel_path


@st.cache_data
def load_all_data():
    scored_path = _resolve_repo_file("app_data/scored_transactions.parquet")
    df = pd.read_parquet(scored_path)
    df["txn_timestamp"] = pd.to_datetime(df["txn_timestamp"])

    merch = pd.read_parquet(_resolve_repo_file("app_data/merchant_risk_summary.parquet"))
    curve = pd.read_csv(_resolve_repo_file("app_data/policy_tradeoff_curve.csv"))

    with open(_resolve_repo_file("app_data/model_metrics.json"), "r") as f:
        metrics = json.load(f)

    dq = {}
    dq_path = _resolve_repo_file("app_data/dq_report.json")
    if os.path.exists(dq_path):
        with open(dq_path, "r") as f:
            dq = json.load(f)

    ddict = pd.DataFrame()
    ddict_path = _resolve_repo_file("app_data/data_dictionary.csv")
    if os.path.exists(ddict_path):
        ddict = pd.read_csv(ddict_path)

    return df, merch, curve, metrics, dq, ddict
def get_gemini_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"]:
            return str(st.secrets["GEMINI_API_KEY"]).strip()
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY", "").strip()


def generate_case_memo(row: pd.Series) -> tuple[str, str]:
    """Generates a 30-second executive investigation memo using ONLY anonymized signals."""
    facts = {
        "txn_id": str(row["txn_id"]),
        "merchant_id": str(row["merchant_id"]),
        "mcc_category": str(row["mcc_category"]),
        "channel": str(row["channel"]),
        "amount_inr": float(row["amount_inr"]),
        "discount_pct": float(row["discount_pct"]),
        "discount_vs_peer_gap": float(row["discount_vs_peer_gap"]),
        "promised_delivery_days": int(row["promised_delivery_days"]),
        "card_util_pct": float(row["card_util_at_txn_pct"]),
        "min_due_months_6m": int(row["min_due_only_months_6m"]),
        "days_to_due_date": int(row["days_to_due_date"]),
        "ticket_to_peer_ratio": float(row["txn_to_peer_ticket_ratio"]),
        "same_card_30d_cnt": int(row["same_card_merchant_30d_cnt"]),
        "merchant_30d_round_ratio": float(row["merchant_30d_round_ratio"]),
        "domain_age_days": None if pd.isna(row["domain_age_days"]) else float(row["domain_age_days"]),
        "historical_trust_score": float(row["historical_trust_score"]),
        "primary_module": str(row["primary_risk_module"]),
        "final_risk_score": float(row["final_risk_score"]),
        "ml_anomaly_score": float(row["ml_anomaly_score"]),
        "invoice_status": None if pd.isna(row["invoice_verification_status"]) else str(row["invoice_verification_status"]),
        "courier_status": None if pd.isna(row["courier_status"]) else str(row["courier_status"]),
        "otp_verified": None if pd.isna(row["otp_verified"]) else bool(row["otp_verified"]),
        "merchant_strike_num": int(row["merchant_strike_num"]),
    }

    prompt = (
        "You are a Senior Financial Crime Risk Analyst at a closed-loop payment network. "
        "Write a crisp 120-word 30-second investigation summary for this Red-Lane 10-minute SLA alert. "
        "Use 3 short sections: (1) Why Flagged (top 3 closed-loop signals), "
        "(2) Recommended Immediate Action (referencing Upload Bill / Cash Advance / 3-Strike OR Selective Escrow / 6-Hr Auto-Release), "
        "and (3) Customer/Merchant Friction Safeguard. Use ONLY the anonymized JSON below:\n"
        + json.dumps(facts, indent=2)
    )

    api_key = get_gemini_key()
    if api_key:
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )
            if getattr(resp, "text", None):
                return resp.text.strip(), "Live Gemini API (Anonymized Payload)"
        except Exception:
            pass

    is_m1 = facts["primary_module"] == "MODULE_1_CASHOUT"
    if is_m1:
        signals = [
            f"Cardholder credit stress at **{facts['card_util_pct']:.1f}% utilization** ({facts['min_due_months_6m']} min-due months in 6M) with **{facts['days_to_due_date']} days** to billing due date.",
            f"Transaction amount **{fmt_inr(facts['amount_inr'])}** is **{facts['ticket_to_peer_ratio']:.1f}x** the peer median for `{facts['mcc_category']}`.",
            f"Merchant 30-day round/threshold swipe ratio is **{facts['merchant_30d_round_ratio']*100:.1f}%** with **{facts['same_card_30d_cnt']}** same-card swipes in 30 days (Hybrid Score: **{facts['final_risk_score']:.1f}/100**).",
        ]
        action = (
            "**Red-Lane Payout Hold** pending 24-hour valid GST Invoice verification. "
            "If invoice fails or times out (`" + str(facts["invoice_status"]) + "`), reclassify cardholder charge to **Cash Advance** "
            "(Day-1 interest + points clawback) and log **Merchant Strike** (current count: `" + str(facts["merchant_strike_num"]) + "`)."
        )
        safeguard = (
            "If merchant uploads a GSTIN + amount + SKU matched invoice within 24 hours, immediately release settlement "
            "and preserve cardholder's 45-day interest-free window to prevent merchant defamation."
        )
    else:
        dom_str = "N/A" if facts["domain_age_days"] is None else f"{facts['domain_age_days']:.0f} days"
        signals = [
            f"Steep discount of **{facts['discount_pct']:.1f}%** — **{facts['discount_vs_peer_gap']:+.1f} pts** above seasonal peer median in `{facts['mcc_category']}`.",
            f"Long promised delivery window (**{facts['promised_delivery_days']} days**) paired with weak/distressed footprint (Domain age: **{dom_str}**, Trust Score: **{facts['historical_trust_score']:.1f}**).",
            f"Courier verification status: **`{facts['courier_status']}`** | OTP Verified: **`{facts['otp_verified']}`** (Hybrid Score: **{facts['final_risk_score']:.1f}/100**).",
        ]
        action = (
            "Maintain **Selective Escrow Hold** until authorized courier API confirms **Delivered + Shipping PIN match + Customer OTP**. "
            "Once verified, start the **6-hour dispute window** before auto-releasing payout."
        )
        safeguard = (
            "If verified delivery completes with zero issue raised in 6 hours, auto-release funds immediately and increment "
            "Merchant Trust Score toward Green-Lane `T+1` graduation."
        )

    memo = (
        f"**1. Why Flagged (Closed-Loop Signals)**\n"
        f"- {signals[0]}\n- {signals[1]}\n- {signals[2]}\n\n"
        f"**2. Recommended Immediate Action (10-Min SLA)**\n"
        f"{action}\n\n"
        f"**3. Friction & Defamation Safeguard**\n"
        f"{safeguard}"
    )
    return memo, "Deterministic Risk Copilot Engine (Zero-PII Fallback)"


# Load data
df, merch_df, curve_df, metrics, dq_report, ddict_df = load_all_data()

# Sidebar controls
with st.sidebar:
    st.title("🛡️ GMNS Risk Studio")
    st.caption("Closed-Loop Merchant Financial Crime & Decisioning Platform")
    st.markdown("---")
    st.subheader("Policy Simulation Controls")
    yellow_th = st.slider("Yellow Lane Threshold (Silent Check)", 35, 75, 50, step=5)
    red_min = max(yellow_th + 10, 65)
    red_th = st.slider("Red Lane Threshold (Strict Hold / 10-Min SLA)", red_min, 95, max(80, red_min), step=5)
    mdr_pct = st.slider("Blended Network MDR (%)", 1.5, 3.5, 2.5, step=0.1)
    loss_rec_pct = st.slider("Caught Fraud Recovery (%)", 60, 95, 85, step=5)
    ops_red_inr = st.slider("Red-Lane Manual Review Cost (₹)", 150, 600, 350, step=50)

    st.markdown("---")
    st.markdown("**Architecture Stack**")
    st.caption("Python • PySpark • BigQuery SQL • DuckDB • Isolation Forest • Streamlit • Gemini API")
    st.caption(f"Hybrid Model ROC-AUC: **{metrics['roc_auc']:.4f}** | PR-AUC: **{metrics['pr_auc']:.4f}**")
    if dq_report:
        st.success(f"Governance DQ: {dq_report['passed']}/{dq_report['total_checks']} PASSED | PII Hashed")

# Real-time vectorized policy metrics
scores = df["final_risk_score"].to_numpy()
amounts = df["amount_inr"].to_numpy()
is_fraud = (df["is_fraud_gt"].to_numpy() == 1)
is_gen = ~is_fraud
is_trap = (df["is_hard_negative_trap"].to_numpy() == 1)

is_red = scores >= red_th
is_yel = (scores >= yellow_th) & (~is_red)
is_flag = is_red | is_yel

fraud_saved_inr = float(amounts[is_flag & is_fraud].sum()) * (loss_rec_pct / 100.0)
fraud_catch_pct = float((is_flag & is_fraud).sum() / max(is_fraud.sum(), 1) * 100.0)
insult_rate_pct = float((is_flag & is_gen).sum() / max(is_gen.sum(), 1) * 100.0)
trap_insult_pct = float((is_flag & is_trap).sum() / max(is_trap.sum(), 1) * 100.0)

mdr_rate = mdr_pct / 100.0
mdr_lost_inr = (
    float(amounts[is_yel & is_gen].sum()) * mdr_rate * 0.08
    + float(amounts[is_red & is_gen].sum()) * mdr_rate * 0.35
)
ops_cost_inr = float(is_red.sum()) * ops_red_inr + float(is_yel.sum()) * 45.0
net_benefit_inr = fraud_saved_inr - mdr_lost_inr - ops_cost_inr

# Hero Header
st.title("🛡️ Closed-Loop Merchant Financial Crime & Risk Intelligence Platform")
st.markdown(
    f"""
    <div class="metric-badge">
    <b>Closed-Loop Dataset:</b> {metrics['total_merchants']:,} Merchants &nbsp;|&nbsp;
    {metrics['total_cardholders']:,} Cardholders &nbsp;|&nbsp;
    {metrics['total_txns']:,} Transactions (6M) &nbsp;|&nbsp;
    <b>PII Governance:</b> SHA-256 Masked &nbsp;|&nbsp;
    <b>Active Policy:</b> Green &lt;{yellow_th} • Yellow {yellow_th}–{red_th-1} • Red &ge;{red_th}
    </div>
    """,
    unsafe_allow_html=True,
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Fraud Loss Prevented", fmt_inr(fraud_saved_inr), f"{fraud_catch_pct:.1f}% Catch Rate")
k2.metric("Net Business Benefit", fmt_inr(net_benefit_inr), f"After MDR ({fmt_inr(mdr_lost_inr)}) & Ops")
k3.metric("Genuine Insult Rate", f"{insult_rate_pct:.2f}%", f"Festive/Bulk Trap: {trap_insult_pct:.1f}%", delta_color="inverse")
k4.metric("Green Lane (Zero Friction)", f"{(~is_flag).mean()*100:.1f}%", f"Red SLA Queue: {is_red.mean()*100:.2f}%")
k5.metric("Hybrid ML ROC-AUC", f"{metrics['roc_auc']:.4f}", f"PR-AUC: {metrics['pr_auc']:.4f}")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 1. Executive Policy Simulator",
    "🧾 2. Module 1: Cash-Out (Upload Bill)",
    "📦 3. Module 2: Discount Escrow (6-Hr)",
    "🤖 4. Red-Lane 10-Min SLA + GenAI",
    "🗄️ 5. Live SQL & Governance",
])

# TAB 1: EXECUTIVE POLICY SIMULATOR
with tab1:
    st.subheader("Fraud Prevention vs. Merchant Friction (MDR Trade-Off)")
    c1, c2 = st.columns([1.25, 1])

    with c1:
        sub_curve = curve_df[curve_df["red_threshold"] == red_th].sort_values("yellow_threshold")
        if sub_curve.empty:
            sub_curve = curve_df.groupby("yellow_threshold", as_index=False).mean(numeric_only=True)
        fig_trade = go.Figure()
        fig_trade.add_trace(go.Scatter(
            x=sub_curve["yellow_threshold"], y=sub_curve["fraud_saved_inr"] / 1e7,
            mode="lines+markers", name="Fraud Prevented (₹ Cr)", line=dict(width=3, color="#006fcf")
        ))
        fig_trade.add_trace(go.Scatter(
            x=sub_curve["yellow_threshold"], y=sub_curve["net_benefit_inr"] / 1e7,
            mode="lines+markers", name="Net Benefit (₹ Cr)", line=dict(width=3, color="#2e7d32")
        ))
        fig_trade.add_trace(go.Scatter(
            x=sub_curve["yellow_threshold"], y=sub_curve["insult_rate_pct"],
            mode="lines+markers", name="Insult Rate (%)", yaxis="y2",
            line=dict(width=2, dash="dot", color="#d32f2f")
        ))
        fig_trade.add_vline(x=yellow_th, line_dash="dash", line_color="#555", annotation_text=f"Selected ({yellow_th})")
        fig_trade.update_layout(
            title=f"Threshold Calibration Curve (Red Lane Fixed @ {red_th})",
            xaxis_title="Yellow Lane Risk Score Threshold",
            yaxis=dict(title="INR (Crores)"),
            yaxis2=dict(title="Insult Rate (%)", overlaying="y", side="right"),
            legend=dict(orientation="h", y=-0.22),
            height=390,
            margin=dict(t=45, b=60, l=20, r=20),
        )
        st.plotly_chart(fig_trade, use_container_width=True)

    with c2:
        lane_summary = pd.DataFrame({
            "Lane": ["Green (Instant T+1)", "Yellow (Silent Proof/Escrow)", "Red (Strict Hold + 10m SLA)"],
            "Transactions": [int((~is_flag).sum()), int(is_yel.sum()), int(is_red.sum())],
            "Fraud Caught": [
                int(((~is_flag) & is_fraud).sum()),
                int((is_yel & is_fraud).sum()),
                int((is_red & is_fraud).sum()),
            ],
            "GMV (₹ Cr)": [
                round(float(amounts[~is_flag].sum()) / 1e7, 2),
                round(float(amounts[is_yel].sum()) / 1e7, 2),
                round(float(amounts[is_red].sum()) / 1e7, 2),
            ],
        })
        fig_lane = px.bar(
            lane_summary,
            x="Lane",
            y="Fraud Caught",
            color="Lane",
            text="Fraud Caught",
            color_discrete_sequence=["#2e7d32", "#f9a825", "#c62828"],
            title="Fraud Distribution Across 3 Dynamic Lanes",
            height=390,
        )
        fig_lane.update_layout(showlegend=False, margin=dict(t=45, b=40, l=20, r=20))
        st.plotly_chart(fig_lane, use_container_width=True)

    tmp_cat = df[["mcc_category", "amount_inr", "final_risk_score", "discount_pct"]].copy()
    tmp_cat["fraud_amt_inr"] = np.where(is_fraud, amounts, 0.0)
    cat_agg = (
        tmp_cat.groupby("mcc_category", as_index=False)
        .agg(
            total_gmv_cr=("amount_inr", lambda s: round(float(s.sum()) / 1e7, 2)),
            fraud_exposure_lakh=("fraud_amt_inr", lambda s: round(float(s.sum()) / 1e5, 1)),
            avg_risk_score=("final_risk_score", "mean"),
        )
        .sort_values("fraud_exposure_lakh", ascending=False)
    )
    fig_cat = px.bar(
        cat_agg,
        x="mcc_category",
        y="fraud_exposure_lakh",
        color="avg_risk_score",
        color_continuous_scale="RdYlGn_r",
        title="Category-Wise Fraud Exposure (₹ Lakhs) Colored by Avg Hybrid Risk Score",
        labels={"mcc_category": "Merchant Category", "fraud_exposure_lakh": "Fraud Exposure (₹ Lakhs)", "avg_risk_score": "Avg Risk"},
        height=340,
    )
    fig_cat.update_layout(margin=dict(t=45, b=40, l=20, r=20))
    st.plotly_chart(fig_cat, use_container_width=True)

# TAB 2: MODULE 1 — CASH-OUT COLLUSION
with tab2:
    st.subheader("Module 1: Closed-Loop Cash-Out Defense — 'Upload Bill to Settle' + 3-Strike Policy")
    st.info(
        "**Business Policy:** When closed-loop signals flag a potential Cash-Out swipe, both parties receive a 24-hour GST Invoice request. "
        "**Valid Bill** → Normal purchase settlement. **No/Fake Bill** → Cardholder converts to **Cash Advance** (Day-1 interest + points clawback) "
        "and Merchant triggers **3-Strike Defamation-Safe Enforcement** (Strike 1 Yellow = Formal Warning + Clear + Watchlist; Strike 2+ = 20% Rolling Reserve; Red Lane = Strict Hold)."
    )

    m1_cases = df[(df["primary_risk_module"] == "MODULE_1_CASHOUT") & (df["final_risk_score"] >= 50)].sort_values(
        "final_risk_score", ascending=False
    ).head(150)

    col_left, col_right = st.columns([1.05, 1.25])
    with col_left:
        st.markdown("#### 1. Select Flagged Cash-Out Transaction")
        case_labels = [
            f"{r.txn_id} | {r.merchant_name} | {fmt_inr(r.amount_inr)} | Score {r.final_risk_score:.0f} ({r.risk_lane})"
            for r in m1_cases.itertuples()
        ]
        pick_idx = st.selectbox("Active Cash-Out Alert Queue", range(len(case_labels)), format_func=lambda i: case_labels[i])
        sel_m1 = m1_cases.iloc[pick_idx]

        s1, s2, s3 = st.columns(3)
        s1.metric("Swipe Amount", fmt_inr(float(sel_m1["amount_inr"])), f"{sel_m1['txn_to_peer_ticket_ratio']:.1f}x peer median")
        s2.metric("Card Utilization", f"{sel_m1['card_util_at_txn_pct']:.1f}%", f"{int(sel_m1['days_to_due_date'])}d to due date")
        s3.metric("Hybrid Risk Score", f"{sel_m1['final_risk_score']:.1f}/100", f"Lane: {sel_m1['risk_lane']}")

        st.markdown("**1-Click Recruiter Invoice Scenarios:**")
        if "m1_demo_mode" not in st.session_state:
            st.session_state["m1_demo_mode"] = "VALID"
        b1, b2, b3 = st.columns(3)
        if b1.button("✅ Valid GST Bill", use_container_width=True):
            st.session_state["m1_demo_mode"] = "VALID"
        if b2.button("❌ Fake / Mismatch", use_container_width=True):
            st.session_state["m1_demo_mode"] = "FAKE"
        if b3.button("⏱️ No Bill (24h)", use_container_width=True):
            st.session_state["m1_demo_mode"] = "TIMEOUT"

        strike_sim = st.radio(
            "Simulate Merchant Prior Strike / Lane Context",
            ["1st Time (Yellow Lane)", "2nd Time Repeat (Yellow Lane)", "Red Lane (Extreme Cash-Out)"],
            index=2 if sel_m1["risk_lane"] == "RED" else 0,
            horizontal=True,
        )

    with col_right:
        st.markdown("#### 2. Automated Invoice Verifier & Dual-Sided Decision")
        mode = st.session_state["m1_demo_mode"]

        if mode == "VALID":
            checks_df = pd.DataFrame({
                "Invoice Verification Field": ["GSTIN Format & Active Status", "Merchant Legal Name Match", "Amount Match (vs. Swipe)", "Invoice Date Match", "Line-Item SKU / HSN Present"],
                "Extracted Status": ["✅ Verified", "✅ Matched", "✅ Matched", "✅ Matched", "✅ Verified"],
            })
            st.table(checks_df)
            st.success(
                "**OUTCOME: BILL VERIFIED — NORMAL SETTLEMENT**\n\n"
                "- **Merchant Action:** Payout cleared normally (`T+1`). Zero friction, zero defamation risk.\n"
                "- **Cardholder Action:** Retains **45-day interest-free period** and full **Membership Rewards points**."
            )
        else:
            reason_txt = "24-Hour Upload Window Expired (No Invoice Provided)" if mode == "TIMEOUT" else "GSTIN Mismatch + Missing Itemized SKU + Altered Amount"
            checks_df = pd.DataFrame({
                "Invoice Verification Field": ["GSTIN Format & Active Status", "Merchant Legal Name Match", "Amount Match (vs. Swipe)", "Invoice Date Match", "Line-Item SKU / HSN Present"],
                "Extracted Status": (
                    ["⏳ Not Uploaded"] * 5 if mode == "TIMEOUT"
                    else ["❌ Invalid GSTIN", "✅ Matched", "❌ ₹12,000 Diff", "✅ Matched", "❌ No SKU Details"]
                ),
            })
            st.table(checks_df)

            if strike_sim == "1st Time (Yellow Lane)":
                merch_act = "**STRIKE 1 — Formal Warning + Payout Cleared + 30-Day Watchlist** *(Prevents accidental loss & PR defamation for first-time genuine SMBs; single-txn cap tightened)*."
                box_fn = st.warning
            elif strike_sim == "2nd Time Repeat (Yellow Lane)":
                merch_act = "**STRIKE 2 — 80% Clear + 20% Rolling Reserve (45 Days)** *(Keeps business running while protecting network against delayed default)*."
                box_fn = st.warning
            else:
                merch_act = "**RED LANE STRICT HOLD — Payout Frozen** *(3+ closed-loop cash-out signals matched; payout blocked until verified proof / Ops clearance)*."
                box_fn = st.error

            box_fn(
                f"**VERIFICATION FAILED:** {reason_txt}\n\n"
                f"- **Cardholder Action (Deterrence):** Transaction reclassified to **CASH ADVANCE** — Day-1 interest (~3.5%/mo), 2.5% Cash Advance fee, **Reward Points Clawback**, and soft compliance warning.\n"
                f"- **Merchant Action:** {merch_act}"
            )

    st.markdown("#### Top Repeat-Offender Merchants (3-Strike Ledger)")
    rep_m = merch_df[merch_df["max_strikes"] >= 1].sort_values(["max_strikes", "avg_risk_score"], ascending=False).head(15)
    st.dataframe(
        rep_m[["merchant_id", "merchant_name", "mcc_category", "city", "total_txns", "red_txns", "max_strikes", "avg_risk_score", "historical_trust_score"]],
        use_container_width=True,
        hide_index=True,
    )

# TAB 3: MODULE 2 — HEAVY DISCOUNT ESCROW
with tab3:
    st.subheader("Module 2: Heavy Discount & Non-Delivery Defense — Selective Escrow + 6-Hr Auto-Release")
    st.info(
        "**Business Policy:** Trusted seasonal sales settle normally (`T+1`). High-risk discounted orders enter **Selective Escrow**: "
        "funds hold until **Authorized Courier API Delivery + Shipping PIN Match + Customer OTP**, followed by a **6-hour dispute window** "
        "(auto-release + Trust Score upgrade if no issue raised; **36-hour fallback** if non-OTP doorstep drop)."
    )

    m2_flagged = df[df["module2_action"] != "NORMAL_T_PLUS_1"]
    e1, e2, e3, e4 = st.columns(4)
    clean_6h = int((m2_flagged["module2_action"] == "CLEAN_RELEASE_6H").sum())
    freeze_cnt = int(m2_flagged["module2_action"].isin(["FREEZE_DISPUTE", "FREEZE_DISPUTE_FALLBACK"]).sum())
    hold_cnt = int(m2_flagged["module2_action"].isin(["HOLD_PENDING_DELIVERY", "HOLD_PIN_MISMATCH"]).sum())
    blocked_inr = float(m2_flagged.loc[m2_flagged["module2_action"].isin(["HOLD_PENDING_DELIVERY", "HOLD_PIN_MISMATCH", "FREEZE_DISPUTE", "FREEZE_DISPUTE_FALLBACK"]), "amount_inr"].sum())

    e1.metric("Orders in Selective Escrow", f"{len(m2_flagged):,}")
    e2.metric("6-Hr Clean Auto-Releases", f"{clean_6h:,}", "Trust Score Upgraded ↑")
    e3.metric("Disputes Frozen In-Window", f"{freeze_cnt:,}", "Empty Box / Wrong Item Caught")
    e4.metric("Non-Delivery / Dispute Held", fmt_inr(blocked_inr), f"{hold_cnt:,} Unverified/PIN Holds")

    st.markdown("#### Interactive 6-Hour Post-Delivery State Machine Simulator")
    esc_sc = st.radio(
        "Test Escrow Outcome Scenario:",
        [
            "📦 Verified OTP Delivery + No Issue in 6 Hrs",
            "🚨 Verified Delivery + Empty Box Reported at Hr 2.5",
            "🚪 Non-OTP Guard / Doorstep Drop",
            "🛑 No Courier Pickup Scan / Wrong PIN Delivery",
        ],
        horizontal=True,
    )
    if esc_sc.startswith("📦"):
        st.success("**STATE: `CLEAN_RELEASE_6H`** → 6-hour clock expired with zero customer issues. Payout **auto-released** to merchant bank; **Merchant Trust Score +2.5** (progressing toward Green-Lane `T+1` promotion); order stays silently linked for 30 days in case of late counterfeit claims.")
    elif esc_sc.startswith("🚨"):
        st.error("**STATE: `FREEZE_DISPUTE`** → Customer flagged `EMPTY_BOX` at Hour 2.5 (inside 6-hr window). Auto-release **immediately paused**, payout frozen, and **Ops/Analytical Ticket** opened with Courier API + open-box OTP evidence.")
    elif esc_sc.startswith("🚪"):
        st.warning("**STATE: `FALLBACK_36H_WINDOW`** → Delivered without customer OTP (guard/doorstep drop). System automatically extends dispute buffer from **6 hours → 36 hours** to protect late box-opening customers, then auto-releases if no issue is raised.")
    else:
        st.error("**STATE: `HOLD_PENDING_DELIVERY / PIN_MISMATCH`** → 6-hour timer **NEVER STARTS**. Fake store cannot trigger payout via self-marked delivery or wrong-PIN envelope drops. Chargeback loss prevented before settlement.")

    c_m2a, c_m2b = st.columns([1, 1.4])
    with c_m2a:
        esc_counts = m2_flagged["module2_action"].value_counts().reset_index()
        esc_counts.columns = ["Escrow Outcome", "Orders"]
        fig_esc = px.pie(esc_counts, names="Escrow Outcome", values="Orders", hole=0.45, title="Selective Escrow Outcomes Breakdown")
        fig_esc.update_layout(height=360, margin=dict(t=45, b=20, l=10, r=10))
        st.plotly_chart(fig_esc, use_container_width=True)
    with c_m2b:
        st.markdown("**Live High-Risk Discount Escrow Queue (Top 25)**")
        show_m2 = m2_flagged.sort_values("discount_rule_score", ascending=False).head(25)
        st.dataframe(
            show_m2[[
                "txn_id", "merchant_name", "mcc_category", "amount_inr", "discount_pct",
                "discount_vs_peer_gap", "promised_delivery_days", "courier_status", "otp_verified", "module2_action"
            ]],
            use_container_width=True,
            hide_index=True,
            height=330,
        )

# TAB 4: RED-LANE 10-MIN SLA DESK + GENAI COPILOT
with tab4:
    st.subheader("Red-Lane 10-Minute SLA Investigation Desk + GenAI Risk Copilot")
    st.caption("Responsible AI Control: Only anonymized numerical/behavioral signals are passed to the LLM — zero raw PII ever leaves the governed layer.")

    mod_filter = st.radio("Filter Red-Lane Queue:", ["ALL RED ALERTS", "MODULE_1_CASHOUT", "MODULE_2_HEAVY_DISCOUNT"], horizontal=True)
    red_q = df[df["final_risk_score"] >= red_th].sort_values("final_risk_score", ascending=False)
    if mod_filter != "ALL RED ALERTS":
        red_q = red_q[red_q["primary_risk_module"] == mod_filter]

    if red_q.empty:
        st.warning("No alerts above current Red threshold. Lower the Red Lane threshold in the sidebar.")
    else:
        top_red = red_q.head(100)
        t_labels = [
            f"{r.txn_id} | {r.primary_risk_module} | {r.merchant_name} | {fmt_inr(r.amount_inr)} | Score {r.final_risk_score:.1f}"
            for r in top_red.itertuples()
        ]
        sel_i = st.selectbox("Select Priority 10-Min SLA Ticket", range(len(t_labels)), format_func=lambda i: t_labels[i])
        ticket = top_red.iloc[sel_i]

        tc1, tc2, tc3, tc4 = st.columns(4)
        tc1.metric("Final Hybrid Score", f"{ticket['final_risk_score']:.1f}/100", f"ML Anomaly: {ticket['ml_anomaly_score']:.1f}")
        tc2.metric("Amount", fmt_inr(float(ticket["amount_inr"])), f"Discount: {ticket['discount_pct']:.1f}%")
        tc3.metric("Card Util / Due Gap", f"{ticket['card_util_at_txn_pct']:.1f}%", f"{int(ticket['days_to_due_date'])}d to due")
        tc4.metric("Merchant Trust / Strikes", f"{ticket['historical_trust_score']:.1f}", f"Strikes: {int(ticket['merchant_strike_num'])}")

        if st.button("🤖 Generate 30-Second GenAI Investigation Memo", type="primary"):
            with st.spinner("Analyzing closed-loop anonymized signals..."):
                memo_text, engine_label = generate_case_memo(ticket)
            st.success(f"Generated via: **{engine_label}**")
            st.markdown(memo_text)

        with st.expander("View Anonymized Feature Snapshot for This Alert"):
            snap_cols = [
                "txn_id", "merchant_id", "mcc_category", "channel", "amount_inr", "discount_pct",
                "discount_vs_peer_gap", "promised_delivery_days", "card_util_at_txn_pct",
                "days_to_due_date", "txn_to_peer_ticket_ratio", "same_card_merchant_30d_cnt",
                "merchant_30d_round_ratio", "cashout_rule_score", "discount_rule_score",
                "ml_anomaly_score", "invoice_verification_status", "courier_status", "escrow_outcome_sim",
            ]
            st.dataframe(ticket[snap_cols].to_frame(name="Value"), use_container_width=True)

# TAB 5: LIVE SQL & GOVERNANCE
with tab5:
    st.subheader("Live Interactive SQL Analytics (DuckDB Engine Mirroring BigQuery Views)")
    preset_queries = {
        "1. Top 10 Cash-Out Risk Merchants (3-Strike & Round Ratio)": """SELECT
    merchant_id,
    merchant_name,
    mcc_category,
    COUNT(*) AS flagged_txns,
    ROUND(SUM(amount_inr)/100000, 2) AS exposure_lakhs,
    ROUND(AVG(merchant_30d_round_ratio)*100, 1) AS avg_round_pct,
    MAX(merchant_strike_num) AS max_strikes
FROM scored_txns
WHERE primary_risk_module = 'MODULE_1_CASHOUT' AND final_risk_score >= 50
GROUP BY 1, 2, 3
ORDER BY exposure_lakhs DESC
LIMIT 10;""",
        "2. Module 2 Selective Escrow 6-Hr Auto-Release Breakdown": """SELECT
    module2_action AS escrow_state,
    COUNT(*) AS orders,
    ROUND(SUM(amount_inr)/100000, 2) AS gmv_lakhs,
    ROUND(AVG(discount_pct), 1) AS avg_discount_pct,
    ROUND(AVG(is_fraud_gt)*100, 1) AS true_fraud_rate_pct
FROM scored_txns
WHERE module2_action <> 'NORMAL_T_PLUS_1'
GROUP BY 1
ORDER BY orders DESC;""",
        "3. Hard-Negative Traps (Genuine Festive/Bulk) Insult Rate Check": """SELECT
    CASE WHEN is_hard_negative_trap = 1 THEN 'Genuine Festive/Bulk Trap' ELSE 'Standard Genuine' END AS segment,
    COUNT(*) AS total_txns,
    SUM(CASE WHEN risk_lane IN ('YELLOW', 'RED') THEN 1 ELSE 0 END) AS flagged_txns,
    ROUND(AVG(CASE WHEN risk_lane IN ('YELLOW', 'RED') THEN 1.0 ELSE 0.0 END)*100, 2) AS insult_rate_pct
FROM scored_txns
WHERE is_fraud_gt = 0
GROUP BY 1;""",
        "4. Category Margin & Discount Outlier Exposure": """SELECT
    mcc_category,
    COUNT(*) AS total_txns,
    ROUND(AVG(discount_pct), 1) AS avg_disc_pct,
    ROUND(AVG(final_risk_score), 1) AS avg_risk_score,
    SUM(has_chargeback) AS chargebacks
FROM scored_txns
GROUP BY 1
ORDER BY chargebacks DESC;""",
    }
    q_choice = st.selectbox("Choose Pre-Built Analytical SQL Query:", list(preset_queries.keys()))
    sql_input = st.text_area("SQL Query (Editable — Table name: `scored_txns`)", preset_queries[q_choice], height=175)
    if st.button("▶️ Run Live SQL Query"):
        try:
            con = duckdb.connect(":memory:")
            con.register("scored_txns", df)
            res_df = con.execute(sql_input).fetchdf()
            st.dataframe(res_df, use_container_width=True, hide_index=True)
        except Exception as e:
            st.error(f"SQL Error: {e}")

    st.markdown("---")
    g1, g2 = st.columns(2)
    with g1:
        st.markdown("#### Automated Data Quality & PII Audit (`dq_checks.py`)")
        if dq_report and "checks" in dq_report:
            st.success(f"Snapshot: {dq_report['snapshot_date']} | **{dq_report['passed']}/{dq_report['total_checks']} Checks PASSED** (Failed: {dq_report['failed']})")
            st.dataframe(pd.DataFrame(dq_report["checks"]), use_container_width=True, hide_index=True, height=280)
    with g2:
        st.markdown("#### Governed Data Dictionary & PII Classification")
        if not ddict_df.empty:
            cls_filter = st.multiselect(
                "Filter Classification",
                ddict_df["classification"].unique().tolist(),
                default=ddict_df["classification"].unique().tolist(),
            )
            st.dataframe(
                ddict_df[ddict_df["classification"].isin(cls_filter)],
                use_container_width=True,
                hide_index=True,
                height=240,
            )
