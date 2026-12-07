# automation_caller — handoff

_Last updated: 2026-12-07_

## 1. The goal

Build **automation_caller**, an AI voice caller that keeps bed vacancies fresh in
the **Tenent** hostel marketplace (sibling folder `../Tenent`).

The target flow:

1. Every 15 days, owners who ignored the free Telegram "still correct?" alert get
   an automated call in **Telugu, Hindi or English**.
2. The caller asks how many beds are free per room type, reads the numbers back,
   and accepts them only after an explicit "yes".
3. A **4-layer validator** checks the result:
   - read-back confirmed;
   - each count is between 0 and `meta.total_beds`;
   - no sudden suspicious jump from the last count;
   - an independent LLM auditor scores confidence.
4. If all four pass, Tenent is updated: stock, freshness date, R2 snapshot,
   student alerts. Otherwise the call goes to an admin review queue and the owner
   gets a Telegram confirmation request.

Constraints from the user:
- **Free models and free tiers only**: NVIDIA NIM testing keys, Groq, Gemini,
  local Ollama, edge-tts and Whisper.
- Claude tests keys and behaviour itself.
- Real telephony (Exotel/Plivo/Twilio, about ₹1–2 per minute) is only for
  production. Development uses simulator and browser-mic modes at ₹0.

The original milestone plan came from the pasted spec:
- M1: discovery, routers, preflight
- M2: conversation and validator
- M3: Tenent write path and scheduler
- M4: browser mic console
- M5: telephony

## 2. Current status

| Item | State |
|---|---|
| M1: routers, preflight, migration | ✅ Done. Pushed to `github.com/Mahesh-1282/automation_caller`, `main` @ `9fc34af`. |
| M2a: conversation engine, number rules, voice self-test | ✅ Done locally, **not yet committed** (see section 4). |
| Voice self-test, all 3 languages | ✅ te / hi / en each pass with real TTS → Whisper → engine. Audio is in `runtime/self_test/<lang>/call.mp3`. |
| Unit tests | ✅ 25 pass, offline (`.venv/bin/python -m pytest -q`). |
| M2b: 4-layer validator + 8 persona tests | ⏳ Next. |
| Migration `001_automation_caller_tables.sql` | ⏳ Written, **not applied**. The user or an authorised engineer runs it in the Supabase SQL Editor, then enables RLS on the 4 tables. |
| NVIDIA / Groq / Gemini keys | ❌ None yet. Only local Ollama (`qwen2.5:7b`) is available. |
| Preflight | Shows **PARTIAL**: Ollama fails the Tenglish probe. The probe sends raw text **without** the new number normaliser, so it is stricter than the real engine. Consider normalising in the probe. |
| Tenent read access | ✅ Read-only. 18 active listings. 48 of 65 variants have `meta.total_beds`. `@TenentPartnerBot` `getMe` works. Credentials are read from `../Tenent/.env` and never copied. |

Environment:
- Python 3.14 venv at `.venv`.
- `faster-whisper` 1.2.1 with PyAV 19.0.2.
- Ollama runs at `localhost:11434` with `qwen2.5:7b` and `qwen2.5:1.5b`.
- The Whisper `large-v3-turbo` model is cached in `~/.cache/huggingface`, about 1.6 GB.

Git identity for this repo is set repo-locally to **Mahesh-1282**. It is required:
see section 5.

## 3. Files involved

### automation_caller

