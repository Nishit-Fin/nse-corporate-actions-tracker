"""Proves the tracker works: the parser reads NSE wording correctly, every planted
credit break is caught with no false alarms, and every client gets the right
election status."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import make_sample_books  # noqa: E402
import parse_events  # noqa: E402
import run_tracker  # noqa: E402
from settings import RAW  # noqa: E402


@pytest.fixture(scope="module")
def frames():
    parse_events.main()
    make_sample_books.main()
    return run_tracker.main()


@pytest.mark.parametrize("purpose, event_type, field, value", [
    ("Interim Dividend - Rs 8 Per Share", "CASH_DIVIDEND", "cash_per_share", 8.0),
    ("Final Dividend - Rs 2.50 Per Share And Special Dividend - Re 1 Per Share", "CASH_DIVIDEND", "cash_per_share", 3.5),
    ("Annual General Meeting/Dividend - Rs 4 Per Share", "CASH_DIVIDEND", "cash_per_share", 4.0),
    ("Bonus 3:5", "BONUS", "ratio_held", 5),
    ("Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share", "SPLIT", "new_face_value", 2.0),
    ("Consolidation Of Shares - From Re 1/- Per Share To Rs 10/- Per Share", "CONSOLIDATION", "new_face_value", 10.0),
    ("Rights 1:6 @ Premium Rs 140/-", "RIGHTS", "issue_price", 150.0),   # face value 10 + premium 140
    ("Rights 3:20 @ Rs 410/-", "RIGHTS", "issue_price", 410.0),
    ("Buy Back", "BUYBACK", None, None),
    ("Extra Ordinary General Meeting", "MEETING", None, None),
    ("Capital Reduction", "UNKNOWN", None, None),
])
def test_parser_reads_nse_wording(purpose, event_type, field, value):
    raw = pd.DataFrame([{"SYMBOL": "TEST", "COMPANY NAME": "Test Ltd", "PURPOSE": purpose,
                         "FACE VALUE": "10", "EX-DATE": "01-Oct-2026", "RECORD DATE": "01-Oct-2026"}])
    ev = parse_events.parse(raw).iloc[0]
    assert ev["event_type"] == event_type
    if field:
        assert ev[field] == value


def test_every_planted_credit_break_is_caught_and_nothing_else(frames):
    expected = set(pd.read_csv(RAW / "expected_breaks.csv").itertuples(index=False, name=None))
    found = set(frames["credit_breaks"][["client_id", "event_id", "recon_status"]]
                .itertuples(index=False, name=None))
    assert found - expected == set(), f"False alarms: {found - expected}"
    assert expected - found == set(), f"Missed breaks: {expected - found}"


def test_every_client_gets_the_right_election_status(frames):
    expected = set(pd.read_csv(RAW / "expected_election_status.csv").itertuples(index=False, name=None))
    found = set(frames["elections"][["client_id", "event_id", "status"]].itertuples(index=False, name=None))
    assert found == expected


def test_tds_starts_once_yearly_dividends_cross_threshold(frames):
    ent = frames["entitlements"]
    c1001 = ent[(ent["client_id"] == "C1001") & (ent["symbol"] == "KESTRELGRD")].sort_values("record_date")
    first, second = c1001.iloc[0], c1001.iloc[1]
    assert first["expected_tds"] == 0            # Rs 8,000 so far: under Rs 10,000
    assert second["expected_tds"] == 600         # Rs 14,000 so far: 10% of the Rs 6,000 payment


def test_unreadable_events_go_to_review_not_to_entitlements(frames):
    review = set(frames["needs_review"]["symbol"])
    assert {"KAVERICHEM", "TRIVENIBLD"} <= review
    assert not set(frames["entitlements"]["symbol"]) & review
