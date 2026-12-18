-- ============================================================================
-- MODULE 1: CLOSED-LOOP CASH-OUT COLLUSION DETECTION & 3-STRIKE POLICY
-- Target Warehouse: Google BigQuery (Standard SQL)
-- Rule: Upload Valid GST Bill in 24h -> Settle Normal; Else Cash Advance + 3-Strike
-- ============================================================================

WITH base_txns AS (
  SELECT
    t.txn_id,
    t.txn_timestamp,
    t.merchant_id,
    m.merchant_name,
    m.mcc_category,
    m.typical_ticket_median,
    m.historical_trust_score,
    t.cardholder_id,
    t.amount_inr,
    t.card_util_at_txn_pct,
    c.min_due_only_months_6m,
    t.days_to_due_date,
    i.invoice_verification_status,
    CASE
      WHEN t.amount_inr >= 20000 AND MOD(CAST(t.amount_inr AS INT64), 5000) = 0 THEN 1
      WHEN (t.amount_inr >= 48000 AND t.amount_inr < 50000)
        OR (t.amount_inr >= 98000 AND t.amount_inr < 100000) THEN 1
      ELSE 0
    END AS is_round_or_thresh
  FROM `gmns_risk.transactions` t
  JOIN `gmns_risk.merchants` m ON t.merchant_id = m.merchant_id
  JOIN `gmns_risk.cardholders` c ON t.cardholder_id = c.cardholder_id
  LEFT JOIN `gmns_risk.invoices` i ON t.txn_id = i.txn_id
),
windowed AS (
  SELECT
    *,
    SAFE_DIVIDE(amount_inr, NULLIF(typical_ticket_median, 0)) AS ticket_ratio,
    COUNT(txn_id) OVER (
      PARTITION BY merchant_id, cardholder_id
      ORDER BY UNIX_SECONDS(TIMESTAMP(txn_timestamp))
      RANGE BETWEEN 2592000 PRECEDING AND CURRENT ROW
    ) AS same_card_30d_cnt,
    AVG(is_round_or_thresh) OVER (
      PARTITION BY merchant_id
      ORDER BY UNIX_SECONDS(TIMESTAMP(txn_timestamp))
      RANGE BETWEEN 2592000 PRECEDING AND CURRENT ROW
    ) AS merchant_30d_round_ratio
  FROM base_txns
),
scored AS (
  SELECT
    *,
    LEAST(100, GREATEST(0,
      IF(card_util_at_txn_pct >= 82 AND min_due_only_months_6m >= 2, 28, 0)
      + IF(days_to_due_date <= 3, 18, 0)
      + IF(is_round_or_thresh = 1, 20, 0)
      + IF(ticket_ratio >= 4.0 AND amount_inr >= 15000, 18, 0)
      + IF(same_card_30d_cnt >= 2, 14, 0)
      + IF(merchant_30d_round_ratio >= 0.18, 12, 0)
    )) AS cashout_rule_score
  FROM windowed
),
strikes AS (
  SELECT
    *,
    CASE
      WHEN cashout_rule_score >= 80 THEN 'RED'
      WHEN cashout_rule_score >= 50 THEN 'YELLOW'
      ELSE 'GREEN'
    END AS risk_lane,
    SUM(
      IF(cashout_rule_score >= 50 AND invoice_verification_status IN ('NO_UPLOAD_24H', 'FAKE_OR_MISMATCH'), 1, 0)
    ) OVER (
      PARTITION BY merchant_id
      ORDER BY txn_timestamp
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cumulative_merchant_strikes
  FROM scored
)
SELECT
  txn_id,
  txn_timestamp,
  merchant_id,
  cardholder_id,
  amount_inr,
  cashout_rule_score,
  risk_lane,
  invoice_verification_status,
  cumulative_merchant_strikes,
  CASE
    WHEN risk_lane = 'GREEN' THEN 'INSTANT_T_PLUS_1'
    WHEN invoice_verification_status = 'VALID_MATCH' THEN 'BILL_VERIFIED_SETTLE_NORMAL'
    WHEN risk_lane = 'RED' THEN 'RED_HOLD_AND_CARDHOLDER_CASH_ADVANCE'
    WHEN cumulative_merchant_strikes = 1 THEN 'STRIKE_1_WARNING_CLEAR_AND_CASH_ADVANCE'
    ELSE 'STRIKE_2_PLUS_20PCT_RESERVE_AND_CASH_ADVANCE'
  END AS closed_loop_action
FROM strikes;
