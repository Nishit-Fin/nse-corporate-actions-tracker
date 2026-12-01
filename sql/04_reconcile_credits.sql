-- 04: Compare what each client SHOULD have received (entitlements) with what the
-- custodian ACTUALLY credited. Both directions are checked, so a credit nobody
-- was owed shows up as well as a credit that never arrived.

DROP TABLE IF EXISTS credit_recon;
CREATE TABLE credit_recon AS
WITH
s AS (
    SELECT
        (SELECT value FROM settings WHERE name = 'as_of_date')                          AS as_of,
        (SELECT CAST(value AS REAL) FROM settings WHERE name = 'cash_tolerance_inr')   AS tol,
        (SELECT CAST(value AS REAL) FROM settings WHERE name = 'tds_rate')             AS tds_rate
),
received AS (
    SELECT client_id, event_id,
           SUM(cash_amount)        AS received_cash,
           SUM(share_qty)          AS received_shares,
           MAX(credit_date)        AS credit_date,
           GROUP_CONCAT(credit_ref) AS credit_refs
    FROM custodian_credits
    GROUP BY client_id, event_id
),
lined_up AS (
    -- everything we expected, with whatever arrived
    SELECT x.client_id, x.event_id, x.symbol, x.event_type, x.record_date, x.expected_by,
           x.held_qty, x.gross_cash, x.expected_tds, x.expected_net_cash, x.expected_shares,
           r.received_cash, r.received_shares, r.credit_date, r.credit_refs,
           1 AS was_expected
    FROM entitlements x
    LEFT JOIN received r ON r.client_id = x.client_id AND r.event_id = x.event_id

    UNION ALL

    -- credits that match no entitlement
    SELECT r.client_id, r.event_id, e.symbol, e.event_type, e.record_date, NULL,
           NULL, NULL, NULL, NULL, NULL,
           r.received_cash, r.received_shares, r.credit_date, r.credit_refs,
           0
    FROM received r
    LEFT JOIN entitlements x ON x.client_id = r.client_id AND x.event_id = r.event_id
    LEFT JOIN events e ON e.event_id = r.event_id
    WHERE x.client_id IS NULL
)
SELECT
    l.*,
    CASE
        WHEN l.was_expected = 0 THEN 'UNEXPECTED_CREDIT'
        WHEN l.received_cash IS NULL AND l.received_shares IS NULL AND s.as_of > l.expected_by THEN 'MISSING_CREDIT'
        WHEN l.received_cash IS NULL AND l.received_shares IS NULL THEN 'PENDING_NOT_DUE'
        WHEN l.event_type = 'CASH_DIVIDEND' AND ABS(l.received_cash - l.expected_net_cash) <= s.tol THEN 'MATCHED'
        WHEN l.event_type = 'CASH_DIVIDEND' AND l.expected_tds > 0
             AND ABS(l.received_cash - l.gross_cash) <= s.tol THEN 'TDS_NOT_DEDUCTED'
        WHEN l.event_type = 'CASH_DIVIDEND' AND l.expected_tds = 0
             AND ABS(l.received_cash - ROUND(l.gross_cash * (1 - s.tds_rate), 2)) <= s.tol THEN 'TDS_WRONGLY_DEDUCTED'
        WHEN l.event_type = 'CASH_DIVIDEND' AND l.received_cash < l.expected_net_cash THEN 'CASH_SHORT'
        WHEN l.event_type = 'CASH_DIVIDEND' THEN 'CASH_OVER'
        WHEN l.received_shares = l.expected_shares THEN 'MATCHED'
        ELSE 'SHARE_QTY_MISMATCH'
    END AS recon_status,
    CASE WHEN l.event_type = 'CASH_DIVIDEND'
         THEN ROUND(COALESCE(l.received_cash, 0) - COALESCE(l.expected_net_cash, 0), 2) END AS cash_difference,
    CASE WHEN l.event_type <> 'CASH_DIVIDEND'
         THEN COALESCE(l.received_shares, 0) - COALESCE(l.expected_shares, 0) END AS share_difference
FROM lined_up l
CROSS JOIN s;
