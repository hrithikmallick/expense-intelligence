-- An ingestion job has to be able to describe what it was and why it failed.
-- feature_usecase.md section 5 and section 31 both require this.

alter table ingestion_jobs
  add column if not exists source_type text not null default 'upload_statement',
  add column if not exists data_source_id uuid
    references data_sources (id) on delete set null,
  add column if not exists records_found integer not null default 0,
  add column if not exists records_skipped integer not null default 0,
  add column if not exists error_code text,
  add column if not exists error_detail text,
  add column if not exists started_at timestamptz not null default now();

-- 'partial' matters: a 200-row statement where 6 rows fail is neither a success
-- nor a failure, and reporting it as either loses information the user needs.
alter table ingestion_jobs
  add constraint ingestion_jobs_status_check
  check (status in ('queued', 'processing', 'completed', 'partial', 'failed'));

update ingestion_jobs
set records_found = records_imported
where records_found = 0 and records_imported > 0;
