"""Load everything into SQLite, run the SQL steps, and write the Excel report.

All the business rules are in the sql/ folder. This file only moves data in and out.
"""
import sqlite3

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from settings import (AS_OF_DATE, CASH_TOLERANCE_INR, CREDIT_GRACE_DAYS, DB_PATH,
                      INTERNAL_DEADLINE_DAYS_BEFORE_CLOSE, PROCESSED, RAW, REFERENCE, REPORTS,
                      SQL_DIR, TDS_RATE, TDS_THRESHOLD_INR, URGENT_WINDOW_DAYS)

SOURCES = {
    "events": PROCESSED / "events.csv",
    "client_holdings": RAW / "client_holdings.csv",
    "client_elections": RAW / "client_elections.csv",
    "custodian_credits": RAW / "custodian_credits.csv",
    "voluntary_event_terms": REFERENCE / "voluntary_event_terms.csv",
    "status_catalog": REFERENCE / "status_catalog.csv",
}
SHEETS = ["summary", "event_calendar", "credit_breaks", "elections", "entitlements",
          "credit_recon_all", "needs_review"]
RED = PatternFill("solid", fgColor="F8CBAD")
NAVY = PatternFill("solid", fgColor="1F3864")
FLAG_VALUES = {"HIGH", "CHASE_URGENT", "OVER_ELECTED"}


def run_sql(conn, name):
    conn.executescript((SQL_DIR / name).read_text(encoding="utf-8"))


def load(conn):
    for table, path in SOURCES.items():
        pd.read_csv(path).to_sql(table, conn, if_exists="append", index=False)
    pd.DataFrame(list(CREDIT_GRACE_DAYS.items()), columns=["event_type", "days"]).to_sql(
        "credit_grace_days", conn, if_exists="append", index=False)
    pd.DataFrame([
        ("as_of_date", AS_OF_DATE.isoformat()),
        ("tds_rate", TDS_RATE),
        ("tds_threshold_inr", TDS_THRESHOLD_INR),
        ("cash_tolerance_inr", CASH_TOLERANCE_INR),
        ("internal_deadline_days_before_close", INTERNAL_DEADLINE_DAYS_BEFORE_CLOSE),
        ("urgent_window_days", URGENT_WINDOW_DAYS),
    ], columns=["name", "value"]).to_sql("settings", conn, if_exists="append", index=False)


def report_queries():
    queries, current, lines = {}, None, []
    for line in (SQL_DIR / "05_report_queries.sql").read_text(encoding="utf-8").splitlines():
        if line.startswith("-- name:"):
            if current:
                queries[current] = "\n".join(lines)
            current, lines = line.split(":", 1)[1].strip(), []
        elif current:
            lines.append(line)
    queries[current] = "\n".join(lines)
    return queries


def write_excel(frames, path):
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        for sheet in SHEETS:
            df = frames[sheet]
            if sheet == "summary":  # show the one-row summary as a tall two-column table
                df = df.T.reset_index()
                df.columns = ["measure", "value"]
            df.to_excel(xl, sheet_name=sheet, index=False)
            ws = xl.sheets[sheet]
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = NAVY
            for i, col in enumerate(df.columns, start=1):
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)])
                ws.column_dimensions[get_column_letter(i)].width = min(width + 2, 60)
            for row in ws.iter_rows(min_row=2):
                if any(c.value in FLAG_VALUES for c in row):
                    for c in row:
                        c.fill = RED


def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    run_sql(conn, "01_create_tables.sql")
    load(conn)
    for step in ("02_mandatory_entitlements.sql", "03_voluntary_elections.sql", "04_reconcile_credits.sql"):
        run_sql(conn, step)

    frames = {}
    for name, q in report_queries().items():
        frames[name] = pd.read_sql_query(q, conn)
        frames[name].to_csv(REPORTS / f"{name}.csv", index=False)
    conn.close()
    write_excel(frames, REPORTS / "corporate_actions_report.xlsx")

    s = frames["summary"].iloc[0]
    print(f"Events: {s.events_in_file} ({s.mandatory_events} mandatory, {s.voluntary_events} voluntary) | "
          f"credit breaks: {s.credit_breaks} | clients to chase today: {s.clients_to_chase_today}")
    print(f"Reports written to {REPORTS}")
    return frames


if __name__ == "__main__":
    main()
