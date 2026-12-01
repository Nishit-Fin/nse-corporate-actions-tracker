"""Turn NSE's free-text corporate action file into clean, typed events.

NSE describes each action in one text field called PURPOSE, for example:
    "Final Dividend - Rs 2.50 Per Share And Special Dividend - Re 1 Per Share"
    "Bonus 1:2"
    "Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share"
    "Rights 1:6 @ Premium Rs 140/-"

This step reads that text, works out the event type and its terms, and sorts
each event into MANDATORY, VOLUNTARY or INFO_ONLY. Anything it cannot read is
sent to a review queue instead of being guessed. In an operations team this is
called "scrubbing" the announcement before it is set up in the system.
"""
import re

import pandas as pd

from settings import NSE_FILE, PROCESSED

MONEY = re.compile(r"(?:Rs|Re)\.?\s*-?\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
RATIO = re.compile(r"(\d+)\s*:\s*(\d+)")

CATEGORY = {
    "CASH_DIVIDEND": "MANDATORY",
    "BONUS": "MANDATORY",
    "SPLIT": "MANDATORY",
    "CONSOLIDATION": "MANDATORY",
    "DEMERGER": "MANDATORY",
    "RIGHTS": "VOLUNTARY",
    "BUYBACK": "VOLUNTARY",
    "MEETING": "INFO_ONLY",
    "UNKNOWN": "NEEDS_REVIEW",
}
SHORT = {"CASH_DIVIDEND": "DIV", "BONUS": "BON", "SPLIT": "SPL", "CONSOLIDATION": "CON",
         "DEMERGER": "DEM", "RIGHTS": "RTS", "BUYBACK": "BBK", "MEETING": "MTG", "UNKNOWN": "UNK"}


def money(text: str) -> list[float]:
    return [float(x.replace(",", "")) for x in MONEY.findall(text)]


def split_purpose(purpose: str) -> list[str]:
    """Split one PURPOSE into parts. '/' separates actions, but not inside 'Rs 10/-'."""
    parts = re.split(r"/(?!-)|\s+And\s+", purpose, flags=re.IGNORECASE)
    return [p.strip() for p in parts if p.strip()]


def read_part(part: str, face_value: float) -> dict:
    """Work out the event type and terms of one part of a PURPOSE."""
    p = part.lower()
    if "dividend" in p:
        amounts = money(part)
        return {"event_type": "CASH_DIVIDEND", "cash_per_share": sum(amounts)} if amounts \
            else {"event_type": "UNKNOWN", "review_reason": "Dividend with no amount"}
    if "bonus" in p:
        r = RATIO.search(part)
        return {"event_type": "BONUS", "ratio_new": int(r[1]), "ratio_held": int(r[2])} if r \
            else {"event_type": "UNKNOWN", "review_reason": "Bonus with no ratio"}
    if "split" in p or "sub-division" in p or "consolidation" in p:
        amounts = money(part)
        if len(amounts) < 2:
            return {"event_type": "UNKNOWN", "review_reason": "Face value change with no from/to values"}
        old_fv, new_fv = amounts[0], amounts[1]
        return {"event_type": "SPLIT" if new_fv < old_fv else "CONSOLIDATION",
                "old_face_value": old_fv, "new_face_value": new_fv}
    if "rights" in p:
        r = RATIO.search(part)
        amounts = money(part)
        if not r or not amounts:
            return {"event_type": "UNKNOWN", "review_reason": "Rights with no ratio or price"}
        price = face_value + amounts[0] if "premium" in p else amounts[0]
        return {"event_type": "RIGHTS", "ratio_new": int(r[1]), "ratio_held": int(r[2]),
                "issue_price": price}
    if "buy back" in p or "buyback" in p:
        return {"event_type": "BUYBACK"}
    if "demerger" in p or "scheme of arrangement" in p:
        return {"event_type": "DEMERGER",
                "review_reason": "Share ratio for the new company must be taken from the scheme document"}
    if "general meeting" in p or "agm" in p or "egm" in p:
        return {"event_type": "MEETING"}
    return {"event_type": "UNKNOWN", "review_reason": f"Purpose not recognised: '{part}'"}


def parse(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw.rename(columns=lambda c: c.strip().upper())
    events = []
    for _, row in raw.iterrows():
        purpose = str(row["PURPOSE"]).strip()
        face_value = pd.to_numeric(row.get("FACE VALUE"), errors="coerce")
        record = pd.to_datetime(row.get("RECORD DATE"), errors="coerce", dayfirst=True)
        ex = pd.to_datetime(row.get("EX-DATE"), errors="coerce", dayfirst=True)
        key_date = record if pd.notna(record) else ex

        found: dict[str, dict] = {}
        for part in split_purpose(purpose):
            info = read_part(part, face_value)
            et = info["event_type"]
            if et == "CASH_DIVIDEND" and et in found:   # interim + special in one line
                found[et]["cash_per_share"] += info["cash_per_share"]
            else:
                found.setdefault(et, info)

        # A meeting listed next to a real action adds nothing, so drop it.
        if len(found) > 1:
            found.pop("MEETING", None)

        for et, info in found.items():
            reason = info.get("review_reason")
            if pd.isna(key_date):
                reason = "No record date or ex-date"
            events.append({
                "event_id": f"{row['SYMBOL']}-{key_date:%Y%m%d}-{SHORT[et]}" if pd.notna(key_date)
                            else f"{row['SYMBOL']}-NODATE-{SHORT[et]}",
                "symbol": row["SYMBOL"].strip(),
                "company": str(row.get("COMPANY NAME", "")).strip(),
                "purpose": purpose,
                "event_type": et,
                "category": CATEGORY[et],
                "face_value": face_value,
                "ex_date": ex.date().isoformat() if pd.notna(ex) else None,
                "record_date": key_date.date().isoformat() if pd.notna(key_date) else None,
                "cash_per_share": info.get("cash_per_share"),
                "ratio_new": info.get("ratio_new"),
                "ratio_held": info.get("ratio_held"),
                "old_face_value": info.get("old_face_value"),
                "new_face_value": info.get("new_face_value"),
                "issue_price": info.get("issue_price"),
                "needs_review": "YES" if reason else "NO",
                "review_reason": reason,
            })
    return pd.DataFrame(events).sort_values(["record_date", "symbol"]).reset_index(drop=True)


def main() -> pd.DataFrame:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    # utf-8-sig handles the hidden marker some NSE downloads carry at the start of the file
    events = parse(pd.read_csv(NSE_FILE, dtype=str, encoding="utf-8-sig"))
    events.to_csv(PROCESSED / "events.csv", index=False)
    counts = events["category"].value_counts().to_dict()
    print(f"Parsed {len(events)} events from {NSE_FILE.name}: {counts}")
    return events


if __name__ == "__main__":
    main()
