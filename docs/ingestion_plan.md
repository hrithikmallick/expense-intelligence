# Ingestion Execution Plan

How the three intake channels — connected Gmail accounts, bank statements, and
credit-card statements — land as one correct transaction ledger.

Written 2026-08-10 against the live schema, not against the other plan documents.

---

## Status

| Phase | State |
|---|---|
| 1 — Foundations | **Done**, totals verified unchanged |
| 2 — Gmail multi-account | **Done**, live consent flow unverified |
| 3 — Split bank vs credit-card upload | **Done 2026-08-10** (account selection deferred) |
| 4 — Cross-source deduplication | Exact-match only (same merchant/date/amount collapses); fuzzy matching not started |
| 5 — Gmail as feeder | **Done 2026-08-10** (bounded sync, alerts + PDF attachments) |
| 6 — Celery | Deliberately deferred: sync is bounded to 90 days / 25 messages and completes in-request. Add when volume or OCR outgrows that. |

Baseline: ruff clean, **226 backend tests passing**, `npm run build` passes,
migrations `001`–`009` applied.

Phase 3 landed with the recommended defaults from section 8: statement type is an
explicit wizard step (credit-card preselected), transfer pairing stays as two flagged
rows, and Gmail history is 90 days. Account identification (financial_accounts
selection on upload) is the one Phase 3 item still open — the table exists, nothing
writes to it yet.

Phase 3/5 implementation notes:
- `app/services/statements.py` — classification in one place: transfer/income/fee/
  refund keywords, card vs bank semantics, `detect_statement_type` for attachments.
- `parse_bank_csv` reads debit and credit columns, skips bad rows and counts them;
  the job reports `partial` with `records_found`/`records_skipped` instead of a fake
  clean success.
- `POST /uploads/statements` takes `statement_type` (`credit_card` default for
  backward compatibility).
- `app/google/sync.py` — bounded targeted Gmail search, debit-alert extraction
  (credited alerts deliberately ignored as ambiguous), PDF statement attachments
  routed through the same adapters, `email_messages` dedupe so re-sync never
  double-imports. `POST /gmail/accounts/{id}/sync`, `GET /gmail/messages`.
- Live-verified: bank upload excluded salary/card-payment/self-transfer from totals;
  a real mailbox sync ran end to end against Google (token refresh + search OK; that
  inbox had no finance mail in 90 days).

## 0. What blocks correctness today

Items 1–5 below are **resolved by Phases 1 and 2**. Item 6 is what Phase 3 addresses.
Kept as written so the reasoning behind the schema is not lost.

Six things have to change before three sources can coexist. Each is a fact about the
current database or code, verified in psql.

1. **Multiple Gmail accounts cannot be stored.** `connected_accounts` is uniquely keyed
   on `(user_id, provider, provider_account_id)`, which supports many accounts, but
   `/gmail/callback` passes the app login email as `provider_account_id`. Every Gmail a
   user connects therefore overwrites the same row, and `connected_account_status` uses
   `LIMIT 1`.

2. **`transactions` has no direction or type.** Columns are date, merchant, amount,
   currency, category, source, payment_method, confidence, is_duplicate. There is no
   way to say debit vs credit, or expense vs transfer vs refund vs income. Bank
   statements are unusable without this.

3. **There is no `financial_accounts` table.** Nothing identifies "HDFC card ...4521"
   or "ICICI savings ...8890", so a transaction cannot be attributed to an account.

4. **`transactions.source` is overloaded.** It holds `'demo'`, or a filename, or an
   `uploaded_documents` UUID, as free text with no foreign key. Adding Gmail as a
   fourth meaning makes it unusable for lineage.

5. **`ingestion_jobs` cannot describe itself.** Columns are filename, status,
   records_imported. No source type, no error reason, no partial state. Section 5 of
   `feature_usecase.md` requires all three.

6. **One upload endpoint, no statement type.** `POST /uploads/statements` parses bank
   and credit-card files identically, so their opposite sign conventions cannot both be
   right.

---

## 1. The correctness trap that drives the whole design

**If a user connects Gmail, uploads their bank statement, and uploads their
credit-card statement, the naive result double- or triple-counts almost everything.**

One dinner paid by credit card produces:

| Source | Record |
|---|---|
| Credit-card statement | `SWIGGY 1,240` — the purchase |
| Gmail | bank alert email for the same purchase |
| Bank statement | nothing yet |

Then at month end:

| Source | Record |
|---|---|
| Bank statement | `HDFC CARD PAYMENT 48,300` — paying the card bill |
| Credit-card statement | `PAYMENT RECEIVED -48,300` |

