# NSE Corporate Actions Entitlement Tracker

A corporate actions control for Indian equities. It reads NSE's corporate actions file and answers the three questions an asset servicing team deals with every day:

1. **What is each client owed?** Dividends (after TDS), bonus shares, and new holdings after a split or consolidation, worked out from the holding on the record date.
2. **Who must make a choice, and by when?** Rights issues and buybacks are voluntary. If a client does nothing, the default applies: rights lapse and shares are not tendered. The tracker flags who has not replied and how much money is at stake.
3. **Did the custodian credit the right amount?** Expected credits are matched against actual custodian credits, and every difference is flagged with a next action.

> Sample data is fictional. The NSE file in `data/raw` uses NSE's real download format, but the companies and events in it are made up. Client holdings, instructions and custodian credits are simulated. See [Use real NSE data](#use-real-nse-data) to run it on live announcements.

## Mandatory vs voluntary, in one table

| Category | Event types | Does the holder choose? | If they do nothing |
|---|---|---|---|
| Mandatory | Cash dividend, bonus, split, consolidation, demerger | No | They receive the entitlement automatically |
| Voluntary | Rights issue, buyback (tender offer) | Yes, before a deadline | Rights lapse / shares are not tendered |
| Information only | AGM, EGM | No | Nothing changes |

## What it checks

**Reading NSE's wording.** NSE describes every action in one free-text field, for example `Final Dividend - Rs 2.50 Per Share And Special Dividend - Re 1 Per Share` or `Rights 1:6 @ Premium Rs 140/-`. The parser turns this into an event type, a category and the terms (amount per share, ratio, face values, issue price). Anything it cannot read safely, like a demerger ratio or a capital reduction, goes to a **review queue** instead of being guessed.

**Entitlements (mandatory events)**
- Dividend: holding x rate per share, then 10% TDS once a client's dividends from that company in the financial year go above Rs 10,000
- Bonus 1:2: one new share for every two held, whole shares only, with the fraction shown separately
- Split and consolidation: new holding = old holding x old face value / new face value
- Holdings roll forward, so a bonus in October increases the shares that earn a November dividend

**Elections (voluntary events)**
- Rights entitlement = holding x ratio, rounded down; buyback eligibility = full holding
- Our internal deadline is two days before the offer closes, to leave time to submit
- Each client gets a status: instructed, over-elected, chase urgently, awaiting reply, missed (default applied), or terms missing
- **Value at stake**: for rights, entitlement x (market price minus issue price); for buybacks, eligible shares x acceptance ratio x (buyback price minus market price)

**Credit reconciliation**

| Break | Meaning |
|---|---|
| Missing credit | Past its due date and nothing arrived |
| Cash short / over | Wrong amount credited |
| TDS not deducted | Gross amount paid where tax should have been withheld |
| TDS wrongly deducted | Tax withheld although the client was under the threshold |
| Share quantity mismatch | Wrong number of shares, often a fraction rounded up |
| Unexpected credit | Paid to a client who did not hold on the record date |

A credit that has not arrived but is not yet due is shown as pending, not as a break.

## Latest run (sample data, as of 1 Dec 2026)

| Measure | Result |
|---|---|
| Events read from the NSE file | 17 (11 mandatory, 4 voluntary, 1 information only, 1 unrecognised) |
| Sent to review instead of guessed | 2 (a demerger and a capital reduction) |
| Client entitlements worked out | 46 |
| Custodian credits matched | 32, with 9 not yet due |
| Credit breaks found | 6 of 6 planted, no false alarms |
| Clients to chase today | 2, on a rights issue closing in days |

Open [`data/reports/corporate_actions_report.xlsx`](data/reports/corporate_actions_report.xlsx):

- **summary**: headline numbers
- **event_calendar**: every event with its category and status
- **credit_breaks**: what went wrong and the next action
- **elections**: who to chase first, sorted by urgency and value at stake
- **entitlements**: what each client is owed, including TDS and fractions
- **credit_recon_all**: every expected and actual credit side by side
- **needs_review**: announcements the parser would not guess

## Run it yourself

You need Python 3.10 or later.

```bash
pip install -r requirements.txt
python src/run_all.py
python -m pytest -q
```

Settings such as the TDS rate, threshold, deadlines and the as-of date are in [`src/settings.py`](src/settings.py).

## Use real NSE data

1. Open NSE's corporate actions page (nseindia.com, under Corporate Filings > Corporate Actions, equities), choose a date range and download the CSV
2. Save it as `data/raw/nse_corporate_actions.csv`, replacing the sample
3. Set `AS_OF_DATE` in `src/settings.py` to today
4. For any rights issue or buyback you want to track, add its offer dates and prices to [`data/reference/voluntary_event_terms.csv`](data/reference/voluntary_event_terms.csv) from the letter of offer. Until you do, it shows as "terms missing", which is what should happen in real life too.
5. Run `python src/run_all.py`

Client books are rebuilt around whatever events are in the file, so the whole report works on live announcements.

## How it works

```
NSE csv ─► parse_events.py ─► events ─┐
                                      ├─► SQLite ─► sql/02 entitlements ─► sql/03 elections ─► sql/04 credit recon ─► Excel
simulated holdings, replies, credits ─┘
```

The rules are plain SQL in [`sql/`](sql). Python reads the NSE text and moves data in and out.

## Folder guide

```
src/settings.py             all settings in one place
src/parse_events.py         reads NSE's PURPOSE text into typed events
src/make_sample_books.py    simulated holdings, client instructions and custodian credits
src/run_tracker.py          loads SQLite, runs the SQL, writes the report
sql/02_mandatory_entitlements.sql   dividends with TDS, bonus, split, consolidation
sql/03_voluntary_elections.sql      rights and buyback eligibility, deadlines, value at stake
sql/04_reconcile_credits.sql        expected vs actual credits, both directions
data/reference/status_catalog.csv   severity and next action for every status
data/reference/voluntary_event_terms.csv  offer terms added by hand from offer letters
tests/test_tracker.py       parser cases, planted breaks, election statuses, TDS threshold
docs/walkthrough.md         plain-English guide to corporate actions and each rule
```

## Credit

The idea of reading NSE's corporate action feed into typed events comes from [tshashwat7/indian-corp-action](https://github.com/tshashwat7/indian-corp-action). No code was copied. That project fetches and classifies the announcements; this one adds what happens after: client entitlements, TDS, fractional shares, voluntary elections with deadlines, and reconciliation against custodian credits.

Tax rules are simplified and assume resident individual clients with a valid PAN. Check the current rules before relying on the numbers.
