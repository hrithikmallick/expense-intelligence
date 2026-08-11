-- Gmail sync: remember which messages have been seen so a re-sync never
-- reprocesses or double-imports, and record when each mailbox last synced.

create table if not exists email_messages (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  connected_account_id uuid not null references connected_accounts (id) on delete cascade,
  gmail_message_id text not null,
  thread_id text,
  sender text not null default '',
  subject text not null default '',
  received_at timestamptz,
  classification text not null default 'other',
  has_attachments boolean not null default false,
  transactions_imported integer not null default 0,
  processed_at timestamptz,
  created_at timestamptz not null default now(),
  unique (connected_account_id, gmail_message_id)
);

create index if not exists idx_email_messages_user
  on email_messages (user_id, received_at desc);

alter table connected_accounts
  add column if not exists last_synced_at timestamptz;