| File | Role |
|---|---|
| `app/config.py` | Settings. Reads `.env`, plus Supabase/Telegram values from `../Tenent/.env`. Holds the preflight results file (`runtime/active_providers.json`). |
| `app/core/llm_router.py` | OpenAI-compatible chain NVIDIA → Groq → Gemini → Ollama. Falls back on HTTP errors, empty replies or bad JSON. |
| `app/core/stt_router.py` | Groq Whisper, then local faster-whisper. `decode_audio_16k()` does its own PyAV decode. |
| `app/core/tts_router.py` | edge-tts voices for te-IN, hi-IN and en-IN. |
| `app/core/numbers.py` | **New.** Spoken numbers → digits (te/hi/en, scripts and romanised). Keyword intents (yes/no/busy/opt-out). `rule_extract()` for "N sharing … count". |
| `app/core/conversation.py` | **New.** `CallSession` state machine GREET → COLLECT → READBACK → DONE. Fixed templates per language. LLM only for understanding. |
| `scripts/preflight_check.py` | Tests every provider for real and writes `runtime/active_providers.json`. |
| `scripts/self_test_call.py` | **New.** Scripted owner personas talk to the caller with real voice on both sides (`--text` for logic only, `--stt-model`). |
| `migrations/001_automation_caller_tables.sql` | 4 additive tables. CREATE-only, no delete grant. |
| `tests/` | `test_llm_router.py`, `test_preflight.py`, `test_numbers.py` (new), `test_conversation.py` (new). |
| `README.md` | Setup, the Tenent integration contract, how understanding works. |

### Tenent (read only, never modified)

| File | What it provides |
|---|---|
| `supabase/migrations/001_initial_schema.sql` | `listings`, `listing_variants` (`stock_count`, `meta.total_beds`), `profiles` (`phone`, `telegram_chat_id`), and the `trg_variants_sync` trigger. |
| `supabase/migrations/005_admin_rpcs.sql` | `admin_confirm_listing(p_id)`, which refreshes `last_confirmed_at` and `expires_at`. |
| `src/lib/listing-service.ts` | `applyOwnerAction('set_stock' or 'confirm')`, which calls `tryRebuild()` (R2 snapshot) and `fireBedAlerts()`. |
| `src/lib/snapshot.ts` | Uses the `build_snapshot` RPC and writes the snapshot to R2. This runs in Astro, not SQL. |

## 4. What changed

### Committed and pushed (`9fc34af`)

- Scaffold, `.env.example` and `.gitignore` (which excludes `.env`, `.venv/` and `runtime/`).
- The LLM, STT and TTS routers, the preflight script, the migration and 11 unit tests.

### Uncommitted (this session, after the push)

- `numbers.py`, `conversation.py`, `self_test_call.py`, and `test_numbers.py` plus
  `test_conversation.py` (14 new tests).
- `stt_router.py`: added `decode_audio_16k()`. Local transcription now uses it, with `beam_size=5`.
- `config.py` and `.env.example`: the local Whisper default is now `large-v3-turbo`.
- `README.md`: status table and a self-test section.
- `handoff.md`: this file.
- `faster-whisper` is installed in `.venv`. It is optional and listed as a comment in `requirements.txt`.

Design decisions made:
- **The caller speaks fixed templates only.** It never improvises.
- **Rules first, LLM second.** Number words are normalised before the LLM sees
  them. Rules decide busy and opt-out. An unambiguous `rule_extract` match fills
  gaps in the LLM's answer and wins when the two disagree, and both cases are
  logged in `outcome.notes`.
- **Capacity comes from `listing_variants.meta.total_beds`.** No new column.
- **Writes to Tenent (M3) go through a new authenticated Tenent endpoint** that
  calls `applyOwnerAction`. The snapshot and student alerts live in Astro code, so
  Python must not re-implement them.

## 5. What failed and why

Each item ends with **DO NOT REPEAT**: what to avoid next time.

1. **Databricks MCP setup.** My first command, which read `~/.databrickscfg`, was
   rejected by the user, and the topic was dropped.
   **DO NOT REPEAT:** don't read credential files like `~/.databrickscfg`, and
   don't resume Databricks unless the user asks again.

2. **First push used the wrong git identity.** It used the global `mahi-11111`.
   The user wanted **Mahesh-1282**, so the commit was rewritten and force-pushed
   (`3e2a80a` → `9fc34af`).
   **DO NOT REPEAT:** always commit as repo-local `Mahesh-1282`. Check with
   `git config user.name` and never change the global config.

3. **One combined `git init && commit && push` command was rejected.** Split into
   separate init/stage, commit and push steps, it was approved.
   **DO NOT REPEAT:** run git steps separately so each can be reviewed.

4. **Local `qwen2.5:7b` failed Tenglish extraction.** It returned `null` for "3
   sharing full ayipoyindi" instead of 0. Small free models misread "full" and
   Telugu number words.
   **DO NOT REPEAT:** never rely on the LLM alone for numbers. Keep the
   `numbers.py` rules in front of it.

