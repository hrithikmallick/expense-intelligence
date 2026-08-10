# Pending Features

Everything in `feature_usecase.md` that is **not built**, **partially built**, or
**built but never checked**, as of 2026-08-10.

Section numbers refer to `feature_usecase.md`. Implementation status was read from the
code, not from `implementation_plan.md`.

Current validation baseline: `ruff` clean, `pytest` 56 passed 0 skipped,
`npm run build` passes, migrations `001`–`005` applied, agent verified live against
Ollama `qwen3:4b`.

---

## 1. Built but never checked

These exist in code and could be wrong. Cheapest wins on this page.

| Item | Why it is unverified |
|------|----------------------|
| Currency rule on the subscription agent | The agent printed `$649.00` for INR data. The fix is in `FINANCIAL_SAFETY_RULES` and has a unit test, but the live model was never re-asked after the restart. |
| Whole UI in a browser | `npm run build` passes and the API is curl-verified, but nobody has clicked through login → upload → correct a transaction → chat. |
| `services/parsing.py` | **Zero test coverage.** No test touches `parse_csv_statement`, `parse_date`, or `parse_amount`. This is the path that turns a statement into money figures. |
| `services/intelligence.py` | **Zero test coverage.** `normalize_merchant`, `categorize`, and `duplicate_key` are untested. |
| Non-CSV upload rejection | `.xlsx` rejection is tested; other unsupported types are still not exhaustively tested. |
| Duplicate detection | `mark_duplicates` has no test at all. |
| Migration runner idempotency | No test proves a second run is a no-op, or that a failed migration rolls back cleanly. |
| Session expiry | `expires_at` is enforced in SQL but no test advances time to prove an expired session is rejected. |

---

## 2. Not implemented at all

### Data sources (§4)

- **Gmail finance fetch (§4.1).** Gmail OAuth connect/status/disconnect exists with
  encrypted refresh-token storage, but email search, attachment fetch, reconnect
  recovery, and UI wiring are not built yet.
- **Bank statement upload (§4.3).** No distinction between expense, income, transfer,
  refund, or reversal. Self-transfers would count as spending.
- **Invoice and receipt upload (§4.4).** No image or PDF handling, no line-item
  extraction, no linking to an existing transaction.
- **Manual expense entry (§4.5).** No endpoint and no UI. Cash spending cannot be
  recorded at all.
- **Banking API (§4.6).** Explicitly deferred by the spec. Fine.

### Financial features

- **Bill and due-date tracking (§14).** No `bills` table, no due-date extraction, no
  upcoming-bill list, no "approaching due date" warning, no bill↔payment linking.
- **Budget management (§15).** No `budgets` table. No overall budget, category budgets,
  savings target, usage tracking, or overspend projection.
- **Expense forecasting (§18).** No month-end projection.
- **Can-I-afford-it (§19).** Not started.
- **Unusual transaction detection (§20).** No anomaly signals, no user
  valid/suspicious/ignored feedback loop.
- **Refund tracking (§21).** No `refunds` table, no refund lifecycle, no
  promised-but-not-received view. A refund would currently be counted as ordinary data
  rather than reducing the related expense.
- **Reimbursement and business expense (§22).** No expense tagging, no report, no export.
- **Shared expenses (§23).** Deferred by the spec. Not started.
- **Web search (§24).** No tool, no source-link display, no rule enforcement that
  private data never reaches the search provider.

### Platform

- **Redis (§28).** Not running, not configured.
- **Background processing (§28).** Every upload is handled synchronously inside the
  request. A large statement will block the request.
- **Rate limiting (§33 Phase 7).** None.
- **Audit record of important actions (§30).** Tool calls are recorded per message, but
  logins, uploads, corrections, and deletions are not audited.
- **Account and data deletion (§30).** A user cannot delete their data or their account.
  `on delete cascade` is in the schema, but no endpoint triggers it.
- **HTTPS / production config (§30).** `SESSION_COOKIE_SECURE` defaults false and there
  is no production profile.
- **Logging policy (§30).** The rule "never log card numbers, tokens, or full payloads"
  is not enforced anywhere, because there is no logging configuration at all.

---

## 3. Partially implemented

