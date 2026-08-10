-- Baseline schema. Matches what the old init_db() created so this applies
-- cleanly to both a fresh database and one already carrying demo data.

create table if not exists ingestion_jobs (
  id uuid primary key,
  filename text not null,
  status text not null,
  records_imported integer not null default 0,
  created_at timestamptz not null default now(),
  completed_at timestamptz
);

create table if not exists transactions (
  id uuid primary key,
  transaction_date date not null,
  merchant_raw text not null,
  merchant text not null,
  amount numeric(12,2) not null,
  currency text not null default 'INR',
  category text not null,
  source text not null,
  payment_method text not null default 'Credit Card',
  confidence numeric(4,2) not null default 0.86,
  is_duplicate boolean not null default false,
  created_at timestamptz not null default now()
);

create index if not exists idx_transactions_lookup
  on transactions (merchant, transaction_date, amount);