A naive sum counts the dinner twice (card + email) and then counts the entire card
bill again as if it were fresh spending. Reported spend would be roughly double
reality.

Two rules follow, and everything below exists to serve them:

- **Rule A — one financial event is one transaction.** Multiple sources attach to it as
  evidence, they do not each create a row.
- **Rule B — moving money between the user's own accounts is never spending.** A card
  bill payment, a savings transfer, and a credit-card `PAYMENT RECEIVED` line are all
  transfers, excluded from spend totals.

---

## 2. Target data model

### 2.1 `financial_accounts` (new)

Identifies the account a statement belongs to, so transfers between the user's own
accounts can be recognised.

```
id, user_id, kind ('bank' | 'credit_card' | 'cash' | 'wallet'),
issuer, display_name, last_four, currency, created_at
unique (user_id, kind, issuer, last_four)
```

### 2.2 `data_sources` (new, replaces the overloaded `source` column)

One row per origin of data, whatever the channel.

```
id, user_id,
kind ('gmail' | 'upload_bank' | 'upload_credit_card' | 'manual' | 'demo'),
connected_account_id  -> connected_accounts, null for uploads
document_id           -> uploaded_documents, null for Gmail
financial_account_id  -> financial_accounts, nullable
created_at
```

### 2.3 `transactions` (extended)

Add:

```
financial_account_id  -> financial_accounts
direction             'debit' | 'credit'          -- money out of / into the account
transaction_type      'expense' | 'income' | 'transfer' | 'refund'
                      | 'payment' | 'fee' | 'interest' | 'adjustment'
counts_as_spend       boolean, generated from transaction_type
reference_number      text
card_last_four        text
posting_date          date
description           text
```

`counts_as_spend` is `true` only for `expense` and `fee`. Every dashboard and tool
total filters on it. That is Rule B enforced in one place rather than in each query.

### 2.4 `transaction_sources` (new)

Rule A. One canonical transaction, many pieces of evidence.

```
id, transaction_id -> transactions, data_source_id -> data_sources,
external_ref, raw_excerpt, confidence, created_at
unique (transaction_id, data_source_id, external_ref)
```

### 2.5 `ingestion_jobs` (extended)

```
source_type, data_source_id, status ('queued'|'processing'|'completed'
  |'partial'|'failed'), records_found, records_imported, records_skipped,
error_code, error_detail, started_at, completed_at
```

`partial` matters: a 200-row statement where 6 rows fail is not a success and not a
failure.

---

## 3. The three intake paths

All three end at the same place: a list of **raw records** handed to the shared
pipeline in section 4. Only the adapters differ.

### Path A — Gmail, multi-account

**Connect**

1. `GET /gmail/connect` → consent, read-only scope only.
2. Callback fetches the **real Google account identity** and stores it as
   `provider_account_id`. This is the fix that unlocks multiple accounts.
3. Row in `connected_accounts` + encrypted refresh token in `oauth_tokens`.
4. A `data_sources` row of kind `gmail` per connected account.

**Sync**

5. Targeted Gmail search only — never a full mailbox read. Query built from known
   financial senders and subject patterns, bounded by a date window.
6. For each matching message: store metadata, classify as alert / statement /
   invoice / receipt / refund / bill.
7. If it carries a PDF statement attachment, create an `uploaded_documents` row and
   push it down Path B or C by document type. Gmail becomes a *feeder*, not a
   separate parser.
8. Body-only messages (a bank debit alert) yield one raw record each.

**Endpoints:** `GET /gmail/accounts`, `POST /gmail/accounts/{id}/sync`,
`DELETE /gmail/accounts/{id}`. `GET /gmail/status` stays for the single-account view.

### Path B — Bank statement upload

**What makes it different:** a bank statement has money in *and* out, and most of the
"out" is not spending.

1. Upload with `statement_type=bank` and a target `financial_account_id` (or create
   one inline: issuer + last four).
2. Parse to raw records with an explicit **debit or credit** per row. CSV: map
   `debit`/`withdrawal` and `credit`/`deposit` columns. PDF: column position or sign.
3. Classify each row:
   - salary or interest credit → `income`
   - transfer to the user's own known account → `transfer`
   - **credit-card bill payment** → `transfer`, matched to the card account by issuer
     and last four
   - bank charge → `fee`
   - merchant debit → `expense`
   - reversal of an earlier debit → `refund`
4. Only `expense` and `fee` set `counts_as_spend`.

### Path C — Credit-card statement upload

**What makes it different:** it carries statement-level billing facts that no other
source has, and its sign convention is inverted relative to a bank statement.

