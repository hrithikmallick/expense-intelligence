# Implementation Plan

## Plan Review (2026-08-07)

The original "Next" list was reviewed against the actual code. It was directionally
right but had four defects, now corrected in the list below.

1. **Ordering bug.** The LLM factory was listed after the Agno agent. The agent cannot
   be built without a model provider, so the factory now comes first.
2. **Migrations were missing.** The rule "avoid migrations until the schema becomes
   painful" had already expired. `init_db()` used `create table if not exists`, which
   cannot add a column to an existing table, so step 2 (add `user_id`) was impossible
   against a persistent Docker volume. A stdlib SQL migration runner was added instead
   of an ORM, which keeps the "no ORM yet" decision intact.
3. **Tests were deferred to Phase 7.** Too late for money math. pytest was pulled
   forward to now.
4. **Two steps were the same screen.** "Upload review" and "transaction corrections"
   were merged into one step.

Also folded in: prompt-injection handling (`feature_usecase.md` §30) belongs at the
agent step, not in Phase 7 hardening.

## Done

### Upload review and transaction correction UI — started 2026-08-10

- Added inline merchant/category correction controls in the transaction table.
- Wired the UI to existing user-scoped `PATCH /transactions/{id}`.
- Added a low-confidence marker for imported transactions with confidence below `0.8`.
- Added a review-only transaction filter with a low-confidence count.
- Verified `npm run build` after the frontend change.

Still pending for this slice:

- Better success/error feedback per edited row.

### Dashboard improvement — completed 2026-08-10

- Added backend-calculated current month spending.
- Added backend-calculated previous month spending.
- Added backend-calculated month-over-month difference.
- Added merchant breakdown display to the dashboard.
- Added a test for month comparison fields and arithmetic.
- Verified:
  - `uv run ruff check .`
  - `uv run pytest -q` — 24 passed.
  - `npm run build`

### Safe backend tool/query layer — completed 2026-08-10

- Added typed `TransactionFilters`.
- Added safe, parameterized backend tool functions:
  - `calculate_spending`
  - `search_transactions`
  - `get_category_breakdown`
  - `get_merchant_breakdown`
  - `find_subscriptions`
- Kept LLM and Agno out of this layer.
- Updated placeholder `/agent/chat` to call `calculate_spending` instead of doing inline totals.
- Added tests for filtering, spending calculation, breakdowns, and subscription lookup.
- Verified:
  - `uv run ruff check .`
  - `uv run pytest -q` — 28 passed.

### LLM factory and model switching — completed 2026-08-10

- Added `app/llm/factory.py`.
- Added config-driven model resolution by agent name.
- Supports provider settings for:
  - OpenAI
  - Ollama
- Defaults local development to Ollama `qwen3:4b`.
- Returns minimal Agno-ready model settings without constructing network clients yet.
- Added tests for default Ollama config, agent-specific OpenAI config, agent-specific
  Ollama config, and unsupported provider rejection.
- Verified:
  - `uv run ruff check .`
  - `uv run pytest -q` — 32 passed.

### Agno multi-agent layer — completed 2026-08-10

- Added Agno dependency plus OpenAI and Ollama provider clients.
- Added small agent modules:
  - Router Agent
  - Transaction Query Agent
  - Subscription Agent
- Added focused prompts for router, transaction, and subscription responsibilities.
- Agno tools close over `user_id` and call only the safe financial tool layer.
- `/agent/chat` now runs through the Agno manager.
- Runtime note: live chat requires a configured provider:
  - Ollama running locally with the configured model, default `qwen3:4b`, or
  - OpenAI environment/API key configured.
- Added tests for routing, specialist tool boundaries, and Agno model construction.
- Verified:
  - `uv run ruff check .`
  - `uv run pytest -q` — 36 passed.

### Authentication and per-user ownership — completed 2026-08-07

- Added a stdlib SQL migration runner (`app/db.py: run_migrations`) plus
  `app/migrations/*.sql`, tracked in a `schema_migrations` table and applied in
  filename order on startup. Replaces the old `init_db()` + `@app.on_event("startup")`
  (deprecated) with a `lifespan` handler.
- `001_baseline.sql` reproduces the original `transactions` / `ingestion_jobs` schema
  so the runner applies cleanly to both a fresh and an already-seeded database.
