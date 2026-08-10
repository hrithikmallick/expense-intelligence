-- Conversation history and tool-call audit for the agent layer.

create table if not exists conversations (
  id uuid primary key,
  user_id uuid not null references users (id) on delete cascade,
  title text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_conversations_user
  on conversations (user_id, created_at desc);

create table if not exists messages (
  id uuid primary key,
  conversation_id uuid not null references conversations (id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  agent text,
  tool_calls jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists idx_messages_conversation
  on messages (conversation_id, created_at);
