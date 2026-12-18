import hashlib
import os
import numpy as np
import pandas as pd

SEED = 42
rng = np.random.default_rng(SEED)

START_DATE = pd.Timestamp("2026-06-18 00:00:00")
SNAPSHOT_DT = pd.Timestamp("2026-12-17 23:59:59")
TOTAL_WINDOW_SEC = int((SNAPSHOT_DT - START_DATE).total_seconds())
SALT = "gmns_risk_portfolio_v1_salt_2026"

N_MERCHANTS = 1000
N_CARDHOLDERS = 5000
N_BASELINE_TXNS = 95000
N_TRAP_FESTIVE = 2000
N_TRAP_BULK = 1000

os.makedirs("data", exist_ok=True)


def sha256_mask(value: str) -> str:
    return hashlib.sha256(f"{SALT}:{value}".encode("utf-8")).hexdigest()


CITIES = [
    ("Mumbai", "Maharashtra", "400"), ("Delhi", "Delhi", "110"),
    ("Bengaluru", "Karnataka", "560"), ("Hyderabad", "Telangana", "500"),
    ("Pune", "Maharashtra", "411"), ("Chennai", "Tamil Nadu", "600"),
    ("Kolkata", "West Bengal", "700"), ("Ahmedabad", "Gujarat", "380"),
    ("Jaipur", "Rajasthan", "302"), ("Lucknow", "Uttar Pradesh", "226"),
    ("Varanasi", "Uttar Pradesh", "221"), ("Surat", "Gujarat", "395"),
]
CITY_NAMES = [c[0] for c in CITIES]
CITY_TO_STATE = {c[0]: c[1] for c in CITIES}
CITY_TO_PIN = {c[0]: c[2] for c in CITIES}

CATEGORIES = {
    "Kirana & Grocery": (850, 12.0, 0.25, 15.0),
    "Mobile & Accessories": (4500, 10.0, 0.50, 15.0),
    "Electronics & Gadgets": (18000, 12.0, 0.75, 18.0),
    "Hardware & Building": (6500, 18.0, 0.15, 15.0),
    "Apparel & Fashion": (2600, 45.0, 0.65, 60.0),
    "Furniture & Home": (15000, 30.0, 0.55, 35.0),
    "Jewellery & Gold": (25000, 8.0, 0.20, 8.0),
    "Travel & Hospitality": (9000, 20.0, 0.85, 30.0),
    "Restaurant & Cafe": (1100, 25.0, 0.30, 20.0),
    "Stationery & Books": (600, 22.0, 0.35, 20.0),
}
CAT_NAMES = list(CATEGORIES.keys())

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Rohan", "Priya", "Ananya", "Neha", "Kavita",
    "Vikram", "Suresh", "Deepak", "Sneha", "Pooja", "Rahul", "Kiran", "Manish",
]
LAST_NAMES = [
    "Sharma", "Verma", "Singh", "Patel", "Gupta", "Mehta", "Nair", "Reddy",
    "Joshi", "Yadav", "Kulkarni", "Mishra", "Das", "Iyer", "Chauhan", "Bansal",
]

# 1. MERCHANTS
print("1/6 Generating merchants...")
m_archetypes = np.array(
    ["genuine_trusted"] * 700 + ["genuine_new"] * 140 + ["genuine_festive_heavy_disc"] * 40
    + ["fraud_cashout"] * 55 + ["fraud_fake_store_discount"] * 40 + ["fraud_distressed_firesale"] * 25
)
rng.shuffle(m_archetypes)

