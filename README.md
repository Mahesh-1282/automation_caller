# automation_caller

AI voice caller that keeps Tenent's bed vacancies fresh. Every 15 days, owners who
ignored the Telegram "still correct?" alert get a short call in Telugu, Tenglish,
Hindi or English. The caller asks how many beds are free per room type and reads
the numbers back for confirmation. A 4-layer validator then decides whether to
update Tenent or send the call to human review.

Built only on free tools: NVIDIA NIM, Groq, Gemini and Ollama for the LLM,
Groq Whisper or faster-whisper for speech-to-text, edge-tts for the voice. You
can test without telephony in simulator mode and browser-mic mode. A real phone
line (Exotel / Plivo / Twilio) is only needed for production. It costs about
₹1–2 per minute and is not free in India.

## Status

| Milestone | What | State |
|---|---|---|
| 1 | Tenent discovery, LLM/STT/TTS routers, preflight, migration | **done** |
| 2a | Conversation engine (te/hi/en) + rule-based number reading + voice self-test | **done** |
| 2b | 4-layer validator + 8 persona tests | next |
| 3 | Tenent write path, 15-day waterfall scheduler, Telegram fallback | |
| 4 | Browser mic console (`/console`) | |
| 5 | Telephony adapter + deploy docs | |

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # add any free keys you have; all optional
.venv/bin/python scripts/preflight_check.py
.venv/bin/python -m pytest -q
```

### Talk to the caller (self-test)

```bash
.venv/bin/pip install faster-whisper      # free offline speech-to-text
.venv/bin/python scripts/self_test_call.py --text                 # logic only, seconds
.venv/bin/python scripts/self_test_call.py --lang hi en --stt-model medium
```

A scripted owner talks to the caller in Telugu, Hindi and English. The owner's
lines are spoken with edge-tts and transcribed by Whisper before the caller hears
them. Every turn and the stitched `call.mp3` are saved under `runtime/self_test/<lang>/`.

How the caller understands owners:
1. Spoken numbers in any script become digits (`రెండు`/`rendu`/`दो`/`two` → 2,
   `ఫుల్`/`फुल`/`full` → 0). See `app/core/numbers.py`.
2. Rules handle busy, opt-out and yes/no, and pick out clear "`<N> sharing … <count>`"
   phrases.
3. The LLM maps the remaining numbers to room types. Rule matches fill its gaps
   and win when the two disagree.
4. No number is accepted until it has been read back and the owner says yes.

Supabase and Telegram credentials are read from `../Tenent/.env` automatically
(`TENENT_ENV_FILE`), so they are not duplicated here.

### Free keys worth adding

- `NVIDIA_API_KEY` from https://build.nvidia.com. It is the primary LLM.
- `GROQ_API_KEY` from https://console.groq.com. It enables speech-to-text
  (Whisper) and is the second LLM.
- `GEMINI_API_KEY` from https://aistudio.google.com/apikey. A further LLM
  fallback.

All of these are rate-limited free tiers, suitable for development and low volume.

### Database

Run `migrations/001_automation_caller_tables.sql` in the Supabase SQL Editor.
It adds four `automation_*` tables and does not change Tenent's tables. Then
turn on RLS for those four tables in the dashboard. The caller never runs DDL
and has no delete grant.

## Tenent integration contract (from reading the Tenent repo)

| Need | Tenent source |
|---|---|
| Rooms + free beds | `listing_variants.label`, `.stock_count`, `.meta.total_beds` |
| Owner phone / Telegram | `listings.contact_phone`, `profiles.phone`, `profiles.telegram_chat_id` |
| Freshness | `listings.last_confirmed_at`, `.expires_at`, `categories.expiry_days` (15) |
| "Still correct" | RPC `admin_confirm_listing(p_id)`. Sets `last_confirmed_at` and extends `expires_at`. |
| Listing totals | trigger `trg_variants_sync` updates `listings.total_available_stock` |
| Snapshot + student alerts | `applyOwnerAction()` in `src/lib/listing-service.ts` → `tryRebuild()` + `fireBedAlerts()` |

The snapshot is written to R2 by Tenent's Astro code, not by SQL. The same code
also sends "a bed opened" alerts to students. For that reason the Milestone 3
write path goes through a small authenticated endpoint in Tenent that calls
`applyOwnerAction('set_stock' | 'confirm')`. The snapshot, alert and clamping
rules then stay in one place, and Python does not re-implement them.

Layer-2 capacity bound: `meta.total_beds` per variant, otherwise
`DEFAULT_MAX_BEDS_PER_VARIANT` (25).
