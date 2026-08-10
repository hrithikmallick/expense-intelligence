-- Authentication plus per-user ownership of every financial record.

create table if not exists users (
  id uuid primary key,
  email text not null unique,
  password_hash text not null,
  display_name text not null,
  created_at timestamptz not null default now()
);

create table if not exists sessions (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  token_hash text not null unique,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_sessions_user on sessions (user_id);

alter table transactions
  add column if not exists user_id uuid references users (id) on delete cascade;
alter table ingestion_jobs
  add column if not exists user_id uuid references users (id) on delete cascade;

-- Rows imported before auth existed have no identifiable owner. Park them on a
-- locked account rather than deleting them; 'locked' is not a valid scrypt hash,
-- so verify_password() can never match and nobody can sign in as this user.
do $$
declare legacy_id uuid;
begin
  if exists (select 1 from transactions where user_id is null)
     or exists (select 1 from ingestion_jobs where user_id is null) then
    insert into users (id, email, password_hash, display_name)
    values (gen_random_uuid(), 'legacy@local', 'locked', 'Pre-auth import')
    on conflict (email) do nothing;
    select id into legacy_id from users where email = 'legacy@local';
    update transactions set user_id = legacy_id where user_id is null;
    update ingestion_jobs set user_id = legacy_id where user_id is null;
  end if;
end $$;

alter table transactions alter column user_id set not null;
alter table ingestion_jobs alter column user_id set not null;

create index if not exists idx_transactions_user
  on transactions (user_id, transaction_date desc);
create index if not exists idx_ingestion_jobs_user
  on ingestion_jobs (user_id, created_at desc);
