-- Direction and type on every transaction, so a bank statement can be read correctly
-- and so money moved between the user's own accounts is never counted as spending.

alter table transactions
  add column if not exists financial_account_id uuid
    references financial_accounts (id) on delete set null,
  add column if not exists data_source_id uuid
    references data_sources (id) on delete set null,
  add column if not exists direction text not null default 'debit',
  add column if not exists transaction_type text not null default 'expense',
  add column if not exists reference_number text,
  add column if not exists card_last_four text,
  add column if not exists posting_date date,
  add column if not exists description text;

alter table transactions
  add constraint transactions_direction_check
  check (direction in ('debit', 'credit'));

alter table transactions
  add constraint transactions_type_check
  check (
    transaction_type in (
      'expense', 'income', 'transfer', 'refund',
      'payment', 'fee', 'interest', 'adjustment'
    )
  );

-- Rule B lives here and nowhere else. Every spend total filters on this column, so
-- the definition of "spending" cannot drift between queries. Generated, so it can
-- never disagree with transaction_type.
alter table transactions
  add column if not exists counts_as_spend boolean
  generated always as (transaction_type in ('expense', 'fee')) stored;

create index if not exists idx_transactions_spend
  on transactions (user_id, counts_as_spend, transaction_date desc);

-- Backfill: give every pre-existing row an origin. Historic rows are all card-style
-- expenses, which is what the old code assumed, so the column defaults above already
-- describe them correctly.
insert into data_sources (id, user_id, kind, document_id, label)
select
  gen_random_uuid(),
  existing.user_id,
  case
    when existing.source = 'demo' then 'demo'
    else 'upload_statement'
  end,
  document.id,
  existing.source
from (select distinct user_id, source from transactions) as existing
left join uploaded_documents as document on document.id::text = existing.source;

update transactions
set data_source_id = data_sources.id
from data_sources
where data_sources.user_id = transactions.user_id
  and data_sources.label = transactions.source
  and transactions.data_source_id is null;
