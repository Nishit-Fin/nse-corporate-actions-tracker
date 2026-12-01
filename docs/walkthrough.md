# Walkthrough: corporate actions in plain English

Written so the project can be explained out loud in five minutes.

## 1. What a corporate action is

Anything a company does that changes what its shareholders hold or receive: paying a dividend, issuing bonus shares, splitting its shares, offering new shares to existing holders (rights), or buying shares back.

## 2. The dates that matter

| Date | Meaning |
|---|---|
| Announcement | The company tells the exchange |
| Ex-date | From this day the share trades without the benefit |
| Record date | The company takes a list of holders. Only they get the benefit |
| Payment / credit date | Cash or shares arrive in the account |

India settles trades on **T+1**, so the ex-date and the record date are the same day. A buyer on the record date settles a day later and is not on the list. That is why every entitlement here is worked out from the **holding on the record date**, not today's holding.

## 3. Mandatory vs voluntary

- **Mandatory**: happens to every holder automatically. Dividends, bonus, split, consolidation, demerger.
- **Voluntary**: the holder must choose before a deadline. Rights issues and buybacks.
- **Information only**: meetings. Nothing to credit.

The risk is different. With mandatory events the risk is a wrong or missing credit. With voluntary events the risk is a missed deadline, because the default (do nothing) can cost the client money.

## 4. Words used in the reports

- **Entitlement**: what a holder is owed from an event
- **TDS**: tax deducted at source. Companies withhold 10% of dividends once a resident's dividends from that company in the financial year cross Rs 10,000
- **Fractional entitlement**: a bonus of 3:5 on 1,013 shares gives 607.8 new shares. Only 607 are credited. The company pools all the fractions, sells them and pays the cash later
- **Face value**: the nominal value of a share (Rs 10, Rs 2, Re 1). A split lowers it, a consolidation raises it
- **Rights entitlement**: the right to buy new shares at the issue price. It can be used (subscribe), sold (renounce) or left to lapse
- **Acceptance ratio**: in a buyback, the share of tendered shares the company actually buys
- **Custodian**: the bank or broker holding the shares, which credits the cash and shares

## 5. How each step works

**Step 1: read NSE's text** (`src/parse_events.py`). The PURPOSE field is split into parts and each part is matched to a type. `Rights 1:6 @ Premium Rs 140/-` becomes a rights issue of 1 for every 6 held at Rs 150 (face value Rs 10 plus Rs 140 premium). If the terms cannot be read safely, the event goes to the review queue.

**Step 2: mandatory entitlements** (`sql/02`). Join each event to the holdings on its record date and apply the formula for its type. A running total of each client's dividends per company per financial year decides when TDS starts.

**Step 3: voluntary elections** (`sql/03`). Work out each client's eligible quantity, compare it with their instruction, and set a status from the deadline:

| Status | Rule |
|---|---|
| Terms missing | No offer dates loaded yet |
| Over-elected | Client asked for more than they are entitled to |
| Instructed | Valid instruction received |
| Missed, default applied | Our deadline passed with no reply |
| Chase urgently | No reply and our deadline is within 5 days |
| Awaiting reply | No reply, but time remains |

**Step 4: credit reconciliation** (`sql/04`). Line up expected credits with actual credits in both directions, so missing credits and unexpected credits both show. Cash differences are checked against the TDS rule first, so a tax error is labelled as a tax error rather than a vague shortfall.

## 6. Why the tests matter

The simulation plants six credit errors and knows what each client's election status should be. The tests check that every planted error is found, nothing extra is flagged, every status is right, and the parser reads eleven real NSE wording patterns correctly.

## 7. What a real team would add next

- take the payment date from the company announcement instead of a fixed number of days
- handle non-resident clients (higher TDS, treaty rates) and clients with Form 15G/15H
- pay out cash for pooled fractions and reconcile it
- read demerger ratios from the scheme document
