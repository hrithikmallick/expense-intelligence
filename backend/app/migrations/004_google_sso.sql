-- Google SSO identity links. Gmail permission is intentionally separate.

create table if not exists google_identities (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  google_sub text not null unique,
  email text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_google_identities_user
  on google_identities (user_id);