merchant_rows = []
for i in range(N_MERCHANTS):
    mid = f"M{i + 1:04d}"
    arch = m_archetypes[i]
    city = CITY_NAMES[rng.integers(0, len(CITY_NAMES))]

    if arch == "fraud_cashout":
        mcc = rng.choice(["Kirana & Grocery", "Mobile & Accessories", "Hardware & Building", "Stationery & Books", "Restaurant & Cafe"], p=[0.30, 0.25, 0.20, 0.15, 0.10])
        ch_type = rng.choice(["POS", "OMNICHANNEL"], p=[0.75, 0.25])
        has_web = ch_type == "OMNICHANNEL"
        onboard_days = int(rng.integers(120, 1400))
        domain_age = float(onboard_days) if has_web else np.nan
        avg_rating, review_count, trust_score = round(float(rng.uniform(3.2, 4.4)), 2), int(rng.integers(10, 180)), round(float(rng.uniform(42, 72)), 1)
    elif arch == "fraud_fake_store_discount":
        mcc = rng.choice(["Electronics & Gadgets", "Mobile & Accessories", "Furniture & Home", "Jewellery & Gold", "Apparel & Fashion"], p=[0.35, 0.25, 0.15, 0.10, 0.15])
        ch_type, has_web = "ONLINE", True
        onboard_days = int(rng.integers(15, 75))
        domain_age = float(rng.integers(5, 46))
        avg_rating, review_count, trust_score = round(float(rng.uniform(2.1, 3.8)), 2), int(rng.integers(0, 18)), round(float(rng.uniform(18, 45)), 1)
    elif arch == "fraud_distressed_firesale":
        mcc = rng.choice(["Travel & Hospitality", "Furniture & Home", "Electronics & Gadgets"], p=[0.40, 0.35, 0.25])
        ch_type, has_web = "ONLINE", True
        onboard_days = int(rng.integers(400, 1800))
        domain_age = float(onboard_days)
        avg_rating, review_count, trust_score = round(float(rng.uniform(3.1, 4.2)), 2), int(rng.integers(60, 450)), round(float(rng.uniform(48, 70)), 1)
    elif arch == "genuine_festive_heavy_disc":
        mcc = rng.choice(["Apparel & Fashion", "Electronics & Gadgets", "Furniture & Home"], p=[0.50, 0.25, 0.25])
        ch_type = rng.choice(["ONLINE", "OMNICHANNEL"], p=[0.60, 0.40])
        has_web = True
        onboard_days = int(rng.integers(220, 1800))
        domain_age = float(onboard_days)
        avg_rating, review_count, trust_score = round(float(rng.uniform(4.1, 4.9)), 2), int(rng.integers(150, 2200)), round(float(rng.uniform(76, 95)), 1)
    elif arch == "genuine_new":
        mcc = rng.choice(CAT_NAMES)
        ch_type = rng.choice(["POS", "ONLINE", "OMNICHANNEL"], p=[0.30, 0.40, 0.30])
        has_web = ch_type in ("ONLINE", "OMNICHANNEL")
        onboard_days = int(rng.integers(45, 180))
        domain_age = float(onboard_days) if has_web else np.nan
        avg_rating, review_count, trust_score = round(float(rng.uniform(3.8, 4.7)), 2), int(rng.integers(15, 120)), round(float(rng.uniform(55, 75)), 1)
    else:
        mcc = rng.choice(CAT_NAMES)
        ch_type = rng.choice(["POS", "ONLINE", "OMNICHANNEL"], p=[0.35, 0.35, 0.30])
        has_web = ch_type in ("ONLINE", "OMNICHANNEL")
        onboard_days = int(rng.integers(365, 2200))
        domain_age = float(onboard_days) if has_web else np.nan
        avg_rating, review_count, trust_score = round(float(rng.uniform(4.0, 4.9)), 2), int(rng.integers(80, 2500)), round(float(rng.uniform(72, 97)), 1)

    med_ticket, norm_margin, _, max_disc = CATEGORIES[mcc]
    raw_phone = f"9{rng.integers(100000000, 999999999)}"
    raw_gstin = f"27{chr(65 + i % 26)}ABCP{1000 + i}F1Z{i % 10}"
    merchant_rows.append({
        "merchant_id": mid,
        "merchant_name": f"Merch_{mid}_{mcc.split()[0]}",
        "merchant_contact_hash": sha256_mask(raw_phone),
        "merchant_gstin_hash": sha256_mask(raw_gstin),
        "mcc_category": mcc,
        "city": city,
        "state": CITY_TO_STATE[city],
        "primary_pin_prefix": CITY_TO_PIN[city],
        "channel_type": ch_type,
        "has_website": bool(has_web),
        "onboarding_date": SNAPSHOT_DT.normalize() - pd.Timedelta(days=onboard_days),
        "domain_age_days": domain_age,
        "avg_rating": avg_rating,
        "review_count": review_count,
        "typical_ticket_median": round(float(med_ticket * rng.uniform(0.75, 1.35)), 2),
        "category_normal_margin_pct": norm_margin,
        "category_max_normal_discount_pct": max_disc,
        "historical_trust_score": trust_score,
        "merchant_archetype_gt": arch,
    })

merchants = pd.DataFrame(merchant_rows)

# 2. CARDHOLDERS
print("2/6 Generating cardholders...")
c_archetypes = np.array(
    ["genuine_prime"] * 3700 + ["genuine_high_spender"] * 650
    + ["stressed_cashout"] * 350 + ["genuine_stressed_no_fraud"] * 300
)
rng.shuffle(c_archetypes)

