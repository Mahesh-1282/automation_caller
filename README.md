# automation_caller

An AI voice caller for the Tenent hostel marketplace. It runs two kinds of calls:

- **Refresh.** Every 15 days it calls owners who ignored the Telegram "still correct?" alert. It asks how many beds are free per room type, reads the numbers back, and updates Tenent only after a "yes" and four checks.
- **Onboarding.** It calls PGs that are not on Tenent yet, found as Google Places leads. It collects everything a listing needs: rent, beds, free beds, food, amenities, deposit, gate time and three separate consents. Tenent then creates a *pending* listing, and the owner adds photos through a Telegram link.

The caller speaks Telugu, Hindi and English, and owners can mix in English. It is built only on free tools:

| Job | Tools |
|---|---|
| Understanding answers (LLM) | NVIDIA NIM, Groq, Gemini, Ollama |
| Speech-to-text | Groq Whisper or faster-whisper |
| Voice | edge-tts |

Development costs ₹0, using the simulator and the browser mic. Real phone calls need a DLT-registered number from Exotel or Plivo, at about ₹1–2 per minute.

## Status

| Milestone | What | State |
|---|---|---|
| 1 | Tenent discovery, LLM/STT/TTS routers, preflight, migration 001 | done |
| 2a | Refresh conversation (te/hi/en), rule-based number reading, voice self-test | done |
| 2b | 4-layer validator and the 8 refresh personas | done |
| 3 | Tenent client (HMAC, retries, idempotency), call rules, store, refresh runner, scheduler | done; waits for Tenent's endpoints |
| 3b | Onboarding conversation, Places phone lookup, phone hashing, 8 onboarding personas, migration 002 | done; waits for Tenent's endpoints |
| 4 | Browser mic console (`app/web.py`) | done |
| 5 | Telephony (Exotel/Plivo) | blocked on DLT registration (see below) |

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pip install faster-whisper          # offline speech-to-text (Telugu needs large-v3-turbo)
cp .env.example .env                           # add the free keys you have; all optional
.venv/bin/python scripts/preflight_check.py    # tests every key, model, voice, table and the Tenent API
.venv/bin/python -m pytest -q                  # offline, no keys needed
```

## Try it

```bash
# 1. Whole pipeline, both call types, against a fake Tenent (scripted owner):
.venv/bin/python scripts/run_scheduler.py --fake-tenent --lang te          # te | hi | en
.venv/bin/python scripts/run_scheduler.py --fake-tenent --lang hi --voice  # real voice through Whisper

# 2. Be the owner yourself, with your microphone (opens http://localhost:8765, use Chrome):
./scripts/console.sh
#    Press Start call. Hands-free mode works like a phone: the caller speaks, the mic
#    opens, your words appear as you talk, and the caller answers ~0.7 s after you pause.
#    "Chrome speech" (default) hears you through Chrome's free recogniser; "Whisper on this
#    computer" uses Groq if GROQ_API_KEY is set, else Whisper on the Mac GPU (mlx, ~1 s), else
#    the CPU. The caller's voice streams and repeated sentences come from runtime/tts_cache.
#    Every turn (what was heard, timings) is logged to runtime/console/<date>/<call>.jsonl.

# 3. 127 owner personas (busy, sold, off-topic, abuse, silence, ...) x English/Telugu/Hindi, with timings:
.venv/bin/python scripts/scenario_lab.py            # -> docs/SCENARIO-REPORT.md
.venv/bin/python scripts/scenario_lab.py --speed    # + edge-tts / Whisper timings and the real-voice check

# 4. Against the real Tenent, once its /api/internal/caller endpoints exist:
.venv/bin/python scripts/run_scheduler.py --dry-run   # who is due, and is a call allowed now
```

Each `--fake-tenent` run writes into `runtime/demo/<time>/`:
- the call logs;
- what the fake Tenent ended up with: stock changes, the created pending listing, lead statuses;
- with `--voice`, every turn as MP3, the whole call as `call.mp3`, and `stt.json` (what was said and what Whisper heard).

## How a call works

```
Tenent due list ─► call rules ─► call ─► 4-layer validator ─► Tenent endpoint
                  (window,        │       readback · range ·     (/stock, /onboard,
                   opt-out,       │       jump · auditor          /review, /lead-status,
                   3 per 30 days) │                               /opt-out)
                                  └─ owner text ─► rules first ─► LLM only for what is left
