-- 05: Queries behind each sheet of the Excel report.
-- Each starts with "-- name: <sheet>" so the Python runner can split them.

-- name: summary
SELECT
    (SELECT value FROM settings WHERE name = 'as_of_date')                          AS as_of_date,
    (SELECT COUNT(*) FROM events)                                                    AS events_in_file,
    (SELECT COUNT(*) FROM events WHERE category = 'MANDATORY')                       AS mandatory_events,
    (SELECT COUNT(*) FROM events WHERE category = 'VOLUNTARY')                       AS voluntary_events,
    (SELECT COUNT(*) FROM events WHERE category = 'INFO_ONLY')                       AS info_only_events,
    (SELECT COUNT(*) FROM events WHERE needs_review = 'YES')                         AS events_needing_review,
    (SELECT COUNT(*) FROM entitlements)                                              AS client_entitlements,
    (SELECT ROUND(SUM(expected_net_cash), 0) FROM entitlements)                      AS net_dividends_due_inr,
    (SELECT ROUND(SUM(expected_tds), 0) FROM entitlements)                           AS tds_to_withhold_inr,
    (SELECT COUNT(*) FROM credit_recon WHERE recon_status = 'MATCHED')               AS credits_matched,
    (SELECT COUNT(*) FROM credit_recon WHERE recon_status = 'PENDING_NOT_DUE')       AS credits_not_yet_due,
    (SELECT COUNT(*) FROM credit_recon c JOIN status_catalog k ON k.status = c.recon_status
      WHERE k.is_break = 'YES')                                                      AS credit_breaks,
    (SELECT COUNT(*) FROM election_tracker WHERE status = 'CHASE_URGENT')            AS clients_to_chase_today,
    (SELECT ROUND(SUM(value_at_stake_inr), 0) FROM election_tracker
      WHERE status IN ('CHASE_URGENT', 'AWAITING_INSTRUCTION'))                      AS value_at_stake_unanswered_inr;

-- name: event_calendar
SELECT
    e.record_date, e.symbol, e.company, e.event_type, e.category, e.purpose,
    (SELECT COUNT(*) FROM client_holdings h
      WHERE h.symbol = e.symbol AND h.record_date = e.record_date) AS clients_holding,
    CASE
        WHEN e.needs_review = 'YES' THEN 'Needs review: ' || e.review_reason
        WHEN e.category = 'INFO_ONLY' THEN 'Information only, no entitlement'
        WHEN e.category = 'VOLUNTARY' THEN
            CASE
                WHEN EXISTS (SELECT 1 FROM election_tracker t WHERE t.event_id = e.event_id AND t.status = 'TERMS_MISSING')
                    THEN 'Offer terms missing'
                WHEN (SELECT MIN(internal_deadline) FROM election_tracker t WHERE t.event_id = e.event_id)
                     < (SELECT value FROM settings WHERE name = 'as_of_date')
                    THEN 'Election closed'
                ELSE 'Election open, our deadline '
                     || (SELECT MIN(internal_deadline) FROM election_tracker t WHERE t.event_id = e.event_id)
            END
        WHEN e.record_date > (SELECT value FROM settings WHERE name = 'as_of_date') THEN 'Upcoming'
        WHEN EXISTS (SELECT 1 FROM credit_recon c JOIN status_catalog k ON k.status = c.recon_status
                     WHERE c.event_id = e.event_id AND k.is_break = 'YES') THEN 'Breaks open'
        WHEN EXISTS (SELECT 1 FROM credit_recon c WHERE c.event_id = e.event_id
                     AND c.recon_status = 'PENDING_NOT_DUE') THEN 'Awaiting credit'
        ELSE 'Fully credited'
    END AS status,
    e.event_id
FROM events e
ORDER BY e.record_date, e.symbol;

-- name: entitlements
SELECT event_id, symbol, event_type, record_date, client_id, held_qty,
       gross_cash, fy_dividends_to_date, expected_tds, expected_net_cash,
       expected_shares, fractional_share, expected_by
FROM entitlements
ORDER BY record_date, symbol, client_id;

-- name: elections
SELECT t.event_id, t.symbol, t.event_type, t.client_id, t.held_qty, t.eligible_qty,
       t.issue_price, t.buyback_price, t.last_price, t.offer_closes, t.internal_deadline,
       t.days_to_deadline, t.election, t.elected_qty, t.status, t.default_if_no_reply,
       t.value_at_stake_inr, k.next_action
FROM election_tracker t
LEFT JOIN status_catalog k ON k.status = t.status
ORDER BY CASE t.status WHEN 'CHASE_URGENT' THEN 1 WHEN 'OVER_ELECTED' THEN 2 WHEN 'TERMS_MISSING' THEN 3
                       WHEN 'AWAITING_INSTRUCTION' THEN 4 ELSE 5 END,
         t.value_at_stake_inr DESC;

-- name: credit_breaks
SELECT c.client_id, c.event_id, c.symbol, c.event_type, c.recon_status, k.severity,
       c.expected_net_cash, c.received_cash, c.cash_difference,
       c.expected_shares, c.received_shares, c.share_difference,
       c.expected_by, c.credit_refs, k.what_it_means, k.next_action
FROM credit_recon c
JOIN status_catalog k ON k.status = c.recon_status
WHERE k.is_break = 'YES'
ORDER BY CASE k.severity WHEN 'HIGH' THEN 1 ELSE 2 END, c.record_date;

-- name: credit_recon_all
SELECT client_id, event_id, symbol, event_type, record_date, expected_by,
       expected_net_cash, received_cash, expected_shares, received_shares,
       credit_date, recon_status
FROM credit_recon
ORDER BY record_date, symbol, client_id;

-- name: needs_review
SELECT event_id, symbol, company, purpose, event_type, review_reason
FROM events
WHERE needs_review = 'YES';