cardholder_rows = []
for i in range(N_CARDHOLDERS):
    cid = f"C{i + 1:05d}"
    arch = c_archetypes[i]
    city = CITY_NAMES[rng.integers(0, len(CITY_NAMES))]
    tier = rng.choice(["Blue", "Gold", "Platinum"], p=[0.45, 0.35, 0.20])
    limit = float(rng.choice([75000, 100000, 150000, 200000] if tier == "Blue" else ([200000, 250000, 300000, 400000] if tier == "Gold" else [400000, 500000, 650000, 800000])))

    if arch == "genuine_prime":
        util, min_due_6m = float(rng.uniform(8.0, 45.0)), int(rng.choice([0, 0, 0, 1]))
    elif arch == "genuine_high_spender":
        util, min_due_6m = float(rng.uniform(48.0, 78.0)), int(rng.choice([0, 1, 1]))
    elif arch == "stressed_cashout":
        util, min_due_6m = float(rng.uniform(84.0, 97.5)), int(rng.integers(2, 7))
    else:
        util, min_due_6m = float(rng.uniform(80.0, 94.0)), int(rng.integers(2, 5))

    raw_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} {i}"
    raw_phone = f"{rng.choice([6, 7, 8, 9])}{rng.integers(100000000, 999999999)}"
    raw_email = f"user.{cid.lower()}@example.invalid"

    cardholder_rows.append({
        "cardholder_id": cid,
        "cardholder_name_hash": sha256_mask(raw_name),
        "phone_hash": sha256_mask(raw_phone),
        "email_hash": sha256_mask(raw_email),
        "city": city,
        "state": CITY_TO_STATE[city],
        "home_pin_prefix": CITY_TO_PIN[city],
        "card_tier": tier,
        "credit_limit_inr": limit,
        "current_balance_inr": round(limit * util / 100.0, 2),
        "credit_util_pct": round(util, 2),
        "min_due_only_months_6m": min_due_6m,
        "billing_due_day": int(rng.choice([3, 5, 8, 10, 12, 15, 18, 20, 22, 25, 27])),
        "tenure_months": int(rng.integers(4, 108)),
        "cardholder_archetype_gt": arch,
    })

cardholders = pd.DataFrame(cardholder_rows)

# Lookups
m_ids = merchants["merchant_id"].to_numpy()
m_mcc = merchants["mcc_category"].to_numpy()
m_chtype = merchants["channel_type"].to_numpy()
m_med = merchants["typical_ticket_median"].to_numpy()
m_max_disc = merchants["category_max_normal_discount_pct"].to_numpy()
m_online_share = np.array([CATEGORIES[c][2] for c in m_mcc])
m_onboard_sec = ((merchants["onboarding_date"] - START_DATE).dt.total_seconds()).to_numpy(dtype=np.int64)

c_ids = cardholders["cardholder_id"].to_numpy()
c_util = cardholders["credit_util_pct"].to_numpy()
c_due = cardholders["billing_due_day"].to_numpy()
c_pin = cardholders["home_pin_prefix"].to_numpy()


def is_festive_mask(ts) -> np.ndarray:
    d = pd.Series(ts).dt.normalize()
    return (
        ((d >= "2026-10-15") & (d <= "2026-11-12"))
        | ((d >= "2026-07-10") & (d <= "2026-07-25"))
        | ((d >= "2026-12-01") & (d <= "2026-12-17"))
    ).to_numpy(dtype=np.int8)


def resolve_channel(m_idx: np.ndarray) -> np.ndarray:
    ctype = m_chtype[m_idx]
    omni_online = rng.random(len(m_idx)) < m_online_share[m_idx]
    return np.where(ctype == "ONLINE", "ONLINE", np.where(ctype == "POS", "POS", np.where(omni_online, "ONLINE", "POS")))


def pick_shipping_pin(c_idx, channels, mismatch_prob=0.03):
    pins = c_pin[c_idx].copy()
    all_pins = np.array(list(CITY_TO_PIN.values()))
    flip = (channels == "ONLINE") & (rng.random(len(c_idx)) < mismatch_prob)
    pins[flip] = rng.choice(all_pins, size=flip.sum())
    return np.where(channels == "ONLINE", pins, None)


def random_ts_after_onboard(m_idx):
    start_s = np.maximum(0, m_onboard_sec[m_idx])
    span = np.maximum(1, TOTAL_WINDOW_SEC - start_s)
    return START_DATE + pd.to_timedelta((rng.random(len(m_idx)) * span).astype(np.int64) + start_s, unit="s")


def make_txn_chunk(m_idx, c_idx, txn_ts, channels, amount_inr, discount_pct, promised_days, util_at_txn, shipping_pin, is_trap, is_fraud, fraud_type):
    disc = np.round(np.clip(discount_pct, 0.0, 85.0), 1)
    amt = np.round(np.maximum(amount_inr, 50.0), 2)
    list_price = np.round(amt / (1.0 - disc / 100.0), 2)
    ts_s = pd.Series(txn_ts).reset_index(drop=True)
    return pd.DataFrame({
        "txn_timestamp": ts_s,
        "merchant_id": m_ids[m_idx],
        "cardholder_id": c_ids[c_idx],
        "channel": channels,
        "list_price_inr": list_price,
        "discount_pct": disc,
        "amount_inr": amt,
        "is_festive_season": is_festive_mask(ts_s),
        "promised_delivery_days": promised_days.astype(np.int32),
        "card_util_at_txn_pct": np.round(np.clip(util_at_txn, 1.0, 99.5), 2),
        "shipping_pin_prefix": shipping_pin,
        "is_hard_negative_trap": np.full(len(m_idx), is_trap, dtype=np.int8),
        "is_fraud_gt": np.full(len(m_idx), is_fraud, dtype=np.int8),
        "fraud_type_gt": np.full(len(m_idx), fraud_type),
    })