- `002_auth_and_ownership.sql` adds `users` and `sessions`, adds `user_id` to
  `transactions` and `ingestion_jobs` as `not null` with `on delete cascade`, and parks
  any pre-auth rows on a locked `legacy@local` account rather than deleting them.
- Added `app/security.py`: scrypt password hashing (stdlib `hashlib`, no new
  dependency), constant-time verification, and session tokens stored only as SHA-256
  fingerprints so a database leak cannot replay a session.
- Added `app/auth.py`: HttpOnly + SameSite=Lax session cookie helpers and a
  `CurrentUser` dependency. Matches `feature_usecase.md` §30, which specifies session
  cookies rather than tokens in local storage.
- Added `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me`.
- Every data route now requires `CurrentUser`; only `/health` stays public.
- Rewrote `app/repositories.py` so every read and write is filtered by `user_id`,
  including `update_transaction`, which now scopes by `id and user_id` so one user
  cannot edit another's row.
- Hardened `update_transaction` against column injection with an `EDITABLE_COLUMNS`
  whitelist instead of interpolating caller-supplied dict keys.
- Removed the `mark_duplicates()` full-table rewrite from `list_transactions`. It ran
  on every single read. It now runs on insert and after a correction, and only writes
  rows whose flag actually changed.
- Failed uploads now mark the ingestion job `failed` instead of leaving it `processing`.
- `insights()` no longer hardcodes the string "Netflix appears to be a recurring
  monthly payment"; it derives recurring merchants from detected subscriptions.
- Demo seed data is now created per account on registration, gated by `SEED_DEMO_DATA`.
- Frontend: added a login/register gate, `credentials: "include"` on every request,
  401 handling that returns to the sign-in screen, and a sign-out control.
- Added pytest with 23 tests covering password hashing, anonymous rejection on every
  protected route, cookie flags, duplicate email, wrong password, case-insensitive
  email login, logout invalidation, and cross-user read/write isolation.

#### Verified

- `uv run ruff check .` — passes.
- `uv run pytest -q` — 23 passed.
- `npm run build` — passes after the frontend auth rewrite.
- Migrations applied: `001_baseline`, `002_auth_and_ownership` present in
  `schema_migrations`; `transactions.user_id` confirmed `not null` with a foreign key.
- Live server via curl: anonymous dashboard `401` → register `201` with an HttpOnly
  cookie → dashboard returns that user's totals → logout `204` → dashboard `401`.

#### Not verified

- The auth screen and the credentialed fetches have not been exercised in a browser.
- Note that `pytest` silently **skips** the 18 database tests when Postgres is down,
  reporting "5 passed". Always check the skip count.

### Earlier

- Read `feature_usecase.md` and scoped the first MVP around expense intelligence.
- Created `frontend/` and `backend/` folders.
- Built a simple React/Vite frontend with:
  - Dashboard summary
  - Category breakdown
  - Statement CSV upload
  - Transaction list and filter
  - Subscription display
  - Assistant chat panel
- Built a FastAPI backend using `uv`.
- Added Ruff validation for backend code.
- Added Docker Postgres for persistence.
- Added minimal backend modules:
  - `app/main.py` for API routes
  - `app/db.py` for database connection and schema setup
  - `app/repositories.py` for database queries
  - `app/services/parsing.py` for CSV statement parsing
  - `app/services/intelligence.py` for merchant/category logic
  - `app/schemas.py` for request/response models
- Added startup schema creation for:
  - `transactions`
  - `ingestion_jobs`
- Added demo seed transactions.
- Added CSV upload into Postgres.
- Added deterministic backend calculations for dashboard and assistant answers.
- Added basic merchant normalization, categorization, duplicate detection, and subscription detection.
- Added `.gitignore`.
- Verified:
  - `uv run ruff check .`
  - `npm run build`
  - Docker Postgres health
  - Backend health, dashboard, chat, and upload endpoints

## Next

Steps 1 and 2 of the original list (authentication, user-owned data) are done. The
remainder is renumbered below with the plan-review corrections applied.

0. Confirm the auth screen works in a browser.
   - Sign in at `http://127.0.0.1:5173`, not `localhost:5173`. The session cookie is
     bound to the `127.0.0.1` host and will not be sent from `localhost`.
   - HTTP verification passes: register `201`, dashboard `200`, logout `204`.

