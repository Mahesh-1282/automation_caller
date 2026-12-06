-- ============================================================================
--  automation_caller — audit + queue tables for Tenent (Milestone 1)
--
--  CREATE-only and additive: four new tables, indexes and grants. No existing
--  Tenent table is changed. Safe to re-run (IF NOT EXISTS everywhere).
--
--  Bed capacity for the Layer-2 sanity check comes from the existing
--  listing_variants.meta->>'total_beds' (saved by the owner wizard and the
--  Telegram bot), so no new column is needed on Tenent tables.
--
--  Run in the Supabase SQL Editor after Tenent's 001–008. Applying it is up to
--  you / an authorized engineer — automation_caller never runs DDL itself.
--
--  RLS: enable it on these four tables from the dashboard (Table Editor →
--  table → "Enable RLS") as with Tenent's other tables. No public policies are
--  defined, so only the service-role key (automation_caller) can read/write.
--
--  Deliberately: no ON-cascade foreign keys, and service_role gets
--  SELECT/INSERT/UPDATE only — the caller can never remove audit history.
--  Opt-outs are withdrawn by setting revoked_at, never by removing the row.
-- ============================================================================

-- 1. One row per "please call this owner about this listing" request ---------
create table if not exists automation_call_jobs (
  id               uuid primary key default gen_random_uuid(),
  listing_id       uuid not null references listings(id),
  owner_id         uuid references profiles(id),
  phone            text not null,                       -- E.164, e.g. +919876543210
  language_pref    text not null default 'te-IN'
                     check (language_pref in ('te-IN','en-IN','hi-IN')),
  trigger_reason   text not null default 'expiry_15d'
                     check (trigger_reason in ('expiry_15d','manual_test','admin_request','owner_callback')),
  transport_mode   text not null default 'simulator'
                     check (transport_mode in ('simulator','webrtc_mic','exotel','plivo','twilio')),
  status           text not null default 'queued'
                     check (status in ('queued','calling','completed','retry_scheduled','failed','opted_out','cancelled')),
  attempt_count    int not null default 0,
  max_attempts     int not null default 2,
  next_attempt_at  timestamptz not null default now(),
  last_error       text,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

-- 2. One row per call attempt: transcript, extraction, validation, decision --
create table if not exists automation_call_logs (
  id                  uuid primary key default gen_random_uuid(),
  job_id              uuid references automation_call_jobs(id),
  listing_id          uuid not null references listings(id),
  transport_mode      text not null
                        check (transport_mode in ('simulator','webrtc_mic','exotel','plivo','twilio')),
  provider_call_sid   text,
  duration_sec        int,
  transcript          jsonb not null default '[]'::jsonb,   -- [{role, text, ts}]
  extracted_payload   jsonb not null default '{}'::jsonb,   -- {variant_id: {label, before, reported}}
  readback_confirmed  boolean not null default false,
  validation_report   jsonb not null default '{}'::jsonb,   -- per-layer results
  confidence_score    numeric(4,3) check (confidence_score between 0 and 1),
  decision            text not null
                        check (decision in ('auto_updated','flagged_for_review','rejected_no_change',
                                            'opted_out','callback_requested','no_answer')),
  providers           jsonb not null default '{}'::jsonb,   -- {llm, stt, tts} that served the call
  audio_url           text,
  created_at          timestamptz not null default now()
);

-- 3. Human review queue for anything that did not pass every layer -----------
create table if not exists automation_call_reviews (
  id                uuid primary key default gen_random_uuid(),
  call_log_id       uuid not null references automation_call_logs(id),
  listing_id        uuid not null references listings(id),
  proposed_changes  jsonb not null default '{}'::jsonb,
  flag_reasons      jsonb not null default '[]'::jsonb,     -- ["exceeds_max_capacity", ...]
  status            text not null default 'pending'
                      check (status in ('pending','approved','rejected','owner_confirmed')),
  reviewed_by       uuid references profiles(id),
  review_note       text,
  created_at        timestamptz not null default now(),
  resolved_at       timestamptz
);

-- 4. Numbers that must never be called (checked before every outbound call) --
create table if not exists automation_opt_outs (
  phone       text primary key,                             -- E.164
  owner_id    uuid references profiles(id),
  reason      text,
  source      text not null default 'call'
                check (source in ('call','telegram','admin','owner_portal')),
  created_at  timestamptz not null default now(),
  revoked_at  timestamptz                                   -- set to opt back in; null = opted out
);

-- Indexes ---------------------------------------------------------------------
create index if not exists idx_call_jobs_due      on automation_call_jobs(status, next_attempt_at);
create index if not exists idx_call_jobs_listing  on automation_call_jobs(listing_id, created_at);
create index if not exists idx_call_logs_listing  on automation_call_logs(listing_id, created_at);
create index if not exists idx_call_logs_job      on automation_call_logs(job_id);
create index if not exists idx_call_reviews_open  on automation_call_reviews(status) where status = 'pending';

-- Grants (see Tenent 006: SQL-editor tables don't auto-grant service_role) ----
grant select, insert, update on automation_call_jobs    to service_role;
grant select, insert, update on automation_call_logs    to service_role;
grant select, insert, update on automation_call_reviews to service_role;
grant select, insert, update on automation_opt_outs     to service_role;