idx_trusted = np.where(merchants["merchant_archetype_gt"].isin(["genuine_trusted", "genuine_new"]))[0]
idx_distress = np.where(merchants["merchant_archetype_gt"] == "fraud_distressed_firesale")[0]
idx_fest_merch = np.where(merchants["merchant_archetype_gt"] == "genuine_festive_heavy_disc")[0]
idx_cashout_merch = np.where(merchants["merchant_archetype_gt"] == "fraud_cashout")[0]
idx_fakestore = np.where(merchants["merchant_archetype_gt"] == "fraud_fake_store_discount")[0]
idx_baseline_merch = np.concatenate([idx_trusted, idx_fest_merch, idx_cashout_merch])

idx_c_gen = np.where(cardholders["cardholder_archetype_gt"].isin(["genuine_prime", "genuine_high_spender", "genuine_stressed_no_fraud"]))[0]
idx_c_high_trap = np.where(cardholders["cardholder_archetype_gt"].isin(["genuine_high_spender", "genuine_stressed_no_fraud"]))[0]
idx_c_cashout = np.where(cardholders["cardholder_archetype_gt"] == "stressed_cashout")[0]

# 3. TRANSACTIONS
print("3/6 Generating transactions (Genuine + Traps + Module 1 & 2 Fraud)...")
chunks = []

# 3A Baseline
n = N_BASELINE_TXNS
m_idx, c_idx = rng.choice(idx_baseline_merch, size=n), rng.choice(np.arange(N_CARDHOLDERS), size=n)
ts, ch = random_ts_after_onboard(m_idx), resolve_channel(m_idx)
amt = m_med[m_idx] * rng.lognormal(0.0, 0.55, size=n) + rng.uniform(7, 391, size=n)
fest = is_festive_mask(ts)
disc = np.where(fest == 1, rng.random(n) * m_max_disc[m_idx] * 0.75, rng.random(n) * m_max_disc[m_idx] * 0.35)
disc = np.where((fest == 0) & (rng.random(n) < 0.35), 0.0, disc)
chunks.append(make_txn_chunk(m_idx, c_idx, ts, ch, amt, disc, np.where(ch == "ONLINE", rng.integers(2, 8, size=n), 0), c_util[c_idx] + rng.normal(0, 3.0, size=n), pick_shipping_pin(c_idx, ch, 0.025), 0, 0, "NONE"))

# 3B Trap 1: Festive Heavy Discount
n = N_TRAP_FESTIVE
m_idx, c_idx = rng.choice(idx_fest_merch, size=n), rng.choice(idx_c_gen, size=n)
f1, f2 = int((pd.Timestamp("2026-10-15") - START_DATE).total_seconds()), int((pd.Timestamp("2026-11-12 23:59:59") - START_DATE).total_seconds())
ts, ch = START_DATE + pd.to_timedelta(rng.integers(f1, f2, size=n), unit="s"), np.full(n, "ONLINE")
amt = m_med[m_idx] * rng.uniform(0.6, 2.2, size=n) + rng.uniform(9, 499, size=n)
disc = np.where(m_mcc[m_idx] == "Apparel & Fashion", rng.uniform(42.0, 68.0, size=n), rng.uniform(22.0, 38.0, size=n))
chunks.append(make_txn_chunk(m_idx, c_idx, ts, ch, amt, disc, rng.integers(3, 9, size=n), c_util[c_idx] + rng.normal(0, 2.5, size=n), pick_shipping_pin(c_idx, ch, 0.02), 1, 0, "NONE"))

# 3C Trap 2: Genuine Bulk Orders
n = N_TRAP_BULK
big_merch = np.where(merchants["mcc_category"].isin(["Furniture & Home", "Jewellery & Gold", "Electronics & Gadgets"]) & (merchants["merchant_archetype_gt"] == "genuine_trusted"))[0]
m_idx, c_idx = rng.choice(big_merch, size=n), rng.choice(idx_c_high_trap, size=n)
ts, ch = random_ts_after_onboard(m_idx), resolve_channel(m_idx)
amt = rng.choice([30000, 40000, 50000, 65000, 75000, 100000], size=n).astype(float)
amt = np.where(rng.random(n) < 0.55, amt + rng.integers(120, 4800, size=n), amt)
chunks.append(make_txn_chunk(m_idx, c_idx, ts, ch, amt, rng.uniform(0.0, 10.0, size=n), np.where(ch == "ONLINE", rng.integers(4, 12, size=n), 0), c_util[c_idx] + rng.normal(0, 2.0, size=n), pick_shipping_pin(c_idx, ch, 0.02), 1, 0, "NONE"))