5. **`qwen2.5:1.5b` gave wrong answers and was twice as slow** as the 7b model.
   **DO NOT REPEAT:** don't use it.

6. **Whisper `small` and `medium` produce garbage for Telugu.** Hindi and English
   were fine with both; Telugu output was meaningless text.
   **DO NOT REPEAT:** don't test Telugu speech-to-text below `large-v3-turbo`.
   Use local `large-v3-turbo`, Groq `whisper-large-v3`, or Sarvam later.

7. **faster-whisper crashed on audio input with PyAV 19.** Its built-in decoder
   passes `metadata_errors`, which PyAV 19 removed, causing `TypeError: open()
   got an unexpected keyword argument`.
   **DO NOT REPEAT:** don't pass files or `BytesIO` to `WhisperModel.transcribe`.
   Pass `decode_audio_16k(audio)`. Don't downgrade PyAV either; it isn't needed.

8. **The Whisper `large-v3` (non-turbo, about 3 GB) download failed** with a
   HuggingFace CDN error ("CAS Client Error"). It isn't needed, because turbo
   works for Telugu.
   **DO NOT REPEAT:** skip the `large-v3` download unless turbo proves
   insufficient on real calls.

9. **Normaliser double-replacement bug.** "full" became "0 (full)", then the
   English pass replaced its "full" again, giving "0 (0 (full))". This garbled
   text was also fed to the LLM. Next, a placeholder containing the letters
   "FULL" got matched case-insensitively, causing the same problem.
   **DO NOT REPEAT:** substitution placeholders must contain no letters. The
   current one is `\x00\x01\x00`.

10. **`ALTER TABLE listing_variants ADD max_capacity` from the spec is blocked by
    org policy.** No DROP, DELETE, ALTER, TRUNCATE, CREATE OR REPLACE TABLE,
    INSERT OVERWRITE or RENAME TABLE may be generated.
    **DO NOT REPEAT:** never write those statements or migrations for them.
    Use `meta.total_beds` for capacity, and `revoked_at` instead of deletes.

11. **The pasted spec assumed facts that turned out false.** It said Tenent is
    Next.js, but it is Astro 5 on Cloudflare. It also implied the snapshot
    rebuild can happen from SQL, but it happens in Astro code that writes to R2.
    **DO NOT REPEAT:** trust what the Tenent repo shows over the spec.

12. **First-time Whisper `large-v3-turbo` load took about 9.5 minutes,** mostly
    the 1.6 GB download. It is now cached and loads in seconds.
    **DO NOT REPEAT:** don't delete `~/.cache/huggingface`.

### Known weak spots, not yet failures

- Whisper turbo heard Telugu "టూ" (two) as "తూ". That clause still worked only
  because the LLM inferred it. Map "తూ" → 2 when it comes right before a sharing
  word.
- Whisper medium heard English "Three" as "Cree". The call still worked because
  of the question context and the read-back.

## 6. Next steps

1. **Commit and push** the uncommitted work as Mahesh-1282, as separate git steps.
2. **User:** add free `NVIDIA_API_KEY` and `GROQ_API_KEY` to `.env`, then re-run
   preflight. Groq gives cloud Whisper, so local downloads aren't needed.
3. **User:** apply the migration in the Supabase SQL Editor and enable RLS on
   the 4 tables.
4. **M2b:** build `app/core/validator.py` with the 4 layers. Add
   `tests/test_e2e_personas.py` with the 8 personas: happy English, Tenglish,
   absurd "500 beds", unsure/driving, mid-call correction, drop before
   read-back, 1→18 jump, opt-out.
5. **Small fixes:**
   - the "తూ" → 2 rule;
   - make the preflight probe normalise its text first;
   - add a local-Whisper speech-to-text check to preflight.
6. **M3:**
   - a Tenent internal endpoint that wraps `applyOwnerAction`, with a shared
     secret;
   - `integrations/tenent_db.py`;
   - a 48-hour Telegram-first waterfall scheduler with an IST call window
     (10:00–19:30);
   - an opt-out check before every call.