### Statement upload and extraction (§4.2, §6)

Works: CSV and first-pass PDF upload, deterministic, with a per-file ingestion job.

Missing:
- **PDF parsing depth.** A generic deterministic parser exists, but it is not
  issuer-specific and will miss many real statement layouts.
- **Excel parsing.** Also rejected, despite being listed.
- **Issuer-specific parsers.** One generic column-mapping parser handles everything.
- **LLM fallback** for unclear structure, and the required validation of any
  LLM-produced amount against the source document.
- **Statement-level fields.** Card issuer, statement period, card suffix, total due,
  minimum due, due date, credit limit, available limit are never extracted.
- **Transaction fields.** §6 lists 23; roughly 13 exist. Absent: financial account id,
  source id, posting date, description, subcategory, payment-method detail, card last
  four, reference number, location, and a categorization confidence separate from
  extraction confidence.
- **Raw record retention.** Only `merchant_raw` is kept, not the original row, so full
  traceability is not possible.

### Confidence scoring (§6, §8)

`confidence` is a **hardcoded constant**: `0.78` for every CSV row, `0.86` by default.
Nothing computes it. The frontend review filter thresholds at `0.8`, so today every CSV
import is flagged for review and every seeded row is not, regardless of actual quality.
The review UI is real; the signal driving it is not.

### Merchant normalization (§7)

Works: a four-entry alias map (`amzn`, `amazon`, `swiggy`, `netflix`) plus title-casing.

Missing:
- Removal of payment-gateway prefixes, location suffixes, and bank formatting.
- **Learning from user corrections.** The spec requires remembering a correction and
  applying it to future matching transactions. A correction currently updates one row
  and nothing else. No rules table exists.

### Categorization (§8)

Works: six keyword rules, user-correctable.

Missing:
- 19 categories are suggested; 6 are implemented.
- **Subcategories** are not supported at all.
- **User-specific rules taking priority** over the general model.
- Optional LLM classification.
- Category correction does not influence any future transaction.

### Duplicate detection (§9)

Works: exact `(merchant, date, amount)` match within one user, flagged not deleted.

Missing:
- Reference number, card suffix, currency, and a time-difference tolerance. Same
  purchase a day apart, or via a different source, will not match.
- **Canonical transaction with multiple source references.** No `transaction_sources`
  table, so the "one event, many sources" model in §9 does not exist.
- Manual merge, and un-merging a false positive.

### Dashboard (§10)

Present: total spending, transaction count, category breakdown, merchant breakdown,
recent transactions, current-vs-previous month, subscriptions, two insights.

Missing: total income, remaining budget, credit-card outstanding, upcoming bills,
savings rate, daily and weekly trends, payment-method distribution, unusual
transactions, pending refunds.

### Assistant (§11)

Works: intent → tool → verified number → explanation, over a real model.

Missing:
- **Follow-up context. The agent has no memory.** `run_agent_chat` stores both messages
  and returns a stable `conversation_id`, but calls `agent.run(message)` with the
  current message only. Prior turns are never replayed. A follow-up like "and last
  month?" cannot work. Storage exists; the read path does not.
- Highlighting the largest contributing transactions alongside a total.
- The response no longer returns transaction rows, so the UI cannot drill through
  from an answer.

### Transaction search (§12)

Works: category, merchant, min/max amount, and date range, as validated filters the
agent fills in. SQL is never model-generated.

Missing filters: payment method, account, card, transaction type, and source. The
frontend "filter" box is a client-side substring match over already-loaded rows, not a
query.

### Subscription detection (§13)

Works: groups by merchant, flags a merchant with 3+ transactions or the `Subscriptions`
category.

Missing:
- **Real interval detection.** Frequency is the hardcoded string `"Monthly"` and the
  next date is always `latest + 30 days`. Quarterly, half-yearly, and annual patterns
  are not detected and would be mislabelled monthly.
- Amount-similarity checking, so an irregular merchant with 3+ visits is called a
  subscription.
- Duplicate-subscription flagging, and price-increase flagging.
- Subscriptions are recomputed on read and never stored, so there is no history.

### Spending comparison (§17)

Works: current vs previous calendar month, total only.