# 3D Module 1: Cash-Out Collusion
co_m, co_c, co_ts, co_ch, co_amt = [], [], [], [], []
round_pool = [20000, 25000, 30000, 40000, 50000, 75000, 80000, 100000, 120000, 150000]
thresh_pool = [48500, 49000, 49500, 49800, 49900, 98500, 99000, 99500]
months_ym = [(2026, 6), (2026, 7), (2026, 8), (2026, 9), (2026, 10), (2026, 11), (2026, 12)]
for cid_i in idx_c_cashout:
    paired_m = rng.choice(idx_cashout_merch, size=int(rng.choice([1, 1, 2])), replace=False)
    due_d = int(c_due[cid_i])
    for _ in range(int(rng.integers(8, 13))):
        mi = int(rng.choice(paired_m))
        m_floor = max(START_DATE, merchants.loc[mi, "onboarding_date"])
        is_kiting = rng.random() < 0.65
        cand_ts = []
        for (yy, mm) in months_ym:
            d_try = pd.Timestamp(yy, mm, due_d) - pd.Timedelta(days=int(rng.integers(0, 4) if is_kiting else rng.integers(5, 25))) + pd.Timedelta(hours=int(rng.integers(11, 22)), minutes=int(rng.integers(0, 59)))
            if m_floor <= d_try <= SNAPSHOT_DT:
                cand_ts.append(d_try)
        if not cand_ts:
            continue
        r = rng.random()
        a_pick = float(rng.choice(round_pool)) if r < 0.45 else (float(rng.choice(thresh_pool)) if r < 0.70 else float(rng.integers(18450, 44870)))
        co_m.append(mi); co_c.append(cid_i); co_ts.append(cand_ts[int(rng.integers(0, len(cand_ts)))])
        co_ch.append("POS" if (m_chtype[mi] == "POS" or rng.random() < 0.80) else "ONLINE"); co_amt.append(a_pick)

co_m, co_c, co_ch, co_amt = np.array(co_m, dtype=np.int32), np.array(co_c, dtype=np.int32), np.array(co_ch), np.array(co_amt, dtype=float)
chunks.append(make_txn_chunk(co_m, co_c, co_ts, co_ch, co_amt, rng.uniform(0.0, 2.0, size=len(co_m)), np.where(co_ch == "ONLINE", rng.integers(1, 5, size=len(co_m)), 0), np.clip(c_util[co_c] + rng.normal(0.5, 2.0, size=len(co_m)), 82.0, 99.5), pick_shipping_pin(co_c, co_ch, 0.10), 0, 1, "CASHOUT_COLLUSION"))

# 3E Module 2A: Fake-Store Heavy Discount
n = 2500
m_idx, c_idx = rng.choice(idx_fakestore, size=n), rng.choice(idx_c_gen, size=n)
ts, ch = random_ts_after_onboard(m_idx), np.full(n, "ONLINE")
disc = np.where(m_mcc[m_idx] == "Apparel & Fashion", rng.uniform(66.0, 82.0, size=n), rng.uniform(42.0, 72.0, size=n))
chunks.append(make_txn_chunk(m_idx, c_idx, ts, ch, rng.uniform(3500.0, 48000.0, size=n), disc, rng.integers(15, 46, size=n), c_util[c_idx] + rng.normal(0, 3.0, size=n), pick_shipping_pin(c_idx, ch, 0.35), 0, 1, "HEAVY_DISCOUNT_SCAM"))

# 3F Module 2B: Distressed Fire-Sale (pre + distress)
n_pre = 1000
m_pre, c_pre = rng.choice(idx_distress, size=n_pre), rng.choice(idx_c_gen, size=n_pre)
pre_end = int((pd.Timestamp("2026-10-19 23:59:59") - START_DATE).total_seconds())
ts_pre, ch_pre = START_DATE + pd.to_timedelta(rng.integers(0, pre_end, size=n_pre), unit="s"), np.full(n_pre, "ONLINE")
chunks.append(make_txn_chunk(m_pre, c_pre, ts_pre, ch_pre, m_med[m_pre] * rng.lognormal(0.0, 0.4, size=n_pre), rng.uniform(0.0, 15.0, size=n_pre), rng.integers(3, 9, size=n_pre), c_util[c_pre] + rng.normal(0, 2.5, size=n_pre), pick_shipping_pin(c_pre, ch_pre, 0.03), 0, 0, "NONE"))

n_fs = 1000
m_fs, c_fs = rng.choice(idx_distress, size=n_fs), rng.choice(idx_c_gen, size=n_fs)
fs_start = int((pd.Timestamp("2026-10-20") - START_DATE).total_seconds())
ts_fs, ch_fs = START_DATE + pd.to_timedelta(rng.integers(fs_start, TOTAL_WINDOW_SEC, size=n_fs), unit="s"), np.full(n_fs, "ONLINE")
chunks.append(make_txn_chunk(m_fs, c_fs, ts_fs, ch_fs, m_med[m_fs] * rng.uniform(0.7, 2.5, size=n_fs), rng.uniform(35.0, 62.0, size=n_fs), rng.integers(25, 61, size=n_fs), c_util[c_fs] + rng.normal(0, 2.5, size=n_fs), pick_shipping_pin(c_fs, ch_fs, 0.06), 0, 1, "DISTRESSED_FIRESALE"))

txns = pd.concat(chunks, ignore_index=True).sort_values("txn_timestamp").reset_index(drop=True)
txns.insert(0, "txn_id", [f"TXN{i:07d}" for i in range(1, len(txns) + 1)])

