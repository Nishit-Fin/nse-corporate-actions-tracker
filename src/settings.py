"""All the knobs for the project in one place. Change a value and run again."""
from datetime import date
from pathlib import Path

# ---- Folders -------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
REFERENCE = ROOT / "data" / "reference"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "data" / "reports"
SQL_DIR = ROOT / "sql"
DB_PATH = ROOT / "data" / "tracker.db"

# The NSE corporate actions file. Replace it with a fresh CSV download from
# NSE's Corporate Actions page and run again (see README).
NSE_FILE = RAW / "nse_corporate_actions.csv"

# The day the operations analyst runs the tracker.
AS_OF_DATE = date(2026, 12, 1)

# ---- Dividend tax (TDS) ---------------------------------------------------
# Resident individuals: 10% TDS once dividends from one company in a financial
# year (April to March) go above Rs 10,000 (threshold raised from Rs 5,000 from
# 1 April 2025). Assumes every client is a resident individual with a valid PAN.
# Check the current rules before relying on these numbers.
TDS_RATE = 0.10
TDS_THRESHOLD_INR = 10_000

# ---- When a credit should have arrived ----------------------------------
# Days after the record date by which the cash or shares should be credited.
# A missing credit is only a break once this many days have passed.
CREDIT_GRACE_DAYS = {
    "CASH_DIVIDEND": 30,   # companies must pay declared dividends within 30 days
    "BONUS": 5,
    "SPLIT": 5,
    "CONSOLIDATION": 5,
}

# ---- Voluntary events (rights issues, buybacks) --------------------------
# Our internal deadline is set before the offer closes, to leave time to
# submit instructions. Clients without an instruction this close to our
# deadline are flagged as urgent.
INTERNAL_DEADLINE_DAYS_BEFORE_CLOSE = 2
URGENT_WINDOW_DAYS = 5

CASH_TOLERANCE_INR = 1.00
RANDOM_SEED = 7
