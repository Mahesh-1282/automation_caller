-- ============================================================================
--  automation_caller — onboarding tables (Tenent brief §4)
--
--  CREATE-only and additive, like 001. Two new tables, indexes and grants.
--  No existing table is changed. Safe to re-run (IF NOT EXISTS everywhere).
--
--  Why new tables instead of reusing 001's: automation_call_jobs.listing_id and
--  automation_call_logs.listing_id are NOT NULL, and a lead has no listing yet.
--  Changing that would need ALTER, which is not allowed, so onboarding gets its
--  own job and log tables. Every onboarding call (also the ones that create a
--  listing) is logged in automation_onboarding_call_logs, so attempt counting
--  per number is one query.
--
--  Run in the Supabase SQL Editor after Tenent's migrations and 001. Then enable
--  RLS on both tables (Table Editor -> table -> Enable RLS). No public policies:
--  only the service-role key can read/write. No delete grant: history stays.
--
--  Phones: only sha256(E.164 + CALLER_PEPPER) is stored, never the number.
-- ============================================================================

-- 1. One row per lead the caller should try -----------------------------------
create table if not exists automation_onboarding_jobs (
  id                uuid primary key default gen_random_uuid(),
  lead_place_id     text not null,                       -- place_leads.place_id
  language_pref     text not null default 'te-IN'
                      check (language_pref in ('te-IN','en-IN','hi-IN')),
  transport_mode    text not null default 'simulator'
                      check (transport_mode in ('simulator','webrtc_mic','exotel','plivo','twilio')),
  status            text not null default 'queued'
                      check (status in ('queued','calling','completed','retry_scheduled','failed',
                                        'declined','opted_out','not_owner','wrong_number','cancelled')),
  attempt_count     int not null default 0,
  max_attempts      int not null default 2,
  next_attempt_at   timestamptz not null default now(),
  phone_hash        text,                                -- sha256, never the raw number
  result_listing_id uuid references listings(id),
  last_error        text,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);

-- 2. One row per onboarding call attempt ---------------------------------------
create table if not exists automation_onboarding_call_logs (
  id                  uuid primary key default gen_random_uuid(),
  job_id              uuid references automation_onboarding_jobs(id),
  lead_place_id       text not null,
  listing_id          uuid references listings(id),      -- set when /onboard created one
  phone_hash          text,
  transport_mode      text not null
                        check (transport_mode in ('simulator','webrtc_mic','exotel','plivo','twilio')),
  provider_call_sid   text,
  duration_sec        int,
  transcript          jsonb not null default '[]'::jsonb,
  extracted_payload   jsonb not null default '{}'::jsonb,  -- rooms, food, amenities, consent ...
  readback_confirmed  boolean not null default false,
  consent             jsonb not null default '{}'::jsonb,  -- {listing, refresh_calls, whatsapp_sms}
  validation_report   jsonb not null default '{}'::jsonb,
  confidence_score    numeric(4,3) check (confidence_score between 0 and 1),
  decision            text not null
                        check (decision in ('onboarded','flagged_for_review','declined','opted_out',
                                            'callback_requested','no_answer','unreachable','not_owner',
                                            'wrong_number','already_listed','dropped','failed')),
  providers           jsonb not null default '{}'::jsonb,
  audio_url           text,                               -- consent evidence; others expire after 90 days
  audio_expires_at    timestamptz,                        -- soft flag for the storage lifecycle rule
  created_at          timestamptz not null default now()
);

-- Indexes ---------------------------------------------------------------------
create index if not exists idx_onb_jobs_due        on automation_onboarding_jobs(status, next_attempt_at);
create index if not exists idx_onb_jobs_lead       on automation_onboarding_jobs(lead_place_id);
create index if not exists idx_onb_logs_lead       on automation_onboarding_call_logs(lead_place_id, created_at);
create index if not exists idx_onb_logs_phone      on automation_onboarding_call_logs(phone_hash, created_at);
create index if not exists idx_call_jobs_phone     on automation_call_jobs(phone);

-- Grants (SQL-editor tables don't auto-grant service_role) -----------------------
grant select, insert, update on automation_onboarding_jobs      to service_role;
grant select, insert, update on automation_onboarding_call_logs to service_role;