```

- **The caller says only fixed sentences** written for each language. It never improvises.
  - Its first sentence always says that this is an automated call and that it is recorded.
- **Rules come first.** Spoken numbers in any script become digits: `రెండు`, `rendu`, `दो`, `two` → 2; `ఏడున్నర వేలు`, `साढ़े सात हज़ार`, `7.5k` → 7500; `full` → 0. Whisper's common misspellings are included. Keywords then decide yes, no, busy, opt-out, gender, meals, amenities and so on.
  - The LLM is asked only when the rules find nothing.
  - If every LLM is down, the rules still work, but nothing can be auto-applied: the auditor is missing, so the call goes to review.
- **No number is accepted until it has been read back and the owner says yes.** If the owner says something is wrong, the caller asks only about that detail again and reads everything back again.
- **The validator** (`app/core/validator.py`) has four layers:
  1. read-back confirmed;
  2. counts are 0..`meta.total_beds`, and rent is within ₹2,000–25,000;
  3. no suspicious jump from the current count, and rent goes down as sharing goes up;
  4. an independent LLM checks each claim against the transcript, and any single mismatch fails it.
- **Call rules** (`app/runner/policy.py`):
  - calls only 10:00–19:30 IST, Monday to Saturday, never on holidays (`holidays.txt`);
  - at most 3 attempts per number in 30 days, and 1 onboarding call per lead per day;
  - no answer: one retry after 24 hours, then the number is marked unreachable;
  - "call me after 6" is scheduled for 6.

## Tenent integration

Python never writes listing stock itself. Tenent's Astro code (`applyOwnerAction` → `tryRebuild` + `fireBedAlerts`) owns the snapshot and the student alerts, so every change goes through signed endpoints. **[docs/TENENT-CONTRACT.md](docs/TENENT-CONTRACT.md)** is the exact contract, with signature test values and a reference verifier for the Worker. The Tenent session builds those endpoints.

| Need | Tenent source |
|---|---|
| Rooms and free beds | `listing_variants.label`, `.stock_count`, `.meta.total_beds` |
| Freshness | `listings.last_confirmed_at`, `.expires_at`, `categories.expiry_days` (15) |
| Snapshot and student alerts | `applyOwnerAction()` in `src/lib/listing-service.ts` |
| Owner accounts | `src/lib/tg/bot.ts → onContact` (onboarding reuses it) |
| Leads | `place_leads` (Tenent migration 009, see Tenent `docs/DATA-SOURCING.md`) |

## Database

Run these in the Supabase SQL Editor, then enable RLS on each new table:
- `migrations/001_automation_caller_tables.sql`: refresh jobs, logs, reviews and opt-outs;
- `migrations/002_onboarding.sql`: onboarding jobs and logs.

Both are CREATE-only and grant SELECT, INSERT and UPDATE, with no delete. Until they are applied, the caller keeps its state in `runtime/store.json` (`CALLER_STORE=auto`).

## Privacy (DPDP Act 2023, Google Maps terms)

- A phone fetched from Google is used for that one call and never stored. Logs keep `sha256(phone + CALLER_PEPPER)`.
- Opt-out works instantly, at any point in a call. It is saved to `automation_opt_outs` and sent to Tenent.
- Each consent (list publicly, 15-day calls, WhatsApp/SMS link) is recorded separately, with the transcript turn as evidence.

## Before real calls (M5)

Since TRAI's 2025 TCCCPR amendment, commercial calls cannot come from ordinary 10-digit numbers.

| Call type | Kind of call | Number needed |
|---|---|---|
| Onboarding | Promotional | 140-series |
| Refresh, to owners who consented | Service | 1600-series |

Both numbers are registered on DLT through Exotel or Plivo, with Tenent registered as the Principal Entity. Never use a personal SIM. Numbers must also be scrubbed against DND/NCPR through the provider's API before each call.

Until all of that exists, `run_scheduler.py` stops after `--dry-run` instead of dialling.
