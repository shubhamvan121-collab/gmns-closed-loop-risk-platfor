-- ============================================================================
-- MODULE 2: HEAVY DISCOUNT ESCROW & 6-HOUR POST-DELIVERY AUTO-RELEASE
-- Target Warehouse: Google BigQuery (Standard SQL)
-- Rule: Verified Courier + PIN + OTP -> 6-Hr Window -> Clean Auto-Release & Trust Bump
-- ============================================================================

WITH peer_disc AS (
  SELECT
    m.mcc_category,
    t.is_festive_season,
    APPROX_QUANTILES(t.discount_pct, 100)[OFFSET(50)] AS peer_median_disc_pct
  FROM `gmns_risk.transactions` t
  JOIN `gmns_risk.merchants` m ON t.merchant_id = m.merchant_id
  WHERE t.channel = 'ONLINE'
  GROUP BY 1, 2
),
online_orders AS (
  SELECT
    t.txn_id,
    t.txn_timestamp,
    t.merchant_id,
    m.mcc_category,
    t.amount_inr,
    t.discount_pct,
    t.discount_pct - p.peer_median_disc_pct AS discount_vs_peer_gap,
    t.promised_delivery_days,
    m.domain_age_days,
    m.review_count,
    m.historical_trust_score,
    d.courier_status,
    d.pin_code_match,
    d.otp_verified,
    d.issue_raised,
    d.hours_to_issue_report
  FROM `gmns_risk.transactions` t
  JOIN `gmns_risk.merchants` m ON t.merchant_id = m.merchant_id
  LEFT JOIN peer_disc p
    ON m.mcc_category = p.mcc_category AND t.is_festive_season = p.is_festive_season
  LEFT JOIN `gmns_risk.delivery_events` d ON t.txn_id = d.txn_id
  WHERE t.channel = 'ONLINE'
)
SELECT
  txn_id,
  merchant_id,
  mcc_category,
  amount_inr,
  discount_pct,
  ROUND(discount_vs_peer_gap, 2) AS discount_vs_peer_gap,
  promised_delivery_days,
  courier_status,
  pin_code_match,
  otp_verified,
  CASE
    WHEN courier_status NOT IN ('DELIVERED', 'FAKE_DELIVERED_WRONG_PIN') THEN 'HOLD_PENDING_DELIVERY'
    WHEN NOT pin_code_match THEN 'HOLD_PIN_MISMATCH'
    WHEN otp_verified AND issue_raised AND hours_to_issue_report <= 6.0 THEN 'FREEZE_DISPUTE_6H'
    WHEN otp_verified THEN 'CLEAN_RELEASE_6H_TRUST_UP'
    WHEN NOT otp_verified AND issue_raised AND hours_to_issue_report <= 36.0 THEN 'FREEZE_DISPUTE_FALLBACK_36H'
    ELSE 'CLEAN_RELEASE_FALLBACK_36H'
  END AS escrow_settlement_decision
FROM online_orders
WHERE discount_vs_peer_gap >= 20.0 OR promised_delivery_days >= 14;
