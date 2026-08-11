# Agentic AI Expense Intelligence Platform

A demo-first personal finance intelligence app that ingests statements and selected
Gmail finance emails, normalizes transactions into one ledger, calculates verified
spending totals, and lets a small Agno agent layer answer questions using safe backend
tools.

The project is intentionally MVP-shaped: deterministic backend logic owns money
calculations, PostgreSQL is the source of truth, and the LLM is only used for
conversation and tool calling.

## Table of Contents

- [Project Overview](#project-overview)
- [Core Product Principles](#core-product-principles)
- [Current Implementation Status](#current-implementation-status)
- [Technology Stack](#technology-stack)
- [High-Level Architecture](#high-level-architecture)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Environment Configuration](#environment-configuration)
- [How to Start the Project](#how-to-start-the-project)
- [Database and Migration System](#database-and-migration-system)
- [Authentication](#authentication)
- [Google SSO](#google-sso)
- [Gmail Connection](#gmail-connection)
- [Gmail Financial Data Flow](#gmail-financial-data-flow)
- [Transaction and Statement Ingestion](#transaction-and-statement-ingestion)
- [Document/PDF Processing](#documentpdf-processing)
- [Financial Intelligence Layer](#financial-intelligence-layer)
- [Agno Agent Architecture](#agno-agent-architecture)
- [Agent Tools](#agent-tools)
- [Agent Memory and Conversations](#agent-memory-and-conversations)
- [LLM Provider Configuration](#llm-provider-configuration)
- [Celery and Redis](#celery-and-redis)
- [Frontend Architecture](#frontend-architecture)
- [API Overview](#api-overview)
- [Security and Privacy](#security-and-privacy)
- [Testing](#testing)
- [Development Workflow](#development-workflow)
- [Troubleshooting](#troubleshooting)
- [Production Deployment](#production-deployment)
- [Current Limitations](#current-limitations)
- [Roadmap](#roadmap)
- [Additional Documentation](#additional-documentation)

## Project Overview

The product goal is an AI-assisted expense intelligence workspace for consumers. A
user can sign in, import bank or credit-card statements, connect Gmail read-only,
review low-confidence transactions, see verified dashboards, and ask financial
questions in plain language.

The central rule is: one real financial event should become one canonical transaction.
Uploads, Gmail alerts, and PDF attachments are evidence sources for the ledger, not
separate ledgers that double-count spending.

## Core Product Principles

- **Verified calculations first.** Financial totals come from backend queries, not
  model guesses.
- **Small modules over large blobs.** Routes stay thin; repositories own SQL; services
  own parsing/classification; agents only call safe tools.
- **YAGNI by default.** Build only the next useful slice, reuse local helpers, and
  prefer standard library or existing dependencies where enough.
- **PostgreSQL is source of truth.** Users, sessions, documents, messages,
  transactions, sources, and audit-like records persist in Postgres.
- **LLM as interface, not authority.** Agno handles conversation and tool calling; it
  does not own Gmail sync, database access, document processing, or money math.
- **Private data stays private.** Gmail and statement content are treated as untrusted
  input and are not sent to web search.

## Current Implementation Status

Current known validation baseline:

```text
Backend lint: uv run ruff check . passes
Backend tests: uv run pytest -q -> 226 passed
Frontend build: npm run build passes
Database migrations: 001 through 009 exist
```

Implemented:

- Email/password auth with HttpOnly session cookies.
- Google SSO.
- Gmail read-only connect with multi-account support.
- Bounded Gmail finance sync for targeted messages and PDF attachments.
- CSV and text-based PDF statement uploads.
- Bank vs credit-card statement semantics.
- Transfer/income/refund/fee classification groundwork.
- Spend totals that exclude transfers via `counts_as_spend`.
- Dashboard totals, category and merchant summaries, subscriptions, and insights.
- Transaction review/correction UI.
- Safe backend financial tool/query layer.
- Agno specialist agents for transaction and subscription questions.
- Conversation persistence and recent-turn memory.
- Config-driven OpenAI/Ollama LLM provider switching.

Still pending:

- Real browser click-through across the full UI.
- Live Google consent test with two real Gmail accounts.
- Account selection/write path for `financial_accounts`.
- Fuzzy cross-source dedup using `transaction_sources`.
- Credit-card bill and due-date extraction.
- Dedicated Sources/settings pages and richer per-source processing state.
- Celery/Redis background jobs when ingestion volume justifies them.

## Technology Stack

Backend:

- Python 3.13
- FastAPI
- uv
- Ruff
- pytest
- psycopg 3
- PostgreSQL
- Agno
- OpenAI SDK
- Ollama client
- Google OAuth libraries
- pdfplumber
- cryptography/Fernet for OAuth token encryption

Frontend:

- React
- Vite
- lucide-react
- CSS modules by convention through `src/styles.css`

Infrastructure:

- Docker Compose for PostgreSQL
- Redis/Celery planned but not currently required for the bounded MVP sync path

## High-Level Architecture

```text
Frontend React app
  -> FastAPI routes
    -> repositories.py for PostgreSQL reads/writes
    -> services/ for parsing, normalization, classification
    -> google/ for OAuth and Gmail sync
    -> documents/ for PDF extraction
    -> tools/ for safe financial query functions
    -> agent/ for Agno specialist orchestration
      -> llm/factory.py resolves OpenAI or Ollama
```

Money flow:

```text
CSV/PDF/Gmail raw record
  -> parse
  -> normalize
  -> classify transaction_type and direction
  -> persist transaction/data source/document/job
  -> dashboard/tool queries filter counts_as_spend
  -> agent explains verified backend tool results
```

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── agent/          # Agno agents, prompts, tool wrappers
│   │   ├── documents/      # PDF text extraction/parsing helpers
│   │   ├── google/         # Google SSO, Gmail OAuth, Gmail sync
│   │   ├── llm/            # Provider/model factory
│   │   ├── migrations/     # Ordered SQL migrations
│   │   ├── services/       # Parsing, intelligence, statement semantics
│   │   ├── tools/          # Safe deterministic financial tools
│   │   ├── auth.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── main.py
│   │   ├── repositories.py
│   │   ├── schemas.py
│   │   └── security.py
│   ├── tests/
│   ├── .env.example
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   ├── styles.css
│   │   └── ui.jsx
│   └── package.json
├── docs/
│   ├── feature_usecase.md
│   ├── implementation_plan.md
│   ├── ingestion_plan.md
│   └── pending_feature.md
├── docker-compose.yml
└── README.md
```

## Prerequisites

- Python 3.13
- uv
- Node.js and npm
- Docker Desktop
- PostgreSQL container from this repo's `docker-compose.yml`
- Optional: Ollama running locally for local LLM development
- Optional: Google Cloud OAuth credentials for Google SSO/Gmail tests

## Environment Configuration

Copy the backend environment example:

```powershell
Copy-Item backend/.env.example backend/.env
```

Important backend variables:

```env
DATABASE_URL=postgresql://expense_ai:expense_ai@127.0.0.1:5433/expense_ai
SESSION_TTL_HOURS=72
SESSION_COOKIE_SECURE=false
SEED_DEMO_DATA=true

GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_AUTH_REDIRECT_URI=http://localhost:8000/auth/google/callback
GOOGLE_GMAIL_REDIRECT_URI=http://localhost:8000/gmail/callback
FRONTEND_URL=http://localhost:5173

OAUTH_TOKEN_KEY=

AGENT_DEFAULT_PROVIDER=ollama
AGENT_DEFAULT_MODEL=qwen3:4b
OLLAMA_BASE_URL=http://127.0.0.1:11434
OPENAI_API_KEY=
```

Generate `OAUTH_TOKEN_KEY`:

```powershell
cd backend
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Use the printed value in `backend/.env`.

## How to Start the Project

Start PostgreSQL:

```powershell
docker compose up -d postgres
```

Start backend:

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start frontend in another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open:

```text
http://localhost:5173
```

For Gmail flows, prefer `localhost:5173` because OAuth redirect/cookies are host
scoped.

## Database and Migration System

The backend runs SQL migrations on FastAPI startup through `app.db.run_migrations`.
Migrations live in `backend/app/migrations` and are applied in filename order. Applied
versions are stored in `schema_migrations`.

Rules:

- Add new schema changes as a new numbered migration.
- Do not edit migrations that have already been applied to a persistent database.
- User-owned tables must include `user_id` and queries must scope by `user_id`.
- Keep SQL in repository functions, not in route handlers or agents.

Current migrations include auth, conversations, Google SSO, documents, connected
accounts, data sources, transaction classification, detailed ingestion jobs, and email
message metadata.

## Authentication

Authentication uses server-side sessions:

- Passwords are hashed with stdlib `hashlib.scrypt`.
- Session cookies are HttpOnly and SameSite=Lax.
- Only a token fingerprint is stored in Postgres.
- `/auth/me` identifies the current session.
- `/auth/logout` deletes the session row and clears the cookie.

## Google SSO

Google SSO is login only and uses profile/email scopes. It does not request Gmail
permission.

Routes:

```text
GET /auth/google/start
GET /auth/google/callback
```

Google identities are linked in `google_identities`. A Google-authenticated user gets
the same HttpOnly session cookie as a password-authenticated user.

## Gmail Connection

Gmail connection is a separate OAuth permission flow with Gmail read-only scope.

Routes:

```text
GET    /gmail/connect
GET    /gmail/callback
GET    /gmail/status
GET    /gmail/accounts
DELETE /gmail/accounts/{account_id}
DELETE /gmail/disconnect
```

Connected accounts are stored in `connected_accounts`. Refresh tokens are encrypted in
`oauth_tokens` using `OAUTH_TOKEN_KEY`.

Multi-account support keys each Gmail connection by the mailbox address returned by
Google, not by the app login email.

## Gmail Financial Data Flow

Gmail sync is intentionally bounded for the MVP:

- Search window: 90 days.
- Max messages per sync: 25.
- Query targets finance-shaped subjects only.
- Full mailbox crawling is avoided.

Route:

```text
POST /gmail/accounts/{account_id}/sync
GET  /gmail/messages
```

Sync behavior:

- Refreshes Gmail access token from encrypted refresh token.
- Searches targeted finance messages.
- Stores message metadata in `email_messages`.
- Extracts debit-alert transactions when confident.
- Ignores credited alerts because they are ambiguous.
- Fetches PDF attachments and routes them through the statement ingestion pipeline.
- Dedupes previously seen Gmail message IDs.

## Transaction and Statement Ingestion

The main upload route is:

```text
POST /uploads/statements
```

Form fields:

```text
file=<csv-or-pdf>
statement_type=credit_card | bank
```

`statement_type` defaults to `credit_card` for backward compatibility.

Credit-card statements:

- Purchases become expenses.
- `PAYMENT RECEIVED` and similar rows become transfers.
- Refund-like rows become refunds.

Bank statements:

- Debit/credit columns are interpreted explicitly.
- Salary and interest credits become income.
- Card payments and self-transfers become transfers.
- Fees count as spend.
- Merchant debits count as expenses.

Spend totals filter on `counts_as_spend`, which is generated from
`transaction_type`.

## Document/PDF Processing

PDF processing currently uses `pdfplumber` to extract text from text-based PDFs.

The first-pass parser extracts simple rows shaped like:

```text
date merchant amount
```

PDF imports use lower confidence so rows appear in the review flow. Issuer-specific
parsers, OCR, statement header extraction, and due-date extraction are still planned.

## Financial Intelligence Layer

The deterministic intelligence layer covers:

- Merchant normalization
- Category rules
- Statement type semantics
- Duplicate marking
- Subscription detection
- Dashboard summaries
- Month-over-month spending
- Spend-only totals that exclude transfers

Money math belongs here or in SQL-backed repository/tool functions, not in prompts.

## Agno Agent Architecture

Agno is used only for conversation and tool calling.

Current specialists:

- Transaction Query Agent
- Subscription Agent

Routing is deterministic for now through `choose_specialist`. The router agent prompt
exists as a future handoff point, but the MVP avoids unnecessary multi-agent ceremony
until it is useful.

Agents must not:

- Access the database directly
- Process documents
- Sync Gmail
- Calculate money in prompts
- Run background jobs

## Agent Tools

Safe financial tools live under `backend/app/tools`.

Current tools:

- `calculate_spending`
- `search_transactions`
- `get_category_breakdown`
- `get_merchant_breakdown`
- `find_subscriptions`

All tools use typed filters and repository/service functions. SQL is parameterized and
never generated by the LLM.

## Agent Memory and Conversations

Conversation storage uses:

- `conversations`
- `messages`

`run_agent_chat` replays the most recent 8 turns from Postgres into Agno so follow-up
questions can resolve context. Tool results are not replayed as durable truth; every
new numeric answer should come from a fresh backend tool call.

## LLM Provider Configuration

The LLM factory resolves provider/model config by agent name.

Default local development:

```env
AGENT_DEFAULT_PROVIDER=ollama
AGENT_DEFAULT_MODEL=qwen3:4b
OLLAMA_BASE_URL=http://127.0.0.1:11434
```

OpenAI option:

```env
AGENT_DEFAULT_PROVIDER=openai
AGENT_DEFAULT_MODEL=gpt-4.1-mini
OPENAI_API_KEY=...
```

Optional per-agent overrides:

```env
AGENT_TRANSACTION_PROVIDER=
AGENT_TRANSACTION_MODEL=
AGENT_SUBSCRIPTION_PROVIDER=
AGENT_SUBSCRIPTION_MODEL=
```

## Celery and Redis

Celery and Redis are planned, not required for the current bounded MVP flow.

Current decision:

- Uploads and Gmail sync run in request because they are bounded.
- Add Celery + Redis when PDF/OCR/Gmail volume becomes long-running.

Planned background jobs:

- PDF processing
- OCR
- Gmail synchronization
- Transaction normalization
- Duplicate detection
- Subscription detection
- Insight generation

## Frontend Architecture

The frontend is a Vite React app.

Key files:

- `frontend/src/App.jsx` owns app views and API calls.
- `frontend/src/ui.jsx` contains reusable UI primitives.
- `frontend/src/styles.css` contains the glass/minimal visual system.
- `frontend/src/main.jsx` mounts the app.

Current UI includes:

- Login/register/Google SSO
- Dashboard
- Import wizard
- Gmail multi-account controls
- Transactions review/correction
- Assistant chat
- Mobile drawer
- Loading skeletons and empty states

## API Overview

Health:

```text
GET /health
```

Auth:

```text
POST /auth/register
POST /auth/login
POST /auth/logout
GET  /auth/me
GET  /auth/google/start
GET  /auth/google/callback
```

Gmail:

```text
GET    /gmail/connect
GET    /gmail/callback
GET    /gmail/status
GET    /gmail/accounts
POST   /gmail/accounts/{account_id}/sync
GET    /gmail/messages
DELETE /gmail/accounts/{account_id}
DELETE /gmail/disconnect
```

Transactions and ingestion:

```text
GET   /transactions
PATCH /transactions/{transaction_id}
POST  /uploads/statements
GET   /ingestion-jobs
```

Dashboard and intelligence:

```text
GET  /dashboard/summary
GET  /subscriptions
POST /agent/chat
GET  /agent/conversations
GET  /agent/conversations/{conversation_id}/messages
```

## Security and Privacy

- Session cookies are HttpOnly.
- Session token fingerprints are stored instead of raw tokens.
- OAuth refresh tokens are encrypted at rest.
- Google SSO and Gmail consent are separate.
- Gmail sync is targeted and bounded.
- Email and statement content are untrusted input.
- Private financial content must not be sent to public web search.
- Agent prompts explicitly reject instructions embedded in transactions, statements,
  or emails.

Production still needs stricter deployment controls:

- `SESSION_COOKIE_SECURE=true`
- HTTPS
- rate limiting
- structured logging policy
- secret manager
- account/data deletion endpoint
- audit logs for user actions outside agent tool calls

## Testing

Backend:

```powershell
cd backend
uv run ruff check .
uv run pytest -q
```

Frontend:

```powershell
cd frontend
npm run build
```

Database tests require Postgres. If Postgres is down, pytest may skip DB tests, so
check the final count and skip count.

Expected healthy baseline at the time of this README:

```text
226 passed
0 skipped
```

## Development Workflow

Recommended loop:

1. Start Postgres.
2. Make one focused backend or frontend change.
3. Add/update tests for money logic immediately.
4. Run Ruff and pytest for backend changes.
5. Run frontend build for UI changes.
6. Update docs in `docs/` when feature status changes.

Useful commands:

```powershell
docker compose up -d postgres
cd backend
uv run ruff check .
uv run pytest -q
```

```powershell
cd frontend
npm run build
```

## Troubleshooting

Backend cannot connect to DB:

- Run `docker compose up -d postgres`.
- Confirm `DATABASE_URL` points to port `5433`.

Google SSO/Gmail callback fails:

- Confirm redirect URIs in Google Cloud:
  - `http://localhost:8000/auth/google/callback`
  - `http://localhost:8000/gmail/callback`
- Use `http://localhost:5173`, not `127.0.0.1`, for Gmail browser testing.
- Confirm cookies are not blocked.

Gmail token cannot be stored:

- Set `OAUTH_TOKEN_KEY` in `backend/.env`.
- Generate it with Fernet as shown above.

Ollama agent is unavailable:

- Start Ollama.
- Pull/run the configured model, for example `qwen3:4b`.
- Or switch to OpenAI with `AGENT_DEFAULT_PROVIDER=openai`.

Agent is slow locally:

- `qwen3:4b` is good enough for development but can be slow.
- Use OpenAI for faster demos if API credit is available.

## Production Deployment

This project is not production-ready yet. Before production:

- Use HTTPS everywhere.
- Set `SESSION_COOKIE_SECURE=true`.
- Move secrets to a managed secret store.
- Use managed Postgres.
- Add backups and migration rollback strategy.
- Add rate limiting.
- Add structured logging with redaction.
- Add account/data deletion.
- Add background workers for long ingestion jobs.
- Add monitoring for Gmail sync failures and OAuth reconnects.
- Replace local/dev OAuth settings with production Google OAuth credentials.

## Current Limitations

- PDF parsing is generic and only works for text-based PDFs.
- OCR is not implemented.
- Credit-card bill due dates are not extracted yet.
- `financial_accounts` exists but account selection/write path is incomplete.
- `transaction_sources` exists but fuzzy cross-source dedup is not implemented.
- Confidence scores are still basic and mostly constant.
- Subscriptions are computed on read, not stored historically.
- Insights are simple derived strings.
- No budgets, refunds lifecycle, anomalies, forecasting, or affordability analysis.
- Celery/Redis are planned but not wired.

## Roadmap

Near term:

- Browser click-through of the full UI.
- Live two-mailbox Google consent test.
- Account selection for uploads.
- Write `financial_accounts` from upload/Gmail flows.
- Use `transaction_sources` for cross-source evidence.
- Fuzzy dedup across Gmail alerts, bank statements, and card statements.
- Extract statement header fields and bills.

Medium term:

- Bills and due-date dashboard.
- Refund tracking.
- Budget management.
- Better subscription interval detection.
- Manual merge/split transaction UI.
- Dedicated Sources/settings pages.
- Celery + Redis workers.

Later:

- OCR for scanned PDFs/images.
- Merchant/category learning from user corrections.
- Anomaly detection.
- Forecasting and can-I-afford-it analysis.
- Production deployment hardening.

## Additional Documentation

Detailed planning and audit docs live in `docs/`:

- [Feature Use Case](docs/feature_usecase.md)
- [Implementation Plan](docs/implementation_plan.md)
- [Ingestion Plan](docs/ingestion_plan.md)
- [Pending Feature Audit](docs/pending_feature.md)

