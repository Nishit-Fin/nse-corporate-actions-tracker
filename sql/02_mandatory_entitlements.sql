-- 02: What each client is owed from MANDATORY events (dividends, bonus, split, consolidation).
--
-- Entitlement is always worked out from the holding on the RECORD DATE.
-- Under India's T+1 settlement the ex-date and record date are the same day,
-- so anyone who buys on the record date settles too late to be on the register.

DROP TABLE IF EXISTS entitlements;
CREATE TABLE entitlements AS
WITH
s AS (
    SELECT
        (SELECT CAST(value AS REAL) FROM settings WHERE name = 'tds_rate')          AS tds_rate,
        (SELECT CAST(value AS REAL) FROM settings WHERE name = 'tds_threshold_inr') AS tds_threshold
),
base AS (
    SELECT
        e.event_id, e.symbol, e.event_type, e.record_date,
        h.client_id,
        h.quantity AS held_qty,
        -- Indian financial year runs April to March; TDS threshold applies per year
        CASE WHEN CAST(strftime('%m', e.record_date) AS INTEGER) >= 4
             THEN CAST(strftime('%Y', e.record_date) AS INTEGER)
             ELSE CAST(strftime('%Y', e.record_date) AS INTEGER) - 1 END AS fin_year,
        CASE WHEN e.event_type = 'CASH_DIVIDEND'
             THEN ROUND(h.quantity * e.cash_per_share, 2) END AS gross_cash,
        CASE e.event_type
            -- bonus 1:2 = one new share for every two held; whole shares only
            WHEN 'BONUS' THEN (h.quantity * CAST(e.ratio_new AS INTEGER)) / CAST(e.ratio_held AS INTEGER)
            -- split and consolidation: new holding = old holding x old face value / new face value
            WHEN 'SPLIT' THEN CAST(h.quantity * e.old_face_value / e.new_face_value AS INTEGER)
            WHEN 'CONSOLIDATION' THEN CAST(h.quantity * e.old_face_value / e.new_face_value AS INTEGER)
        END AS expected_shares,
        -- Fractions are not credited. The company pools and sells them and pays cash later.
        CASE e.event_type
            WHEN 'BONUS' THEN ROUND(((h.quantity * CAST(e.ratio_new AS INTEGER)) % CAST(e.ratio_held AS INTEGER))
                                    * 1.0 / CAST(e.ratio_held AS INTEGER), 4)
            WHEN 'CONSOLIDATION' THEN ROUND(h.quantity * e.old_face_value / e.new_face_value
                                    - CAST(h.quantity * e.old_face_value / e.new_face_value AS INTEGER), 4)
            ELSE 0
        END AS fractional_share,
        date(e.record_date, '+' || g.days || ' days') AS expected_by
    FROM events e
    JOIN client_holdings h ON h.symbol = e.symbol AND h.record_date = e.record_date
    LEFT JOIN credit_grace_days g ON g.event_type = e.event_type
    WHERE e.category = 'MANDATORY' AND e.needs_review = 'NO'
),
with_ytd AS (
    SELECT
        base.*,
        CASE WHEN event_type = 'CASH_DIVIDEND' THEN
            SUM(gross_cash) OVER (
                PARTITION BY client_id, symbol, fin_year
                ORDER BY record_date, event_id
                ROWS UNBOUNDED PRECEDING
            )
        END AS fy_dividends_to_date
    FROM base
)
SELECT
    w.*,
    CASE WHEN w.event_type = 'CASH_DIVIDEND' AND w.fy_dividends_to_date > s.tds_threshold
         THEN ROUND(w.gross_cash * s.tds_rate, 2)
         WHEN w.event_type = 'CASH_DIVIDEND' THEN 0 END AS expected_tds,
    CASE WHEN w.event_type = 'CASH_DIVIDEND' AND w.fy_dividends_to_date > s.tds_threshold
         THEN ROUND(w.gross_cash - ROUND(w.gross_cash * s.tds_rate, 2), 2)
         WHEN w.event_type = 'CASH_DIVIDEND' THEN w.gross_cash END AS expected_net_cash
FROM with_ytd w
CROSS JOIN s;