Missing: week, quarter, and year comparisons; percentage change; per-category and
per-merchant deltas; and the explanation of *why* spending moved.

### Insights (§16)

Works: two derived strings — largest category, and detected recurring merchants.

Missing: month-over-month category shifts, merchant frequency changes, aggregate cost
of many small subscriptions, higher-than-normal bills, the calculation trail behind
each insight, and the ability to open the related transactions.

### Agent architecture (§25, §26)

Works: two specialists (transaction, subscription), deterministic routing, five tools,
untrusted-content rules, tool-call audit.

Missing tools from the §25 list of 14: compare spending periods, get upcoming bills,
track refunds, detect unusual transactions, get budget status, forecast monthly
spending, analyze planned purchase, search public web, search Gmail.

Missing agent roles from §26: ingestion, statement parsing, classification, budget,
anomaly, and recommendation. The router agent is written as a prompt but not wired.

### Frontend (§27)

Works: login/register, dashboard, upload, transaction list with review filter and
inline correction, chat.

Missing: a real router (everything is one scrolling page with anchors), a Gmail connect
page, a settings page for managing sources, and clear per-source processing state.

### Error handling (§31)

Works: `400` on unsupported upload, `failed` job status, `503` when the model is down.

Missing: partial-completion status, a stored reason per failed record, user-triggered
retry, and the "reconnect Gmail" path.

---

## 4. Database entities not yet created (§29)

Exists: `users`, `sessions`, `transactions`, `ingestion_jobs`, `conversations`,
`messages`, `schema_migrations`.

Missing: `financial_accounts`, `data_sources`, `transaction_sources`, `merchants`,
`categories`, `budgets`, `subscriptions`, `bills`, `refunds`, `insights`.

`subscriptions` and `insights` are computed on every read rather than stored, which is
why no history or trend over them is possible.

---

## 5. MVP scope gap (§32)

Of the MVP list, still missing:

- Identifying financial emails and statement attachments
- Credit-card due-date extraction
- UI wiring for Gmail connect

Everything else on the §32 list is in place.

---

## 6. The §34 demo cannot complete yet

| Demo step | Status |
|---|---|
| Log in | Works |
| Upload a credit-card statement | CSV and first-pass PDF support |
| Extract transactions | Works |
| Show total and category breakdown | Works |
| Detect recurring payments | Works, but frequency is always "Monthly" |
| Ask how much was spent on food | Works, correct figure from a tool |
| Connect Gmail | Backend OAuth flow built; UI wiring still pending |
| Identify a credit-card bill email | **Not built** |
| Show due date and total due | **Not built** |

The demo stops at the Gmail step.

---

## 7. Suggested order

1. **Test the untested money path.** `services/parsing.py` and
   `services/intelligence.py` decide every figure in the product and have no tests.
   Cheapest risk reduction available.
2. **Give the agent conversation memory.** The storage is already there; only the read
   path is missing. Small change, and §11 currently does not hold without it.
3. **Re-check the currency fix live, and click through the UI.** Minutes of work.
4. **PDF statement parsing + credit-card bill tracking.** These close most of the
   remaining §32 MVP gap and unblock the demo's second half.
5. **Google SSO, then Gmail.** The largest remaining chunk. Needs real Google Cloud
   credentials.
6. **Celery + Redis** once PDF and Gmail work exists to move off the request path.
7. Budgets, forecasting, anomalies, refunds — the §15–§21 feature block.

---

## 8. Known issues not tied to a feature

- **Confidence is fake** (see §3 above). Any review workflow built on it is built on a
  constant.
- **`subscriptions()` and `dashboard_summary()` load every transaction into Python** to
  aggregate. Fine at demo size, will not hold at real volume; these belong in SQL.
- **`backend/.env` holds a real-looking `OPENAI_API_KEY`** on a commented line. It is
  correctly gitignored and was never committed, but it should be rotated and removed.
- **Model latency is 1m40s–2m per turn** on `qwen3:4b` locally. Too slow to demo.
- **Tool selection is loose.** The model answered a spending question via
  `get_category_breakdown_tool` rather than `calculate_spending_tool`. Correct answer,
  but worth watching as more tools are added.