due_vals = txns["cardholder_id"].map(cardholders.set_index("cardholder_id")["billing_due_day"]).to_numpy(dtype=np.int32)
years, months = txns["txn_timestamp"].dt.year.to_numpy(), txns["txn_timestamp"].dt.month.to_numpy()
curr_due = pd.to_datetime({"year": years, "month": months, "day": due_vals})
next_due = pd.to_datetime({"year": np.where(months == 12, years + 1, years), "month": np.where(months == 12, 1, months + 1), "day": due_vals})
txn_dates = txns["txn_timestamp"].dt.normalize()
txns["days_to_due_date"] = (curr_due.where(curr_due >= txn_dates, next_due) - txn_dates).dt.days.to_numpy(dtype=np.int32)

# 4. INVOICES
print("4/6 Generating invoices...")
inv_src = txns[(txns["amount_inr"] >= 20000) | (txns["fraud_type_gt"] == "CASHOUT_COLLUSION")].reset_index(drop=True)
n_inv = len(inv_src)
is_co = (inv_src["fraud_type_gt"] == "CASHOUT_COLLUSION").to_numpy()
inv_status = np.empty(n_inv, dtype=object)
inv_status[~is_co] = rng.choice(["VALID_MATCH", "NO_UPLOAD_24H", "FAKE_OR_MISMATCH"], size=(~is_co).sum(), p=[0.87, 0.08, 0.05])
inv_status[is_co] = rng.choice(["VALID_MATCH", "NO_UPLOAD_24H", "FAKE_OR_MISMATCH"], size=is_co.sum(), p=[0.12, 0.50, 0.38])

req_ts = (inv_src["txn_timestamp"] + pd.to_timedelta(rng.integers(1, 16, size=n_inv), unit="m")).clip(upper=SNAPSHOT_DT)
uploaded = inv_status != "NO_UPLOAD_24H"
delay_hrs = np.where(uploaded, np.round(rng.uniform(0.3, 21.0, size=n_inv), 2), np.nan)
too_late = uploaded & ((req_ts + pd.to_timedelta(delay_hrs, unit="h")) > SNAPSHOT_DT)
inv_status[too_late], uploaded[too_late], delay_hrs[too_late] = "NO_UPLOAD_24H", False, np.nan

flags = np.tile((inv_status == "VALID_MATCH")[:, None], (1, 5))
for k in np.where(inv_status == "FAKE_OR_MISMATCH")[0]:
    row_f = np.ones(5, dtype=bool)
    row_f[rng.choice(5, size=int(rng.integers(1, 4)), replace=False)] = False
    flags[k] = row_f

invoices = pd.DataFrame({
    "invoice_id": [f"INV{i:06d}" for i in range(1, n_inv + 1)],
    "txn_id": inv_src["txn_id"],
    "invoice_requested_ts": req_ts,
    "invoice_uploaded": uploaded,
    "upload_delay_hours": delay_hrs,
    "gstin_valid": flags[:, 0], "merchant_name_match": flags[:, 1], "amount_match": flags[:, 2],
    "date_match": flags[:, 3], "item_sku_present": flags[:, 4],
    "invoice_verification_status": inv_status,
})

# 5. DELIVERY EVENTS
print("5/6 Generating delivery_events...")
onl = txns[txns["channel"] == "ONLINE"].reset_index(drop=True)
n_onl = len(onl)
ft = onl["fraud_type_gt"].to_numpy()
m_fake, m_fire = ft == "HEAVY_DISCOUNT_SCAM", ft == "DISTRESSED_FIRESALE"
m_gen = ~(m_fake | m_fire)

courier = np.empty(n_onl, dtype=object)
courier[m_gen] = rng.choice(["DELIVERED", "IN_TRANSIT", "FAILED_OR_RTO"], size=m_gen.sum(), p=[0.94, 0.04, 0.02])
courier[m_fake] = rng.choice(["NO_PICKUP_SCAN", "FAKE_DELIVERED_WRONG_PIN", "DELIVERED", "IN_TRANSIT"], size=m_fake.sum(), p=[0.48, 0.27, 0.15, 0.10])
courier[m_fire] = rng.choice(["DELIVERED", "IN_TRANSIT", "NO_PICKUP_SCAN"], size=m_fire.sum(), p=[0.35, 0.40, 0.25])

partner = np.where(courier == "NO_PICKUP_SCAN", "UNVERIFIED_COURIER", rng.choice(["BlueDart", "Delhivery", "DTDC", "XpressBees", "EcomExpress"], size=n_onl))
prom = onl["promised_delivery_days"].to_numpy(dtype=float)
disp_hrs = np.where(courier == "NO_PICKUP_SCAN", np.nan, rng.uniform(4.0, 36.0, size=n_onl))
deliv_days = np.full(n_onl, np.nan)
is_deliv_any = np.isin(courier, ["DELIVERED", "FAKE_DELIVERED_WRONG_PIN"])
deliv_days[m_gen & is_deliv_any] = np.clip(prom[m_gen & is_deliv_any] + rng.normal(-0.5, 1.5, size=(m_gen & is_deliv_any).sum()), 1.0, 14.0)
deliv_days[m_fake & is_deliv_any] = rng.uniform(4.0, 22.0, size=(m_fake & is_deliv_any).sum())
deliv_days[m_fire & is_deliv_any] = prom[m_fire & is_deliv_any] + rng.uniform(8.0, 28.0, size=(m_fire & is_deliv_any).sum())

