# Pending Features

Everything in `feature_usecase.md` that is **not built**, **partially built**, or
**built but never checked**, re-audited 2026-08-10 after ingestion Phases 1 and 2.

Section numbers refer to `feature_usecase.md`. Status was read from the code and the
live database, not from the other plan documents.

Baseline: `ruff` clean, **182 tests passing, 0 skipped**, `npm run build` passes,
migrations `001`–`008` applied, 22 routes, agent verified live against Ollama
`qwen3:4b` including a follow-up question resolved from conversation memory.

**Closed 2026-08-10:** the untested money path now has 95 tests, and the assistant has
conversation memory. One real bug was found and fixed in the process — see below.

---

## 0. Closed 2026-08-10: the two headline gaps

**Bank vs credit-card statements now work.** The upload wizard asks which document it
is; a bank statement's salary, self-transfers, and card-bill payments are classified
and kept out of spending (live-verified: ₹90,000 salary + ₹68,300 of transfers
excluded, totals moved only by the real purchases). Bad bank rows are skipped and
counted, and the job reports `partial` instead of a fake clean success.

**Gmail now actually reads email.** Per-mailbox Sync now button, bounded targeted
search (90 days, 25 messages, finance-shaped subjects only), debit-alert extraction
into transactions, PDF statement attachments routed through the statement adapters,
re-sync dedupe via `email_messages`. Live-verified end to end against real Google.
Credited alerts are deliberately ignored (ambiguous between income/refund/transfer).

Celery was evaluated and deliberately deferred: the bounded sync completes in-request.

Still schema-only: `financial_accounts` and `transaction_sources` have no write sites.
Account selection on upload and fuzzy cross-source dedup are the remaining ingestion
work (exact merchant/date/amount matches already collapse).

---

## 1. Built but never checked

| Item | Why it is unverified |
|------|----------------------|
| **Whole UI in a browser** | `npm run build` passes, all views render under SSR, and the API is curl-verified, but nobody has clicked through login → import → correct → chat in a real browser. Hover, drawer animation, and responsive behaviour are unexercised. |
| **Real Google consent with two mailboxes** | Multi-account is covered by 11 tests using a faked exchange. The live OAuth round trip with two actual Gmail accounts has never been run. |
| Migration runner idempotency | No test proves a second run is a no-op, or that a failed migration rolls back cleanly. |
| Session expiry | `expires_at` is enforced in SQL but no test advances time to prove an expired session is rejected. |

`services/parsing.py`, `services/intelligence.py`, and `mark_duplicates` were on this
list and are now covered by 95 tests across `test_intelligence.py`, `test_parsing.py`,
and `test_duplicates.py`.

### Bug found by that work, now fixed

`parse_amount("Rs. 1240")` returned **0.1240**. The old regex stripped letters but kept
the `.` from `Rs.`, leaving `.1240`, which parsed as a fraction — a 10,000x under-count
on one of the most common Indian statement formats. Replaced with a single anchored
match that requires the currency prefix to contain no digits. Ambiguous European
formatting like `1.240,50` now raises a clear 400 instead of silently importing
`1.24050`.

### Limitations those tests pinned down, not yet fixed

- **One bad row aborts the whole import.** A single malformed date or amount in a
  500-row statement raises, so nothing is imported. Contradicts §5, and the `partial`
  job status exists for exactly this and is never set.
- **Skipped rows are silent.** Rows missing a required column are dropped with no
  count and no message; `ingestion_jobs.records_skipped` is never written.
- **Merchant aliases over-match.** Any name containing an alias is rewritten, so
  "Amazonia Coffee House" becomes "Amazon".
- **Category keywords over-match.** "prime" belongs to Subscriptions, so
  "PRIME STEAKHOUSE" is categorised as a subscription.
- **Slashed dates are read day-first**, so a US-formatted statement is misread and
  nothing detects it.
- **`parse_amount` discards the sign.** Correct for card statements, and the reason
  direction has to come from the adapter in ingestion Phase 3.

---

## 2. Not implemented at all

### Data sources (§4)

- **Gmail finance fetch (§4.1).** Connect, multi-account, status, disconnect, and
  encrypted refresh-token storage all work. **Email search, message classification,
  attachment fetch, and reconnect-on-expiry do not exist.** Connecting a mailbox
  currently has no effect on your data.
- **Bank statement upload (§4.3).** Schema is ready; the adapter is not. No
  debit/credit handling, no transfer classification, no `statement_type` on the upload
  endpoint. See section 0.
- **Invoice and receipt upload (§4.4).** No image handling, no line-item extraction, no
  linking to an existing transaction.
- **Manual expense entry (§4.5).** No endpoint, no UI. Cash cannot be recorded.
- **Banking API (§4.6).** Deferred by the spec.

### Financial features

- **Bill and due-date tracking (§14).** No `bills` table, no due-date extraction, no
  upcoming-bill list, no warning, no bill↔payment linking.