1. Upload review and transaction corrections. *(was steps 3 and 4; same screen)*
   - Keep CSV support first.
   - Store low-confidence imported transactions and surface them for review.
   - Allow the user to update category and merchant from the frontend.
     `PATCH /transactions/{id}` already exists and is user-scoped; the UI now calls it.
   - Store the correction on the transaction first. Add reusable correction rules only
     when repeated corrections justify it.

2. Expand dashboard.
   - Monthly total, category totals, merchant totals, recent transactions,
     recurring subscriptions, basic insights.
   - Add current-vs-previous month comparison, which the MVP scope requires and the
     dashboard still lacks.
   - Every total stays a backend calculation.
   - Current-vs-previous month comparison is now done.

3. Build the safe query/tool layer. *(was step 6)*
   - Build this as typed, validated filter functions, not as a keyword text mapper.
     The agent supplies the parameters later, so nothing here gets thrown away.
   - Start with category, merchant, amount, and date-range filters.
   - Never generate SQL from the LLM.
   - Done for the initial transaction/subscription tools.

4. Add Google SSO login.
   - Keep existing email/password auth.
   - Add Google as another sign-in method using the existing HttpOnly session cookie.
   - Add Google OAuth env config:
     - `GOOGLE_CLIENT_ID`
     - `GOOGLE_CLIENT_SECRET`
     - `GOOGLE_AUTH_REDIRECT_URI`
   - Add a migration for Google identity linkage.
   - Add routes:
     - `GET /auth/google/start`
     - `GET /auth/google/callback`
   - Create or reuse a user from the verified Google email.
   - Do not request Gmail scopes in the SSO step.

5. Add Google connected account and Gmail permission flow.
   - Read-only Gmail OAuth is separate from SSO.
   - Add env config:
     - `GOOGLE_GMAIL_REDIRECT_URI`
   - Add tables for connected accounts and encrypted OAuth tokens.
   - Add routes:
     - `GET /gmail/connect`
     - `GET /gmail/callback`
     - `GET /gmail/status`
     - `DELETE /gmail/disconnect`
   - Store refresh tokens encrypted before saving.
   - Request minimum Gmail read-only scope.

6. Add Gmail finance email fetch.
   - Search finance-related emails only, using targeted Gmail queries and known sender patterns.
   - Do not read every email.
   - Do not send private email content to web search or LLM.
   - Store message metadata in PostgreSQL.
   - Fetch matching PDF attachments and create ingestion jobs.

7. Add uploaded document storage.
   - Add `uploaded_documents`.
   - For dev, store files locally under an ignored storage directory.
   - Store metadata in PostgreSQL:
     - user_id
     - source type
     - filename
     - MIME type
     - storage path
     - processing status
   - Later, replace local storage with S3-compatible storage if needed.

8. Add PDF statement parsing.
   - Start deterministic first.
   - Add `pdfplumber`.
   - Parse PDF text/tables into normalized transaction candidates.
   - Start with one generic credit-card statement parser.
   - Extract statement fields only when present:
     - issuer
     - statement period
     - total due
     - minimum due
     - due date
     - card suffix
   - Use LLM only as fallback for unclear structure, never as the source of truth for totals.

9. Add credit-card bill tracking.
   - Store bill amount and due date when parsed from statement or Gmail.
   - Add `bills` table.
   - Link bills to uploaded documents and source messages.
   - Show upcoming bills in dashboard.

10. Add the LLM factory and model switching. *(moved up from step 11)*
   - Must land before the agent. The agent cannot be built without a model provider.
   - Provider factory for LLM clients, supporting OpenAI and Ollama.
   - Each agent requests a model by agent name; the factory resolves the provider.
   - Provider settings live in environment/config, never in route handlers.
   - Done as config resolution only; Agno model construction comes with the Agno step.

11. Add the Agno conversational agent layer.
   - Agno does conversational routing and tool calling only.
   - No document processing, financial calculations, database access, Gmail sync, or
     background jobs inside the agent.
   - Agno tools call the step 3 functions.
   - Store conversation and tool-call audit data in PostgreSQL.
   - Treat email, statement, and web content as untrusted. Instructions found inside
     ingested content must never override system instructions
     (`feature_usecase.md` §30). This is a step-7 requirement, not Phase 7 hardening.
   - Replace the placeholder `/agent/chat`, which is currently a hardcoded
     `if "food" in message` branch, not an agent.
   - Initial Agno layer is done for router, transaction query, and subscription agents.
     Conversation storage and tool-call audit records are still pending.