dispatch_ts = onl["txn_timestamp"] + pd.to_timedelta(disp_hrs, unit="h")
delivery_ts = dispatch_ts + pd.to_timedelta(deliv_days, unit="D")
future_disp = (~pd.isna(dispatch_ts)) & (dispatch_ts > SNAPSHOT_DT)
future_deliv = (~pd.isna(delivery_ts)) & (delivery_ts > SNAPSHOT_DT)
downgrade = future_disp | future_deliv
courier[downgrade] = "IN_TRANSIT"
dispatch_ts, delivery_ts = dispatch_ts.mask(future_disp, pd.NaT), delivery_ts.mask(downgrade, pd.NaT)

pin_match = np.zeros(n_onl, dtype=bool)
pin_match[m_gen] = rng.random(m_gen.sum()) < 0.97
pin_match[m_fake] = rng.random(m_fake.sum()) < 0.35
pin_match[m_fire] = rng.random(m_fire.sum()) < 0.92
pin_match[np.isin(courier, ["NO_PICKUP_SCAN", "FAKE_DELIVERED_WRONG_PIN"])] = False

is_deliv_real = courier == "DELIVERED"
otp_ver = np.zeros(n_onl, dtype=bool)
otp_prob_gen = np.where(onl["amount_inr"].to_numpy() >= 3000, 0.80, 0.55)
otp_ver[m_gen & is_deliv_real] = rng.random((m_gen & is_deliv_real).sum()) < otp_prob_gen[m_gen & is_deliv_real]
otp_ver[m_fake & is_deliv_real] = rng.random((m_fake & is_deliv_real).sum()) < 0.12
otp_ver[m_fire & is_deliv_real] = rng.random((m_fire & is_deliv_real).sum()) < 0.55

issue_raised = np.zeros(n_onl, dtype=bool)
issue_raised[m_gen] = rng.random(m_gen.sum()) < 0.025
issue_raised[m_fake] = rng.random(m_fake.sum()) < 0.82
issue_raised[m_fire] = rng.random(m_fire.sum()) < 0.65
issue_raised[courier == "IN_TRANSIT"] = False

issue_type, hrs_to_issue = np.full(n_onl, "NONE", dtype=object), np.full(n_onl, np.nan)
for mask, choices_fn, fast_p, lo_slow, hi_slow in [
    (m_gen & issue_raised, lambda idx: rng.choice(["WRONG_ITEM", "DEFECTIVE", "NOT_RECEIVED"], size=len(idx)), 0.65, 7.0, 96.0),
    (m_fake & issue_raised, lambda idx: np.where(courier[idx] == "NO_PICKUP_SCAN", "ITEM_NOT_RECEIVED", rng.choice(["EMPTY_BOX", "COUNTERFEIT", "ITEM_NOT_RECEIVED"], size=len(idx))), 0.55, 8.0, 180.0),
    (m_fire & issue_raised, lambda idx: np.where(courier[idx] == "NO_PICKUP_SCAN", "SERVICE_NOT_PROVIDED", rng.choice(["DEFECTIVE", "WRONG_ITEM", "SERVICE_NOT_PROVIDED"], size=len(idx))), 0.25, 6.5, 72.0),
]:
    idxs = np.where(mask)[0]
    if len(idxs):
        issue_type[idxs] = choices_fn(idxs)
        d_idx = idxs[~pd.isna(delivery_ts.iloc[idxs]).to_numpy()]
        hrs_to_issue[d_idx] = np.where(rng.random(len(d_idx)) < fast_p, rng.uniform(0.4, 5.8, size=len(d_idx)), rng.uniform(lo_slow, hi_slow, size=len(d_idx)))

future_iss = issue_raised & (~pd.isna(delivery_ts + pd.to_timedelta(hrs_to_issue, unit="h"))) & ((delivery_ts + pd.to_timedelta(hrs_to_issue, unit="h")) > SNAPSHOT_DT)
issue_raised[future_iss], issue_type[future_iss], hrs_to_issue[future_iss] = False, "NONE", np.nan

deliv_present = np.isin(courier, ["DELIVERED", "FAKE_DELIVERED_WRONG_PIN"]) & (~pd.isna(delivery_ts)).to_numpy()
window_hrs = np.where(deliv_present & pin_match, np.where(otp_ver, 6.0, 36.0), np.nan)
issue_in_window = issue_raised & (~np.isnan(hrs_to_issue)) & (~np.isnan(window_hrs)) & (hrs_to_issue <= window_hrs)
escrow_outcome = np.select(
    [~deliv_present, ~pin_match, otp_ver & issue_in_window, otp_ver & (~issue_in_window), (~otp_ver) & issue_in_window, (~otp_ver) & (~issue_in_window)],
    ["HOLD_PENDING_DELIVERY", "HOLD_PIN_MISMATCH", "FREEZE_DISPUTE", "CLEAN_RELEASE_6H", "FREEZE_DISPUTE_FALLBACK", "CLEAN_RELEASE_FALLBACK"],
    default="HOLD_PENDING_DELIVERY",
)