- **Budget management (§15).** No `budgets` table, no budgets of any kind.
- **Expense forecasting (§18).** Not started.
- **Can-I-afford-it (§19).** Not started.
- **Unusual transaction detection (§20).** Not started.
- **Refund tracking (§21).** `transaction_type='refund'` exists as a value, but there
  is no `refunds` table, no lifecycle, no promised-but-not-received view, and no logic
  reducing the original expense.
- **Reimbursement and business expense (§22).** No tagging, no report, no export.
- **Shared expenses (§23).** Deferred by the spec.
- **Web search (§24).** No tool, no source links, no rule keeping private data out.

### Platform

- **Redis and background processing (§28).** Uploads and any future Gmail sync run
  synchronously inside the request. A large statement blocks it.
- **Rate limiting.** None.
- **Audit of important actions (§30).** Agent tool calls are recorded per message;
  logins, uploads, corrections, connects, and disconnects are not.
- **Account and data deletion (§30).** `on delete cascade` is in the schema but no
  endpoint triggers it. A user cannot delete their data or their account.
- **HTTPS / production profile (§30).** `SESSION_COOKIE_SECURE` defaults false.
- **Logging policy (§30).** "Never log card numbers, tokens, or full payloads" is
  unenforced because there is no logging configuration at all.

---

## 3. Partially implemented

### Statement extraction (§4.2, §6)

Works: CSV and text-based PDF, deterministic, per-file ingestion job and document
record, clear 400s for unreadable files.

Missing:
- **Bank vs credit-card distinction.** One code path for both.
- **Statement-level fields.** Issuer, statement period, card suffix, total due, minimum
  due, due date, credit limit, available limit — none extracted. Bills depend on these.
- **Issuer-specific parsers.** One generic regex handles every PDF layout.
- **Excel.** Rejected, though §4.2 lists it.
- **LLM fallback** for unclear structure, with source validation of any amount.
- **Transaction fields.** §6 lists 23. The columns now exist for most, but the parsers
  populate roughly 13; `card_last_four`, `reference_number`, `posting_date`,
  `description`, subcategory, and location are still never filled.
- **Raw record retention.** Only `merchant_raw` is kept, not the original line.

### Confidence scoring (§6, §8)

Still a **hardcoded constant**: `0.78` for CSV rows, `0.62` for PDF rows, `0.86`
default. Nothing computes it. The review filter thresholds at `0.8`, so *every*
imported row is flagged for review and every seeded row is not, regardless of quality.
The review UI is real; the signal driving it is not.

### Merchant normalization (§7)

Works: a **four-entry** alias map plus title-casing.

Missing: gateway prefixes, location suffixes, bank formatting, and — required by §7 —
**learning from user corrections**. A correction updates one row and teaches the system
nothing. No rules table.

### Categorization (§8)

Works: **six** keyword rules, user-correctable.

Missing: the other 13 suggested categories, subcategories entirely, user-specific rules
taking priority, and optional LLM classification. A correction influences nothing
future.

### Duplicate detection (§9)

Works: exact `(merchant, date, amount)` within one user, flagged not deleted.

Missing:
- Reference number, card suffix, currency, and date tolerance. The same purchase from
  two sources, or a day apart, will not match.
- **`transaction_sources` exists but nothing writes to it**, so the "one event, many
  sources" model in §9 is schema-only.
- Manual merge and un-merge.

### Dashboard (§10)

Present: total spending, counted-transaction count, excluded-transfer count, category
and merchant breakdown, recent transactions, current-vs-previous month, subscriptions,
two insights. Totals correctly exclude transfers and say so.

Missing: total income, remaining budget, credit-card outstanding, upcoming bills,
savings rate, daily and weekly trends, payment-method distribution, unusual
transactions, pending refunds.

### Assistant (§11)

Works: intent → tool → verified figure → explanation, over a real model, with
untrusted-content rules and tool-call audit. Spend tools respect Rule B, so the
assistant cannot report a different number than the dashboard.

**Conversation memory now works.** `run_agent_chat` replays the last 8 turns from
Postgres as `List[Message]` into `agent.run(input=...)`. Agno's own store was
deliberately not used, so the architecture rule that the agent owns no database access
still holds. Only role and content are replayed — tool results are not, so no figure
can survive from an earlier answer instead of being re-derived. Verified live: turn 1
"How much did I spend on food?" returned INR 1,240.00, and turn 2 "What about
shopping?" — a bare fragment — resolved correctly to INR 5,299.00 with a fresh tool
call.

Missing:
- Highlighting the largest contributing transactions alongside a total.
- Drill-through from an answer to its transactions.
- History is capped at 8 turns with no summarisation, so a very long thread loses its
  early context.

### Transaction search (§12)

Works: category, merchant, min/max amount, date range as validated filters.

