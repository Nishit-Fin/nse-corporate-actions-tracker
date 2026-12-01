"""Build SIMULATED client books around whatever events are in the NSE file.

Writes to data/raw:
    client_holdings.csv     each client's shares on each record date
    client_elections.csv    client instructions for rights issues and buybacks
    custodian_credits.csv   what the custodian actually credited (cash and shares)
    expected_breaks.csv     credit breaks planted on purpose
    expected_election_status.csv   the election status each client should get

Because the books are built from the event file, this still works after you
replace the sample with a real NSE download. Holdings roll forward between
events, so a bonus in October increases the shares that earn a November dividend.
"""
import math
import random
from datetime import date, timedelta

import pandas as pd

from settings import (AS_OF_DATE, INTERNAL_DEADLINE_DAYS_BEFORE_CLOSE, PROCESSED, RANDOM_SEED,
                      RAW, REFERENCE, TDS_RATE, TDS_THRESHOLD_INR, URGENT_WINDOW_DAYS)

CLIENTS = [f"C{n}" for n in range(1001, 1007)]
PAYS_CASH_AFTER_DAYS = 20     # how long the simulated custodian takes to pay dividends
PAYS_SHARES_AFTER_DAYS = 3    # and to credit shares


def financial_year(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def main() -> None:
    rng = random.Random(RANDOM_SEED)
    events = pd.read_csv(PROCESSED / "events.csv")
    events = events[events["record_date"].notna()].copy()
    events["record_date"] = pd.to_datetime(events["record_date"]).dt.date

    # ---- Starting positions ---------------------------------------------
    positions: dict[tuple[str, str], int] = {}
    for symbol in sorted(events["symbol"].unique()):
        for client in rng.sample(CLIENTS, rng.randint(3, 5)):
            positions[(client, symbol)] = rng.randrange(120, 4000, 1)
    # Two fixed positions so the dividend tax cases always appear in the sample.
    if "KESTRELGRD" in set(events["symbol"]):
        positions[("C1001", "KESTRELGRD")] = 1000   # Rs 8,000 then Rs 6,000: crosses Rs 10,000
        positions[("C1002", "KESTRELGRD")] = 2500   # Rs 20,000: taxed from the first payment

    holdings, credits, fy_paid = [], [], {}
    for ev in events.sort_values(["record_date", "symbol"]).itertuples():
        holders = {c: q for (c, s), q in positions.items() if s == ev.symbol and q > 0}
        for client, qty in holders.items():
            holdings.append({"client_id": client, "symbol": ev.symbol,
                             "record_date": ev.record_date.isoformat(), "quantity": qty})

        # What a correct custodian would credit for mandatory events.
        for client, qty in holders.items():
            if ev.event_type == "CASH_DIVIDEND":
                gross = round(qty * ev.cash_per_share, 2)
                key = (client, ev.symbol, financial_year(ev.record_date))
                fy_paid[key] = fy_paid.get(key, 0) + gross
                tds = round(gross * TDS_RATE, 2) if fy_paid[key] > TDS_THRESHOLD_INR else 0.0
                if ev.record_date + timedelta(PAYS_CASH_AFTER_DAYS) <= AS_OF_DATE:
                    credits.append({"client_id": client, "event_id": ev.event_id, "credit_type": "CASH",
                                    "cash_amount": round(gross - tds, 2), "share_qty": None,
                                    "credit_date": (ev.record_date + timedelta(PAYS_CASH_AFTER_DAYS)).isoformat(),
                                    "_gross": gross, "_tds": tds})
            elif ev.event_type in ("BONUS", "SPLIT", "CONSOLIDATION"):
                if ev.event_type == "BONUS":
                    new = qty * int(ev.ratio_new) // int(ev.ratio_held)
                    positions[(client, ev.symbol)] = qty + new
                else:
                    new = math.floor(qty * ev.old_face_value / ev.new_face_value)
                    positions[(client, ev.symbol)] = new
                if ev.record_date + timedelta(PAYS_SHARES_AFTER_DAYS) <= AS_OF_DATE:
                    credits.append({"client_id": client, "event_id": ev.event_id, "credit_type": "SHARES",
                                    "cash_amount": None, "share_qty": new,
                                    "credit_date": (ev.record_date + timedelta(PAYS_SHARES_AFTER_DAYS)).isoformat(),
                                    "_gross": None, "_tds": None,
                                    "_fraction": (qty * int(ev.ratio_new)) % int(ev.ratio_held)
                                    if ev.event_type == "BONUS" else 0})

    credits = pd.DataFrame(credits)
    expected = []

    # ---- Plant credit breaks (each on a different credit line) -----------
    used: set[int] = set()

    def pick(mask) -> int | None:
        options = [i for i in credits[mask].index if i not in used]
        if not options:
            return None
        i = rng.choice(options)
        used.add(i)
        return i

    overdue_cash = credits["credit_type"].eq("CASH") & credits["credit_date"].map(
        lambda d: date.fromisoformat(d) + timedelta(10) < AS_OF_DATE)
    i = pick(overdue_cash)
    if i is not None:
        expected.append((credits.at[i, "client_id"], credits.at[i, "event_id"], "MISSING_CREDIT"))
        credits = credits.drop(index=i)

    i = pick(credits["credit_type"].eq("CASH") & credits["_tds"].eq(0))
    if i is not None:
        credits.at[i, "cash_amount"] = round(credits.at[i, "cash_amount"] - 500, 2)
        expected.append((credits.at[i, "client_id"], credits.at[i, "event_id"], "CASH_SHORT"))

    i = pick(credits["_tds"].gt(0))
    if i is not None:
        credits.at[i, "cash_amount"] = credits.at[i, "_gross"]
        expected.append((credits.at[i, "client_id"], credits.at[i, "event_id"], "TDS_NOT_DEDUCTED"))

    i = pick(credits["credit_type"].eq("CASH") & credits["_tds"].eq(0) & credits["_gross"].gt(1000))
    if i is not None:
        credits.at[i, "cash_amount"] = round(credits.at[i, "_gross"] * (1 - TDS_RATE), 2)
        expected.append((credits.at[i, "client_id"], credits.at[i, "event_id"], "TDS_WRONGLY_DEDUCTED"))

    i = pick(credits["credit_type"].eq("SHARES") & credits.get("_fraction", 0).fillna(0).gt(0))
    if i is not None:  # custodian rounded a fractional bonus up instead of down
        credits.at[i, "share_qty"] = credits.at[i, "share_qty"] + 1
        expected.append((credits.at[i, "client_id"], credits.at[i, "event_id"], "SHARE_QTY_MISMATCH"))

    # A dividend paid to a client who bought after the record date.
    paid_div = credits[credits["credit_type"].eq("CASH")]
    if not paid_div.empty:
        ev_id = paid_div["event_id"].iloc[-1]
        holders_of_event = set(credits.loc[credits["event_id"] == ev_id, "client_id"])
        outsider = next((c for c in CLIENTS if c not in holders_of_event), None)
        if outsider:
            credits = pd.concat([credits, pd.DataFrame([{
                "client_id": outsider, "event_id": ev_id, "credit_type": "CASH",
                "cash_amount": 1250.0, "share_qty": None, "credit_date": paid_div["credit_date"].iloc[-1]}])],
                ignore_index=True)
            expected.append((outsider, ev_id, "UNEXPECTED_CREDIT"))

    credits = credits.drop(columns=[c for c in credits.columns if c.startswith("_")])
    credits.insert(0, "credit_ref", [f"CUS{n:05d}" for n in range(1, len(credits) + 1)])
    credits["share_qty"] = credits["share_qty"].astype("Int64")

    # ---- Client instructions for voluntary events -------------------------
    terms = pd.read_csv(REFERENCE / "voluntary_event_terms.csv")
    terms_keys = {(r.symbol, r.record_date) for r in terms.itertuples()}
    holding_df = pd.DataFrame(holdings)
    elections, election_status = [], []
    for ev in events[events["category"] == "VOLUNTARY"].itertuples():
        rec = ev.record_date.isoformat()
        rows = holding_df[(holding_df["symbol"] == ev.symbol) & (holding_df["record_date"] == rec)]
        t = terms[(terms["symbol"] == ev.symbol) & (terms["record_date"] == rec)]
        for n, h in enumerate(rows.sort_values("client_id").itertuples()):
            eligible = (h.quantity * int(ev.ratio_new) // int(ev.ratio_held)
                        if ev.event_type == "RIGHTS" else h.quantity)
            if eligible <= 0:
                continue
            if (ev.symbol, rec) not in terms_keys:
                election_status.append((h.client_id, ev.event_id, "TERMS_MISSING"))
                continue
            closes = date.fromisoformat(t["offer_closes"].iloc[0])
            internal_deadline = closes - timedelta(INTERNAL_DEADLINE_DAYS_BEFORE_CLOSE)
            # Simulated replies: a few clients answer, the rest stay silent.
            # Early in an offer only the first client has replied so far.
            plan = {"RIGHTS": ["SUBSCRIBE", "RENOUNCE", "OVER"], "BUYBACK": ["TENDER", "PARTIAL"]}[ev.event_type]
            if (internal_deadline - AS_OF_DATE).days > URGENT_WINDOW_DAYS:
                plan = plan[:1]
            action = plan[n] if n < len(plan) else None
            if action is None:
                if internal_deadline < AS_OF_DATE:
                    status = "MISSED_DEFAULT_APPLIED"
                elif (internal_deadline - AS_OF_DATE).days <= URGENT_WINDOW_DAYS:
                    status = "CHASE_URGENT"
                else:
                    status = "AWAITING_INSTRUCTION"
                election_status.append((h.client_id, ev.event_id, status))
                continue
            qty = {"SUBSCRIBE": eligible, "RENOUNCE": eligible, "TENDER": eligible,
                   "PARTIAL": max(eligible // 2, 1), "OVER": eligible + 50}[action]
            election = {"OVER": "SUBSCRIBE", "PARTIAL": "TENDER"}.get(action, action)
            elections.append({"client_id": h.client_id, "event_id": ev.event_id, "election": election,
                              "quantity": qty,
                              "instruction_date": min(internal_deadline - timedelta(3),
                                                      AS_OF_DATE - timedelta(1)).isoformat()})
            election_status.append((h.client_id, ev.event_id,
                                    "OVER_ELECTED" if action == "OVER" else "INSTRUCTED"))

    RAW.mkdir(parents=True, exist_ok=True)
    holding_df.to_csv(RAW / "client_holdings.csv", index=False)
    pd.DataFrame(elections, columns=["client_id", "event_id", "election", "quantity",
                                     "instruction_date"]).to_csv(RAW / "client_elections.csv", index=False)
    credits.to_csv(RAW / "custodian_credits.csv", index=False)
    pd.DataFrame(expected, columns=["client_id", "event_id", "break_type"]).to_csv(
        RAW / "expected_breaks.csv", index=False)
    pd.DataFrame(election_status, columns=["client_id", "event_id", "status"]).to_csv(
        RAW / "expected_election_status.csv", index=False)
    print(f"Wrote {len(holding_df)} holdings, {len(elections)} elections, {len(credits)} custodian credits, "
          f"{len(expected)} planted credit breaks")


if __name__ == "__main__":
    main()
