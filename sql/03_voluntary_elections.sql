-- 03: VOLUNTARY events (rights issues, buybacks): who is eligible, who has replied,
-- and who must be chased before the deadline.
--
-- Doing nothing has a cost. In a rights issue the rights simply lapse, and the
-- holder loses the gap between the market price and the cheaper issue price.
-- That gap is shown as value_at_stake_inr so the most valuable chases come first.

DROP TABLE IF EXISTS election_tracker;
CREATE TABLE election_tracker AS
WITH
s AS (
    SELECT
        (SELECT value FROM settings WHERE name = 'as_of_date')                                       AS as_of,
        (SELECT CAST(value AS INTEGER) FROM settings WHERE name = 'internal_deadline_days_before_close') AS deadline_days,
        (SELECT CAST(value AS INTEGER) FROM settings WHERE name = 'urgent_window_days')              AS urgent_days
),
eligible AS (
    SELECT
        e.event_id, e.symbol, e.event_type, e.record_date,
        h.client_id,
        h.quantity AS held_qty,
        CASE WHEN e.event_type = 'RIGHTS'
             -- rights 1:6 = one right for every six shares held, rounded down
             THEN (h.quantity * CAST(e.ratio_new AS INTEGER)) / CAST(e.ratio_held AS INTEGER)
             ELSE h.quantity END AS eligible_qty,
        e.issue_price,
        t.offer_opens, t.offer_closes, t.last_price, t.buyback_price, t.acceptance_ratio,
        CASE WHEN t.offer_closes IS NOT NULL
             THEN date(t.offer_closes, '-' || s.deadline_days || ' days') END AS internal_deadline
    FROM events e
    JOIN client_holdings h ON h.symbol = e.symbol AND h.record_date = e.record_date
    LEFT JOIN voluntary_event_terms t ON t.symbol = e.symbol AND t.record_date = e.record_date
    CROSS JOIN s
    WHERE e.category = 'VOLUNTARY'
),
replies AS (
    SELECT client_id, event_id,
           GROUP_CONCAT(DISTINCT election) AS election,
           SUM(quantity) AS elected_qty,
           MAX(instruction_date) AS instruction_date
    FROM client_elections
    GROUP BY client_id, event_id
)
SELECT
    v.*,
    r.election,
    r.elected_qty,
    r.instruction_date,
    CAST(julianday(v.internal_deadline) - julianday(s.as_of) AS INTEGER) AS days_to_deadline,
    CASE
        WHEN v.offer_closes IS NULL                          THEN 'TERMS_MISSING'
        WHEN r.elected_qty > v.eligible_qty                  THEN 'OVER_ELECTED'
        WHEN r.elected_qty IS NOT NULL                       THEN 'INSTRUCTED'
        WHEN v.internal_deadline < s.as_of                   THEN 'MISSED_DEFAULT_APPLIED'
        WHEN julianday(v.internal_deadline) - julianday(s.as_of) <= s.urgent_days THEN 'CHASE_URGENT'
        ELSE 'AWAITING_INSTRUCTION'
    END AS status,
    CASE v.event_type WHEN 'RIGHTS' THEN 'Rights lapse' ELSE 'Shares not tendered' END AS default_if_no_reply,
    ROUND(CASE
        WHEN v.event_type = 'RIGHTS'
            THEN v.eligible_qty * MAX(COALESCE(v.last_price, 0) - v.issue_price, 0)
        WHEN v.event_type = 'BUYBACK'
            THEN v.eligible_qty * COALESCE(v.acceptance_ratio, 0)
                 * MAX(COALESCE(v.buyback_price, 0) - COALESCE(v.last_price, 0), 0)
    END, 0) AS value_at_stake_inr
FROM eligible v
CROSS JOIN s
LEFT JOIN replies r ON r.client_id = v.client_id AND r.event_id = v.event_id
WHERE v.eligible_qty > 0;