delivery_events = pd.DataFrame({
    "delivery_id": [f"DLV{i:06d}" for i in range(1, n_onl + 1)],
    "txn_id": onl["txn_id"], "courier_partner": partner, "courier_status": courier,
    "dispatch_ts": dispatch_ts, "delivery_ts": delivery_ts,
    "actual_delivery_days": np.round(np.where(deliv_present, deliv_days, np.nan), 1),
    "pin_code_match": pin_match, "otp_verified": otp_ver,
    "issue_raised": issue_raised, "issue_type": issue_type,
    "hours_to_issue_report": np.round(hrs_to_issue, 2),
    "settlement_window_hours": window_hrs,
    "escrow_outcome_sim": escrow_outcome,
    "late_dispute_after_release": np.isin(escrow_outcome, ["CLEAN_RELEASE_6H", "CLEAN_RELEASE_FALLBACK"]) & issue_raised,
})

# 6. DISPUTES
print("6/6 Generating disputes_chargebacks...")
ft_all = txns["fraud_type_gt"].to_numpy()
cb_prob = np.select([ft_all == "CASHOUT_COLLUSION", ft_all == "HEAVY_DISCOUNT_SCAM", ft_all == "DISTRESSED_FIRESALE"], [0.38, 0.78, 0.58], default=0.005)
cb_src = txns[rng.random(len(txns)) < cb_prob].reset_index(drop=True)
cb_ft = cb_src["fraud_type_gt"].to_numpy()

lag_days = np.zeros(len(cb_src), dtype=np.int32)
for label, lo, hi in [("CASHOUT_COLLUSION", 30, 51), ("HEAVY_DISCOUNT_SCAM", 12, 43), ("DISTRESSED_FIRESALE", 18, 46), ("NONE", 7, 36)]:
    lm = cb_ft == label
    if lm.any():
        lag_days[lm] = rng.integers(lo, hi, size=lm.sum())

cb_dates = cb_src["txn_timestamp"].dt.normalize() + pd.to_timedelta(lag_days, unit="D")
valid_cb = cb_dates <= SNAPSHOT_DT.normalize()
cb_src, cb_dates, lag_days = cb_src[valid_cb].reset_index(drop=True), cb_dates[valid_cb].reset_index(drop=True), lag_days[valid_cb]
cb_ft = cb_src["fraud_type_gt"].to_numpy()

reason = np.empty(len(cb_src), dtype=object)
reason[cb_ft == "CASHOUT_COLLUSION"] = rng.choice(["CASH_ADVANCE_DEFAULT", "FRIENDLY_FRAUD_COLLUSION"], size=(cb_ft == "CASHOUT_COLLUSION").sum(), p=[0.75, 0.25])
reason[cb_ft == "HEAVY_DISCOUNT_SCAM"] = rng.choice(["ITEM_NOT_RECEIVED", "COUNTERFEIT_EMPTY_BOX"], size=(cb_ft == "HEAVY_DISCOUNT_SCAM").sum(), p=[0.72, 0.28])
reason[cb_ft == "DISTRESSED_FIRESALE"] = rng.choice(["SERVICE_NOT_PROVIDED", "ITEM_NOT_RECEIVED"], size=(cb_ft == "DISTRESSED_FIRESALE").sum(), p=[0.60, 0.40])
reason[cb_ft == "NONE"] = rng.choice(["ITEM_NOT_RECEIVED", "QUALITY_DISPUTE", "UNAUTHORIZED_CLAIM"], size=(cb_ft == "NONE").sum())

cb_status = np.where(cb_ft == "NONE", rng.choice(["CLOSED_MERCHANT_WON", "CLOSED_NETWORK_LOSS"], size=len(cb_src), p=[0.60, 0.40]), rng.choice(["OPEN", "CLOSED_NETWORK_LOSS"], size=len(cb_src), p=[0.22, 0.78]))

disputes_chargebacks = pd.DataFrame({
    "dispute_id": [f"DSP{i:06d}" for i in range(1, len(cb_src) + 1)],
    "txn_id": cb_src["txn_id"], "dispute_date": cb_dates, "days_after_txn": lag_days,
    "dispute_reason": reason, "disputed_amount_inr": cb_src["amount_inr"], "dispute_status": cb_status,
})

for name, df_save in [
    ("merchants", merchants), ("cardholders", cardholders), ("transactions", txns),
    ("invoices", invoices), ("delivery_events", delivery_events), ("disputes_chargebacks", disputes_chargebacks),
]:
    df_save.to_parquet(f"data/{name}.parquet", index=False)
    print(f"  Saved data/{name}.parquet -> {len(df_save):,} rows")