Missing: payment method, account, card, transaction type, and source filters. The
frontend search box is still a client-side substring match over loaded rows.

### Subscription detection (§13)

Works: groups by merchant, flags 3+ occurrences or the `Subscriptions` category.

Missing: **real interval detection** — frequency is the hardcoded string `"Monthly"`
and the next date is always `latest + 30 days`, so quarterly and annual patterns are
mislabelled. Also no amount-similarity check, no duplicate-subscription flag, no
price-increase flag, and no stored history.

### Spending comparison (§17) and insights (§16)

Comparison is current vs previous month, total only — no week, quarter, year,
percentage change, per-category delta, or explanation of *why*. Insights are two
derived strings with no calculation trail and no drill-through.

### Agent architecture (§25, §26)

Two specialists and five tools. Missing from the §25 list of 14: compare periods,
upcoming bills, track refunds, detect unusual, budget status, forecast, analyze planned
purchase, web search, Gmail search. Missing agent roles from §26: ingestion, statement
parsing, classification, budget, anomaly, recommendation.

### Frontend (§27)

Works: login/register with Google SSO, dashboard, import wizard with Gmail
multi-account, transactions with review filter and inline correction, assistant, mobile
drawer, skeletons and empty states.

Missing: a dedicated Sources page, a settings page, and per-source processing state.

### Error handling (§31)

Works: clear 400s for unreadable CSV/PDF and unsupported types, `failed` job status,
Gmail failures returned to the app rather than as raw JSON, 503 when the model is down.

Missing: the `partial` status is in the schema but never set; no stored reason per
failed record; no user-triggered retry; no Gmail reconnect-on-expiry path.

---

## 4. Database entities (§29)

**Exists:** `users`, `sessions`, `google_identities`, `transactions`,
`ingestion_jobs`, `conversations`, `messages`, `connected_accounts`, `oauth_tokens`,
`uploaded_documents`, `financial_accounts`, `data_sources`, `transaction_sources`,
`schema_migrations`.

**Written to by application code:** all of the above **except** `financial_accounts`
and `transaction_sources`, which are schema-only groundwork.

**Still missing:** `merchants`, `categories`, `budgets`, `bills`, `refunds`,
`insights`, and a stored `subscriptions` table. Subscriptions and insights are
recomputed on every read, which is why no history or trend over them is possible.

---

## 5. MVP scope gap (§32)

Still missing from the §32 list:

- Gmail **identification of financial emails and statement attachments** (connect works;
  reading does not)
- Credit-card **due-date extraction**

PDF statement parsing is now present, so it has come off this list.

---

## 6. The §34 demo

| Demo step | Status |
|---|---|
| Log in | Works, password or Google SSO |
| Upload a credit-card statement | Works, CSV and text PDF |
| Extract transactions | Works |
| Show total and category breakdown | Works |
| Detect recurring payments | Works, but frequency is always "Monthly" |
| Ask how much was spent on food | Works, correct figure from a tool |
| Connect Gmail | **Connect works; it does not ingest anything yet** |
| Identify a credit-card bill email | **Not built** |
| Show due date and total due | **Not built** |

The demo now runs to the Gmail step and stops there.

---

## 7. Recommended order

1. ~~Test the untested money path~~ — **done**, 95 tests, one 10,000x bug fixed.
2. ~~Give the agent conversation memory~~ — **done**, verified live.
3. **Ingestion Phase 3** — split bank vs credit-card upload. This is what makes
   `transaction_type` real rather than theoretical, and closes section 0.
4. **Click through the UI in a browser**, and run the real Google consent flow with two
   mailboxes.
5. **Ingestion Phases 4 and 5** — cross-source dedup, then Gmail as a feeder. These
   complete the three-channel story.
6. **Bills and due dates**, which finishes the §32 MVP and the §34 demo.
7. Budgets, forecasting, anomalies, refunds — the §15–§21 block.
8. **Celery** once there is enough long-running work to justify it.

---

## 8. Known issues not tied to a feature

- **Confidence is fake** (section 3). Any review workflow built on it rests on a
  constant.
- **`subscriptions()` and `dashboard_summary()` load every transaction into Python** to
  aggregate. Fine at demo size, will not hold at real volume; these belong in SQL.
- **`transactions.source` is still the legacy overloaded column**, now duplicated by
  `data_source_id`. Scheduled for removal in ingestion Phase 4.
- **`backend/.env` holds a real-looking `OPENAI_API_KEY`** on a commented line.
  Correctly gitignored and never committed, but it should be rotated and removed.
- **Model latency is ~1m23s per turn** on `qwen3:4b` locally. Too slow to demo; switch
  `AGENT_DEFAULT_PROVIDER=openai` when speed matters.
- **Gmail requires browsing at `localhost:5173`**, not `127.0.0.1:5173`, because the
  session cookie is host-scoped and the redirect URI is registered on `localhost`.
