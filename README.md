# Agentic AI Expense Intelligence MVP

This demo implements the first product slice from `feature_usecase.md`.

## What Works

- FastAPI backend with deterministic dashboard calculations
- Docker Postgres persistence
- Startup schema creation and demo seed data
- CSV statement upload
- Merchant normalization and basic categorization
- Duplicate detection
- Subscription detection
- Transaction search/filtering
- Assistant endpoint that calls a backend spending calculation
- React/Vite frontend for the dashboard, upload, transactions, and chat

## Run Backend

```powershell
docker compose up -d postgres
cd backend
uv sync
uv run ruff check .
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Run Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

## CSV Format

The MVP accepts CSV files with columns like:

```csv
date,merchant,amount
2026-08-01,Swiggy,1240
2026-08-03,Amazon,5299
```
