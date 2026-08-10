create table if not exists connected_accounts (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  provider text not null,
  provider_account_id text not null,
  email text not null,
  scopes text[] not null default '{}',
  status text not null default 'connected',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, provider, provider_account_id)
);

create table if not exists oauth_tokens (
  id uuid primary key,
  connected_account_id uuid not null unique references connected_accounts (id) on delete cascade,
  encrypted_refresh_token text not null,
  access_token_expires_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists uploaded_documents (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  source_type text not null,
  source_id text,
  filename text not null,
  mime_type text not null,
  processing_status text not null default 'processing',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists idx_connected_accounts_user
  on connected_accounts (user_id, provider);

create index if not exists idx_uploaded_documents_user
  on uploaded_documents (user_id, created_at desc);