12. Add Celery background jobs.
   - Redis as broker/result backend, through Docker.
   - Covers PDF processing, OCR, Gmail sync, normalization, duplicate detection,
     subscription detection, and insight generation.

13. Add review and approval for parsed statement transactions.
   - Reuse the existing low-confidence transaction review UI.
   - Add review status if needed:
     - `pending_review`
     - `approved`
     - `rejected`
   - Let the user correct merchant/category before final import when confidence is low.

14. Add conversation storage and tool-call audit.
   - Add tables:
     - `conversations`
     - `agent_messages`
     - `tool_execution_audit`
   - Store which specialist agent was used and which backend tool was called.
   - Never store secrets or complete raw email/statement payloads in audit logs.

## Main Feature Plan: Google SSO + Gmail + PDF Statements

This is the main product path from the current foundation to the desired demo.

### Target Demo Flow

1. User signs in with Google.
2. User connects Gmail read-only.
3. Backend searches finance-related Gmail messages only.
4. Backend finds a statement email with a PDF attachment.
5. Backend stores the attachment as an uploaded document.
6. A background job parses the PDF statement.
7. Extracted transactions are normalized and saved to PostgreSQL.
8. Low-confidence rows appear in the review UI.
9. Dashboard updates with spending totals, merchant/category breakdowns, subscriptions,
   and upcoming bill due date.
10. User asks the assistant a financial question.
11. Agno routes the request to a specialist agent.
12. The specialist calls safe backend tools.
13. The answer is explained from verified PostgreSQL data.

### Required Database Additions

Add these through new numbered migrations only.

```text
google_identities
  id
  user_id
  google_sub
  email
  created_at

connected_accounts
  id
  user_id
  provider
  provider_account_id
  email
  scopes
  status
  created_at
  updated_at

oauth_tokens
  id
  connected_account_id
  encrypted_refresh_token
  access_token_expires_at
  created_at
  updated_at

email_messages
  id
  user_id
  connected_account_id
  provider_message_id
  sender
  subject
  received_at
  has_attachments
  created_at

uploaded_documents
  id
  user_id
  source_type
  source_id
  filename
  mime_type
  storage_path
  processing_status
  created_at
  updated_at

bills
  id
  user_id
  uploaded_document_id
  issuer
  amount_due
  minimum_due
  due_date
  status
  created_at
  updated_at
```

### Required Backend Modules

```text
backend/app/google/
  oauth.py            # Google OAuth URL/callback helpers
  sso.py              # Google login profile handling
  gmail.py            # Gmail API calls and targeted search

backend/app/documents/
  storage.py          # Local dev file storage
  pdf.py              # PDF text/table extraction
  statement_parser.py # Deterministic statement parsing

backend/app/workers/
  celery_app.py
  tasks.py
```

### Required Dependencies

Add only when implementing the related step.

```text
google-auth
google-auth-oauthlib
google-api-python-client
cryptography
pdfplumber
celery
redis
```

### OAuth Scope Rules

- Google SSO uses profile/email scopes only.
- Gmail connection uses Gmail read-only scope.
- Gmail scopes are not requested during login.
- User can disconnect Gmail at any time.
- Refresh tokens are encrypted before storage.

### Gmail Search Rules

Use targeted queries such as:

```text
filename:pdf newer_than:180d
(statement OR invoice OR receipt OR bill OR refund OR subscription)
```

Sender patterns can be added gradually for known banks, cards, merchants, and utilities.

### PDF Parsing Rules

- CSV remains supported.
- PDF parsing starts deterministic.
- LLM fallback is allowed only when parser confidence is low.
- LLM output must be validated against extracted source text/tables.
- Financial totals shown in UI must come from backend calculations.

## How We Build

- Build only the next required MVP slice.
- Reuse existing functions and modules before adding new ones.
- Prefer Python standard library where enough.
- Use Postgres through small repository functions.
- Avoid an ORM while the schema stays small. Migrations are now required: schema
  changes go in a new numbered `app/migrations/*.sql` file, never by editing an
  applied one.
- Every new table carrying user data needs `user_id not null` with
  `on delete cascade`, and every query that reads it must filter on `user_id`.