1. Upload with `statement_type=credit_card` and the card's
   `financial_account_id`.
2. Extract **statement header**: issuer, statement period, card last four, total
   amount due, minimum due, due date, credit limit, available limit. These feed the
   bills feature later; store them now even though nothing reads them yet.
3. Parse transaction rows. A purchase is a `debit` on the card and an `expense`. A
   `PAYMENT RECEIVED` line is a `credit` and a `transfer`, never income. A merchant
   credit is a `refund`.
4. Refunds reduce the related expense rather than counting as income.

---

## 4. The shared pipeline

Every raw record from A, B, or C goes through the same six stages. This is what makes
three channels produce one consistent ledger.

```
raw record
  1. Validate      required fields present, amount parses, date in range
  2. Normalize     merchant cleanup, currency, direction, posting vs txn date
  3. Classify      transaction_type, then category and subcategory
  4. Resolve       attach financial_account, attach data_source
  5. Deduplicate   match against existing transactions (section 5)
  6. Persist       new transaction, or new transaction_source on the existing one
```

Stage 5 is the only stage that can decide "this is not a new row".

---

## 5. Deduplication across sources

Today the key is exact `(merchant, date, amount)` within a user. That is too weak the
moment a second source exists, because the same purchase arrives with a different
merchant string and a date one or two days apart.

Proposed matching, strongest signal first:

1. **Exact reference number** on the same account → same event. Decisive.
2. Same account, same amount, same currency, date within **±3 days**, and normalized
   merchant similarity above threshold → same event.
3. Same amount and date, different account → **not** a match. Two people can pay the
   same amount on the same day.

On a match, do not insert. Add a `transaction_sources` row and raise the confidence of
the surviving transaction. Keep the earliest `transaction_date` and prefer the richer
description.

The user must be able to split a wrong merge and merge two rows manually. Both are
required by section 9 of `feature_usecase.md`.

---

## 6. Phased execution

Each phase is independently shippable and leaves the app working.

### Phase 1 — Foundations — **DONE 2026-08-10**

Landed as migrations `006_accounts_and_sources`, `007_transaction_classification`,
`008_ingestion_job_detail`.

- `financial_accounts`, `data_sources`, `transaction_sources` created.
- `transactions` gained `direction`, `transaction_type`, `financial_account_id`,
  `data_source_id`, `reference_number`, `card_last_four`, `posting_date`,
  `description`, and `counts_as_spend` as a **generated** column, so the flag can
  never drift from `transaction_type` on any write path.
- `ingestion_jobs` gained `source_type`, `data_source_id`, `records_found`,
  `records_skipped`, `error_code`, `error_detail`, `started_at`, and the `partial`
  status.
- Backfill created one `data_sources` row per distinct historic `source` value and
  linked every transaction to it. **Zero orphan rows.**
- `dashboard_summary`, `month_totals`, `subscriptions`, `calculate_spending`,
  `get_category_breakdown`, and `get_merchant_breakdown` all filter on
  `counts_as_spend`. The ledger view and plain agent search deliberately do not, so a
  transfer is still visible.
- `spend_only` is a function argument rather than a field on `TransactionFilters`, so
  the model cannot decide whether a total includes transfers.
- Dashboard now returns `excluded_transfer_count` and the UI states that totals
  exclude transfers whenever any exist.

**Verified:** totals byte-identical before and after the migration across all 674
users; `counts_as_spend` reproduces the old behaviour exactly; live HTTP check showed
an injected INR 48,300 card-bill transfer leaving the total unchanged while the ledger
still listed it. 7 new tests in `test_spend_rules.py`.

### Phase 1 — original scope, for reference

- Migration `006`: `financial_accounts`, `data_sources`, `transaction_sources`.
- Migration `007`: extend `transactions` with direction, transaction_type,
  counts_as_spend, financial_account_id, data_source_id, reference_number,
  card_last_four, posting_date, description.
- Backfill: existing rows become `transaction_type='expense'`, `direction='debit'`,
  `counts_as_spend=true`, and a `data_sources` row per distinct current `source`
  value. Keep the old `source` column until Phase 4, then drop it.
- Migration `008`: extend `ingestion_jobs` with source_type, error_code,
  error_detail, records_found, records_skipped, and the `partial` status.
- Point every existing total at `counts_as_spend` so behaviour is unchanged today but
  correct once transfers exist.
- **Tests:** backfill leaves all current dashboard totals identical.

### Phase 2 — Fix Gmail multi-account — **DONE 2026-08-10**

