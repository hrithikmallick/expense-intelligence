-- Financial accounts, a single origin record for every channel, and the evidence
-- table that lets one financial event carry several sources.

create table if not exists financial_accounts (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  kind text not null check (kind in ('bank', 'credit_card', 'cash', 'wallet')),
  issuer text not null default '',
  display_name text not null,
  last_four text not null default '',
  currency text not null default 'INR',
  created_at timestamptz not null default now(),
  unique (user_id, kind, issuer, last_four)
);

create index if not exists idx_financial_accounts_user
  on financial_accounts (user_id, kind);

-- One row per origin of data, whatever the channel. Replaces the overloaded
-- transactions.source text column, which held 'demo', a filename, or a document id.
create table if not exists data_sources (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  kind text not null check (
    kind in (
      'gmail',
      'upload_statement',
      'upload_bank',
      'upload_credit_card',
      'manual',
      'demo'
    )
  ),
  connected_account_id uuid references connected_accounts (id) on delete set null,
  document_id uuid references uploaded_documents (id) on delete set null,
  financial_account_id uuid references financial_accounts (id) on delete set null,
  label text not null default '',
  created_at timestamptz not null default now()
);

create index if not exists idx_data_sources_user on data_sources (user_id, kind);
create index if not exists idx_data_sources_label on data_sources (user_id, label);

-- Rule A: one financial event is one transaction; every source that reported it
-- attaches here as evidence rather than creating another row.
create table if not exists transaction_sources (
  id uuid primary key,
  transaction_id uuid not null references transactions (id) on delete cascade,
  data_source_id uuid not null references data_sources (id) on delete cascade,
  external_ref text not null default '',
  raw_excerpt text not null default '',
  confidence numeric(4,2) not null default 0.80,
  created_at timestamptz not null default now(),
  unique (transaction_id, data_source_id, external_ref)
);

create index if not exists idx_transaction_sources_txn
  on transaction_sources (transaction_id);