- Cover new financial logic with a test as it is written, not in Phase 7.
- Keep API responses calculated by backend queries.
- Keep the frontend simple and connected to real backend endpoints.
- Use Agno only for conversational agent orchestration and tool calling.
- Keep financial calculations in backend services/repositories, never inside the agent prompt.
- Use Celery + Redis only for long-running or retryable work.
- Use PostgreSQL as the source of truth for all persisted product data.
- Run validation after each meaningful backend/frontend change:

```powershell
docker compose up -d postgres
cd backend
uv sync
uv run ruff check .
uv run pytest -q
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

`pytest` skips the database tests when Postgres is unreachable and still reports a
pass. Check the skip count: a healthy run is 23 passed, 0 skipped.

```powershell
cd frontend
npm install
npm run build
npm run dev
```

## Current Decision Log

- Database is now required because uploaded financial data should persist between runs.
- Docker is used only for Postgres.
- Redis will be added through Docker when Celery background jobs are introduced.
- ORM is not added yet because the schema is still small. Plain SQL migration files
  were added instead, because `create table if not exists` cannot alter an existing
  table and the persistent Docker volume made that a blocker.
- Sessions are server-side rows in Postgres with an HttpOnly cookie, not JWTs, because
  `feature_usecase.md` §30 asks for secure HttpOnly session cookies and because
  server-side sessions can be revoked on logout. Redis can take over this table later.
- Passwords use stdlib `hashlib.scrypt` rather than bcrypt/argon2, to honour the
  "prefer the standard library" rule without weakening the hash.
- Gmail is now unblocked; auth and user ownership are in place.
- Agno is selected for the conversational agent and tool-calling layer only.
- Celery is selected for long-running/background jobs.
- LLM provider integration will use a factory style so agents can switch between OpenAI and Ollama.

## Architecture Rules

- PostgreSQL is the source of truth for:
  - users
  - financial accounts
  - uploaded documents
  - transactions
  - merchants
  - categories
  - subscriptions
  - bills
  - refunds
  - budgets
  - conversations
  - agent messages
  - ingestion jobs
  - tool execution audit records
- Agno must not directly own:
  - document processing
  - financial calculations
  - database access
  - Gmail synchronization
  - background processing
- Agno may:
  - understand the user message
  - select the correct backend tool
  - call safe tool functions
  - explain verified backend results
- Celery workers own long-running processing.
- Redis supports Celery and temporary job state only.
- Backend services own deterministic business logic.
- Repositories own database reads/writes.
- Route handlers stay thin.

## Current Backend Modules

```text
backend/app/
  main.py             # Routes only, thin
  auth.py             # Session cookie helpers and the CurrentUser dependency
  security.py         # scrypt hashing, session tokens, token fingerprints
  config.py           # Environment-backed settings
  db.py               # Connection helper and the migration runner
  repositories.py     # All SQL, every query scoped by user_id
  schemas.py          # Request/response models
  migrations/
    001_baseline.sql
    002_auth_and_ownership.sql
  services/
    parsing.py        # CSV statement parsing
    intelligence.py   # Merchant normalization, categorization, duplicate keys

backend/tests/
  conftest.py         # TestClient and per-user fixtures, skips without Postgres
  test_security.py    # Password hashing
  test_auth.py        # Auth flow and cross-user isolation
```

`repositories.py` is carrying users, sessions, transactions, and ingestion jobs. Split
it per aggregate once bills, budgets, and refunds land.

## Planned Backend Modules

```text
backend/app/agent/
  __init__.py
  manager.py          # Agno manager agent setup
  prompts.py          # Agent instructions
  tools.py            # Safe tool wrappers only

backend/app/llm/
  __init__.py
  factory.py          # Provider/model factory
  settings.py         # LLM config loading

backend/app/workers/
  __init__.py
  celery_app.py       # Celery configuration
  tasks.py            # Background task entry points
```

## LLM Factory Shape

```text
AGENT_MANAGER_PROVIDER=openai
AGENT_MANAGER_MODEL=gpt-4.1-mini

AGENT_LOCAL_PROVIDER=ollama
AGENT_LOCAL_MODEL=llama3.1
OLLAMA_BASE_URL=http://127.0.0.1:11434
```

The agent code should request a model by agent name. The factory decides whether that agent uses OpenAI or Ollama.