- `refresh_token()` became `exchange_code()`, returning the mailbox address alongside
  the token. The address comes from Gmail's `users.getProfile`, because
  `gmail.readonly` alone does not include an identity claim.
- `provider_account_id` is now that address instead of the app login email, which is
  what actually unlocks multiple mailboxes.
- `GET /gmail/accounts`, `DELETE /gmail/accounts/{id}`, both user-scoped.
  `/gmail/status` and `/gmail/disconnect` kept for the single-account view.
- Connecting a mailbox also records a `data_sources` row of kind `gmail`.
- UI: the Gmail card lists every connected mailbox with **Add another** and a
  per-account Disconnect.
- A failed profile lookup is a clear 400 rather than a silent fallback to the app
  login, which would reintroduce the collision.

**Verified:** 11 tests in `test_gmail_connect.py` covering two mailboxes coexisting,
reconnecting the same mailbox not duplicating it, disconnecting one leaving the other,
one user being unable to delete another's mailbox, the stored address differing from
the app login, and the data-source record.

**Not verified:** the real Google consent flow with two live mailboxes. Needs a browser
and two Google accounts.

### Phase 2 — original scope, for reference

### Phase 3 — Split bank and credit-card upload

- `POST /uploads/statements` gains a required `statement_type` of `bank` or
  `credit_card`, plus optional account identification.
- `GET/POST /financial-accounts` so a card or account can be created and reused.
- Bank adapter with debit/credit handling and transfer classification.
- Credit-card adapter with header extraction and inverted signs.
- UI: the import wizard gains a first step — **What are you importing?** — as a card
  radio group: Bank statement / Credit-card statement. Then account selection, then
  the existing file step, review, done. The `Stepper` primitive already supports this.
- **Tests:** a bank statement containing a card payment produces a `transfer` that does
  not appear in spend; a card statement's `PAYMENT RECEIVED` likewise.

### Phase 4 — Cross-source deduplication

- Implement the section 5 matcher; write `transaction_sources` on every match.
- `POST /transactions/{id}/split` and `POST /transactions/merge`.
- UI: a transaction shows its source badges; a merged row can be split.
- Drop the legacy `transactions.source` column.
- **Tests:** the same purchase from a card statement and a bank alert yields **one**
  transaction with two sources.

### Phase 5 — Gmail as a feeder

- Targeted search, message metadata storage, financial classification.
- Attachment extraction creating `uploaded_documents`, routed into Phase 3 adapters.
- `POST /gmail/accounts/{id}/sync`.
- UI: per-account last-synced time and a Sync now action.
- **Tests:** a statement attachment arriving by Gmail produces the same transactions as
  uploading that file directly, and is deduplicated against it.

### Phase 6 — Move ingestion off the request path

- Celery + Redis. Upload and sync enqueue a job and return immediately.
- UI: the existing job list becomes live status with `partial` and error reasons, and
  a retry action.

---

## 7. UI changes summary

- **New Sources page** (`#sources`) listing every data source: Gmail accounts, bank
  accounts, cards, and recent uploads, each with status and last activity. The Import
  page keeps the upload wizard; Sources owns connections.
- **Import wizard** gains the statement-type and account steps described in Phase 3.
- **Transactions** gains a type filter (expense / income / transfer / refund) and shows
  transfers visually de-emphasised, since they are not spending.
- **Dashboard** stat cards must state they exclude transfers, or the numbers will look
  wrong to anyone who uploads a bank statement.

---

## 8. Decisions needed before Phase 3

1. **Account identification on upload.** Ask the user to pick or create the account
   every time, or attempt to detect issuer and last four from the statement and ask
   only to confirm? Detection is nicer but wrong detection silently misfiles money.
   Recommendation: detect, then require confirmation.
2. **Statement type.** Ask explicitly, or auto-detect? Recommendation: auto-detect as a
   pre-selected default, user confirms. Never silent.
3. **Transfer pairing.** When a bank debit and a card credit clearly pair, link them as
   one transfer or keep two rows flagged as transfers? Recommendation: keep two rows
   for Phase 3, link in Phase 4 with the dedup work.
4. **Historical scope for Gmail sync.** How far back on first connect? Recommendation:
   90 days, user-adjustable, to keep the first sync fast.

---

## 9. Sequencing note

Phase 1 is unavoidable groundwork and touches every existing total, so it should land
alone and be verified against current dashboard figures before anything else moves.
Phases 2 and 3 are independent of each other and can be done in either order. Phase 4
depends on 3. Phase 5 depends on 3 and benefits from 4. Phase 6 is last because it only
moves existing work off the request path.
