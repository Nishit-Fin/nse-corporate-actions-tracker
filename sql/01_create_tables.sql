-- 01: Tables. The Python runner fills them from data/processed, data/raw and data/reference.

DROP TABLE IF EXISTS events;
CREATE TABLE events (
    event_id        TEXT PRIMARY KEY,
    symbol          TEXT NOT NULL,
    company         TEXT,
    purpose         TEXT,           -- NSE's original wording, kept for audit
    event_type      TEXT NOT NULL,  -- CASH_DIVIDEND, BONUS, SPLIT, CONSOLIDATION, DEMERGER, RIGHTS, BUYBACK, MEETING, UNKNOWN
    category        TEXT NOT NULL,  -- MANDATORY, VOLUNTARY, INFO_ONLY, NEEDS_REVIEW
    face_value      REAL,
    ex_date         TEXT,
    record_date     TEXT,
    cash_per_share  REAL,
    ratio_new       INTEGER,        -- bonus / rights: ratio_new new shares for every ratio_held held
    ratio_held      INTEGER,
    old_face_value  REAL,
    new_face_value  REAL,
    issue_price     REAL,           -- rights issue price (face value + premium)
    needs_review    TEXT,
    review_reason   TEXT
);

DROP TABLE IF EXISTS client_holdings;
CREATE TABLE client_holdings (
    client_id    TEXT NOT NULL,
    symbol       TEXT NOT NULL,
    record_date  TEXT NOT NULL,
    quantity     INTEGER NOT NULL,
    PRIMARY KEY (client_id, symbol, record_date)
);

DROP TABLE IF EXISTS client_elections;
CREATE TABLE client_elections (
    client_id         TEXT NOT NULL,
    event_id          TEXT NOT NULL,
    election          TEXT NOT NULL,   -- SUBSCRIBE / RENOUNCE for rights, TENDER for buybacks
    quantity          INTEGER NOT NULL,
    instruction_date  TEXT
);

DROP TABLE IF EXISTS custodian_credits;
CREATE TABLE custodian_credits (
    credit_ref   TEXT PRIMARY KEY,
    client_id    TEXT NOT NULL,
    event_id     TEXT NOT NULL,
    credit_type  TEXT NOT NULL,        -- CASH or SHARES
    cash_amount  REAL,
    share_qty    INTEGER,
    credit_date  TEXT
);

DROP TABLE IF EXISTS voluntary_event_terms;
CREATE TABLE voluntary_event_terms (
    symbol            TEXT NOT NULL,
    record_date       TEXT NOT NULL,
    offer_opens       TEXT,
    offer_closes      TEXT,
    last_price        REAL,
    buyback_price     REAL,
    acceptance_ratio  REAL,
    source_note       TEXT
);

DROP TABLE IF EXISTS credit_grace_days;
CREATE TABLE credit_grace_days (
    event_type  TEXT PRIMARY KEY,
    days        INTEGER NOT NULL
);

DROP TABLE IF EXISTS status_catalog;
CREATE TABLE status_catalog (
    status         TEXT PRIMARY KEY,
    area           TEXT,
    is_break       TEXT,
    severity       TEXT,
    what_it_means  TEXT,
    next_action    TEXT
);

DROP TABLE IF EXISTS settings;
CREATE TABLE settings (
    name   TEXT PRIMARY KEY,
    value  TEXT
);
