# automation_caller: handoff

_Last updated: 2026-12-10. Read it with `../Tenent/docs/AUTOCALLER-BRIEF.md` and `docs/TENENT-CONTRACT.md`._

## 1. The goal

An AI voice caller for the **Tenent** hostel marketplace (sibling folder `../Tenent`). It speaks Telugu, Hindi and English and runs two jobs:

- **Refresh.** Every 15 days it calls owners who ignored the Telegram "still correct?" alert and asks how many beds are free per room type. A 4-layer validator then decides between two routes:
  - **all four pass:** Tenent `/stock`, which updates stock and freshness, rebuilds the snapshot and alerts students;
  - **otherwise:** a review row plus Tenent `/review`, which asks the owner to confirm on Telegram.
- **Onboarding** (added on 2026-12-09 by the Tenent brief). It calls Google Places leads that are not on Tenent and collects rent, total beds and free beds per room type, gender, food, amenities, deposit, gate time, area, owner name, and three separate consents. Tenent `/onboard` then creates a **pending** listing and returns a Telegram claim link for photos.

Constraints:
- **Free models and tiers only:** NVIDIA, Groq, Gemini, Ollama, edge-tts, Whisper.
- Org policy forbids DROP, DELETE, ALTER, TRUNCATE, CREATE OR REPLACE TABLE, INSERT OVERWRITE and RENAME TABLE, so migrations are CREATE-only.
- Python never writes listing stock directly. Every change goes through Tenent's signed endpoints.
- Phones from Google are never stored; logs keep `sha256(E.164 + pepper)`.
- Commits are authored as **Mahesh-1282** (repo-local config).

## 2. Current status

| Item | State |
|---|---|
| M1 routers, preflight, migration 001 | ✅ pushed earlier |
| M2a refresh conversation and voice self-test | ✅ pushed earlier |
| M2b 4-layer validator, 8 refresh personas | ✅ `tests/test_refresh_personas.py` |
| M3 Tenent client (HMAC, retries, idempotency), call rules, store, refresh runner, scheduler | ✅ built and tested against `fake_tenent`; ⏳ waiting for Tenent's real endpoints |
| M3b onboarding conversation, Places lookup, phone hashing, 8 onboarding personas, migration 002 | ✅ built and tested against `fake_tenent`; ⏳ same wait |
| M4 browser mic console (`app/web.py`, `./scripts/console.sh`) | ✅ hands-free phone mode, hold-to-talk, typing. **Fast path (2026-12-13):** Chrome speech recognition (free, words appear live, caller answers ~0.7 s after you pause) or Whisper on the Mac GPU (mlx, ~0.5–1.1 s); caller voice streamed and cached per sentence (repeated lines start in ~1 ms); the 4-layer check runs after the goodbye. Every turn logged to `runtime/console/<date>/<call>.jsonl`. |
| M5 telephony | ❌ blocked on Exotel/Plivo, DLT registration and 140/1600 numbers (see section 6) |
| Tests | ✅ **211 pass** offline: `.venv/bin/python -m pytest -q` |
| Scenario lab (`scripts/scenario_lab.py`, report in `docs/SCENARIO-REPORT.md`) | ✅ **380/380 calls correct**: 127 owner personas × English/Telugu/Hindi (Hindi added 2026-12-13: first pass 121/127, all fixed, section 5 items 28–33), real Ollama. 97% of turns understood by rules alone (~1 ms); 13/13 calling-rule checks. |
| Understanding over real voice (edge-tts → Whisper on the Mac GPU → caller) | English 17/17, Hindi 17/18, Telugu 14/18 interruptions; 81/81 normal answers never mistaken for one. Whisper hears in ~0.4 s median (CPU was 4–10 s). |
| Preflight | ✅ **READY** (10 pass, 0 fail). Warnings: migrations not applied, `CALLER_PEPPER` not set, 17 of 71 variants lack `meta.total_beds`. Auditor check: right claim 1.0, wrong claim 0.3. |
| `run_scheduler.py --fake-tenent`, text, all 3 languages, real Ollama auditor | ✅ te, hi, en: refresh `auto_updated`, onboarding `onboarded` (pending listing + claim link) |
| `--voice` runs (edge-tts → Whisper large-v3-turbo on CPU) | ✅ **English: refresh and onboarding both pass.** Refresh in te and hi got the right numbers by voice. Onboarding in te and hi stops on one-word numbers Whisper cannot hear (section 5, item 15). |
| Auditor accuracy (qwen2.5:7b, 8 right-and-wrong cases in en/te/hi plus onboarding) | ✅ 8/8 after the per-line recheck (item 14) |
| Migrations 001 and 002 | ⏳ written, **not applied** (Mahesh runs them in the SQL Editor, then enables RLS) |
| Keys | ❌ No NVIDIA, Groq or Gemini keys; only local Ollama `qwen2.5:7b`. ❌ No `CALLER_SHARED_SECRET`, `CALLER_PEPPER` or `GOOGLE_MAPS_API_KEY` yet. |

Environment:
- Python 3.14 venv `.venv`, with faster-whisper 1.2.1, PyAV 19 and fastapi.
- Ollama is started with `ollama serve` and has `qwen2.5:7b`.
- Whisper `large-v3-turbo` is cached in `~/.cache/huggingface`.

## 3. Files involved

| File | Role |
|---|---|
| `app/config.py` | Settings. Reads `.env`, plus Supabase/Telegram values from `../Tenent/.env`. Also the Tenent URL, shared secret, pepper, Places key, store and transport settings. |
| `app/core/llm_router.py` | OpenAI-compatible fallback chain. `avoid=` lets the auditor prefer a different provider. |
| `app/core/stt_router.py` | Groq, then Whisper on the Mac GPU (`mlx`, silence trimmed first), then CPU Whisper. `prompt=` passes the caller's question as context. `looks_hallucinated()` discards invented text. `warm_up()` compiles te/hi/en at server start. |
| `app/core/tts_router.py` | edge-tts, cached per sentence in memory and `runtime/tts_cache/`; `stream()` plays sentence by sentence (missing ones made in parallel); `prewarm()` makes a call's questions while it rings. |
| `app/core/tts_router.py` | edge-tts, retried up to 3 times. |
| `app/core/numbers.py` | Spoken numbers and amounts in three scripts (`ఏడున్నర వేలు`, `साढ़े सात हज़ार` → 7500), times, phone numbers, yes/no/busy/opt-out, `fuzzy_yes_no`, and the Whisper misspellings seen so far. |
| `app/core/lexicon.py` | Onboarding keywords: gender, room types, meals, veg/non-veg, amenities with negation, owner/manager, already listed, wrong number, name cleanup. |
| `app/core/conversation.py` | Refresh state machine. Its first sentence says "automated" and "recorded". `hangup()` ends the call as dropped. |
| `app/core/onboarding.py` | Onboarding state machine: DISCLOSE → ROLE → PERMISSION → COLLECT → READBACK (fix only what was wrong) → 3 consents → CLOSE. |
| `app/core/validator.py` | The 4 layers for refresh and for onboarding (price band, price order, free ≤ total, consent). The auditor checks each claim separately. |
| `app/integrations/tenent_client.py` | Signed client for the 8 endpoints. |
| `app/integrations/fake_tenent.py` | In-process Tenent that enforces the contract. |
| `app/integrations/places.py` | Place Details Enterprise phone lookup, capped at 30 a day locally, number kept in memory only. |
| `app/privacy.py` | E.164 normalisation, `phone_hash`, `mask`. |
| `app/store.py` | `JsonStore` (`runtime/`) and `SupabaseStore` (PostgREST: insert, select, update only). `open_store()` picks one automatically. |
| `app/runner/policy.py` | IST window, holidays (`holidays.txt`), 3 attempts per 30 days, 1 onboarding call per lead per day, retry times, "call after 6". |
| `app/runner/refresh.py`, `app/runner/onboarding.py` | One call end to end, including routing to the Tenent endpoints. |
| `app/transports/base.py`, `voice_sim.py` | Scripted owner (with optional repeat on "sorry") and the voice owner (TTS → Whisper). |
| `app/web.py`, `app/static/console.html`, `scripts/console.sh` | M4 console: `./scripts/console.sh` → http://localhost:8765. Hands-free phone mode (browser end-of-speech detection: 1.3 s quiet ends a turn, 9 s of nothing is sent as silence), hold-to-talk, or typing. Checked in Chrome with a fake mic in en/te/hi, including silence and hang-up. |
| `app/demo.py` | Demo listing, lead and owner scripts. |
| `scripts/run_scheduler.py` | `--fake-tenent [--voice]`, `--dry-run`, `--loop`. |
| `scripts/preflight_check.py` | Also checks the six tables, the signed Tenent API, the pepper and Places key, and whether the auditor can tell right from wrong. |
| `migrations/002_onboarding.sql` | `automation_onboarding_jobs` and `automation_onboarding_call_logs`. CREATE-only. |
| `docs/TENENT-CONTRACT.md` | The exact API for the Tenent session, with signature test values and a TypeScript verifier. |
| `tests/` | `test_refresh_personas.py`, `test_onboarding_personas.py`, `test_integrations.py`, `test_web.py`, `fakes.py`, plus the earlier tests. |

Tenent files this depends on, read only and never modified: `src/lib/listing-service.ts`, `src/lib/tg/bot.ts`, `supabase/seed.sql` (hostel `form_schema`), `docs/AUTOCALLER-BRIEF.md`, `docs/DATA-SOURCING.md`.

## 4. What changed (this session, 2026-12-10)

- Built everything in the M2b, M3, M3b and M4 rows above.
- The refresh greeting now discloses "automated call" and "call is recorded".
- **Rules still work when every LLM is down.** Before this fix, an LLM failure threw away the rule matches. Calls without an auditor go to review.
- The auditor checks each claim separately, and any single mismatch caps its confidence at 0.3. Zero is written as "full (0 beds free)".
- Whisper receives the caller's question as context. Invented output is discarded. The Telugu and Hindi spellings seen on real audio were added.

Decisions (also in `docs/TENENT-CONTRACT.md`):
- The signature covers the path **with** the query string.
- Every POST carries `idempotency_key`.
- The caller writes its own review row; Tenent `/review` only sends the Telegram message.
- `/onboard` is sent whenever the owner consented and confirmed the read-back, even if a check flagged something. The listing is pending anyway, and `validation_report.passed` and `flags` show the admin what to check.
- All onboarding calls are logged in `automation_onboarding_call_logs`, including the ones that create a listing.
- Refresh job rows store `sha256:<hash>` in the `phone` column, so no raw number is kept.

## 5. What failed and why

Each item ends with **DO NOT REPEAT**: what to avoid next time. Items 1–12 are from the earlier sessions.

1. **Databricks MCP setup.** My command that read `~/.databrickscfg` was rejected.
   **DO NOT REPEAT:** don't read credential files, and don't resume Databricks unless the user asks.
2. **First push used the wrong git identity** (global `mahi-11111`).
   **DO NOT REPEAT:** commit only as repo-local Mahesh-1282, check with `git config user.name`, and never touch the global config.
3. **A combined `git init && commit && push` command was rejected.**
   **DO NOT REPEAT:** run git steps one at a time.
4. **Local `qwen2.5:7b` failed Tenglish extraction** on its own: "full" came back as null.
   **DO NOT REPEAT:** keep the `numbers.py` rules in front of every LLM.
5. **`qwen2.5:1.5b` gave wrong answers and was slower.**
   **DO NOT REPEAT:** don't use it.
6. **Whisper small and medium produce garbage for Telugu.**
   **DO NOT REPEAT:** don't test Telugu below `large-v3-turbo`.
7. **faster-whisper crashed with PyAV 19** (`metadata_errors`).
   **DO NOT REPEAT:** always pass `decode_audio_16k(audio)`, and don't downgrade PyAV.
8. **The `large-v3` download failed** with an HF "CAS Client Error".
   **DO NOT REPEAT:** skip it unless turbo proves insufficient.
9. **The normaliser double-replaced "full"**, giving "0 (0 (full))".
   **DO NOT REPEAT:** substitution placeholders must contain no letters.
10. **The spec's `ALTER TABLE` is forbidden by policy.**
    **DO NOT REPEAT:** never write those statements. Use `meta.total_beds`, new tables, and `revoked_at` instead of deletes.
11. **The old spec assumed Next.js and SQL snapshot rebuilds.**
    **DO NOT REPEAT:** trust the Tenent repo over any spec.
12. **The first `large-v3-turbo` load took 9.5 minutes** (download).
    **DO NOT REPEAT:** don't delete `~/.cache/huggingface`.
13. **An LLM outage silently dropped rule-extracted numbers** in `conversation._understand`. A text demo exposed it with Ollama stopped.
    **DO NOT REPEAT:** a failing LLM must never disable the rule layer. `test_rules_still_work_when_every_llm_is_down` guards this.
14. **The Layer-4 auditor rubber-stamped, and then over-rejected.**
    - First, `qwen2.5:7b` listed a real mismatch but still scored it 0.8, which passes.
    - After switching to per-claim checks, it rejected correct Telugu and Hindi "full" claims.
    - A "first 3 words" reply format made it worse, and the long onboarding reply was cut off at 500 tokens.
    - **Fixed by:**
      - each claim checked separately, where any `matches:false` caps confidence at 0.3;
      - the auditor sees owner lines with digits plus the original words (`0 (full)   [said: ఫుల్]`);
      - a focused recheck of each flagged line, which clears it only if the model says true and any number it quotes equals the claim;
      - 1200 max tokens.
    - Result: 8/8 on `runtime` probe cases.
    - **DO NOT REPEAT:** don't trust a single LLM score, don't shorten the auditor's reply format, and keep wrong-claim detection 4/4 whenever you change it. Preflight checks right versus wrong on every run.
15. **Whisper garbles one-word replies.** For example: "అవును" → "ఆను" or invented text in other scripts; "हाँ जी" → "हाजी"; "ठीक है" → "TK"; "बीस" → "बीस्ट"; "तीस" → "इस"; "छह हज़ार" → "चेह हजाएं".
    - Long sentences come through almost perfectly. Adding answer examples to the Whisper prompt helped two words and hurt others.
    - **DO NOT REPEAT:**
      - don't put example answers in the Whisper prompt; pass only the caller's question;
      - never act on invented text (`looks_hallucinated` discards it and the caller asks again);
      - add each new misspelling to `numbers.py` only when its meaning is unambiguous (`साथ` → 7 only before हज़ार/सौ);
      - "इस" for "तीस" can't be fixed safely, and the read-back catches it.
    - The real fix is Groq `whisper-large-v3` (needs `GROQ_API_KEY`) or a dedicated Indic speech-to-text service later.
16. **An LLM "no" at the first question ended onboarding as `wrong_number`** after garbled audio.
    **DO NOT REPEAT:** an LLM guess alone may never end a call. Only a keyword "no" or a wrong-number phrase can (`llm_no_ok=False` at DISCLOSE and PERMISSION).
17. **The free edge-tts service dropped a connection once** (`IncompleteAudio`, code 1006).
    **DO NOT REPEAT:** keep the 3-try retry in `TTSRouter`. Don't treat one failure as an outage.
18. **`amounts()` added up a repeated amount.** "7500 … 7500" gave 15000. The auditor's digits-plus-words lines exposed it.
    **DO NOT REPEAT:** a multiplier as large as the previous one starts a new amount. `test_repeated_amount_is_not_added_up` guards this.
19. **Whisper repeated the caller's question back as the "answer"** on unclear audio, and once invented 25 words for a one-second reply.
    **DO NOT REPEAT:** keep `echoes_prompt` (question word plus mostly question words) and the more-than-5-words-per-second guard. Both make the caller ask again instead of using the text.

20. **The caller only understood answers, not people.** "Who is this?", "are you a robot?", "we sold the hostel", "say that again", "wait", "speak Telugu", cricket, loans, abuse: all became "Sorry, I didn't catch that" until the call gave up.
    **DO NOT REPEAT:** every owner turn goes through `app/core/interrupts.py` first. Replies are fixed lines followed by the pending question, never LLM text, so the caller cannot drift off-topic. New kinds need lines in all 3 languages.
21. **Silence reached the LLM in onboarding.** It called "..." off-topic, looped, and once **invented amenities** (WiFi, parking, warden) from silence.
    **DO NOT REPEAT:** silence ("" or "...") never goes to the LLM; it is a plain re-ask. `test_silence_never_reaches_the_llm_or_invents_answers` guards this.
22. **"వద్దు" (don't want) was not a "no"**, so a refused public listing was asked again.
    **DO NOT REPEAT:** consent answers must have Telugu and Hindi refusals in `_NO`.
23. **"No change" was read as "no".** "Same as before" hit the yes/no shortcut before the LLM saw it.
    **DO NOT REPEAT:** `SAME_AS_BEFORE`, `DONT_KNOW`, "all full / 4 in each" (`rule_all_rooms`) and "none" per room (`rule_extract_zeros`) run before yes/no.
24. **"Two sharing four, no wait, five" became a "wait" interruption**, and the self-correction rule first read "ఐదు, నాలుగు కాదు" ("5, not 4") as a correction to 4.
    **DO NOT REPEAT:** with numbers in the reply, wait/repeat are not interruptions (`detect(normalized=...)`). A correction word fixes the number *after* it; a number *before* a negation is ignored.
25. **Hindi number words on a Telugu or English call were not converted** ("पांच हज़ार" became ₹1,000), and "nine hundred ninety nine" beds became 9.
    **DO NOT REPEAT:** `normalize_numbers` applies other languages' native-script words (never their romanised forms: "do" is 2 in Hindi). Counts with hundred/thousand use `parse_amount`.
26. **After small talk the LLM kept seeing "Sorry, I can only help…" as the question**, so "Fine, tell me" stayed off-topic until the call gave up.
    **DO NOT REPEAT:** `_last_question` is the bare question, never our prefix (`_say_q`, `_repeat_question`). Re-asks after a side question use the short question, not the whole greeting.
27. **Exact keywords miss Telugu as CPU Whisper spells it** (మీరు ఎవరు → మిరు యవరు, హాస్టల్ అమ్మేశాము → హాస్తల అమే సాము): 5/18 by voice.
    **DO NOT REPEAT:** keep the consonant-skeleton sound-alike match (`interrupts.fuzzy_detect`): call-ending kinds need 0.9, short skeletons need 0.9, others 0.82. Always re-run the voice check (`scenario_lab.py --speed`) after changing keyword lists: normal answers must stay at 0 false alarms.
28. **A negation inside a side question was read as a refusal** (Hindi pass, 2026-12-13). "कैसे मानूँ कि यह धोखा नहीं है?" ("how do I know this is *not* a fraud?") at the permission step: the scam question was answered, then its "नहीं" was read as "no" and the call ended as declined. English and Telugu only escaped by luck ("not" alone and "కాదని" are not "no" words).
    **DO NOT REPEAT:** after an info question (who/source/robot/cost/scam/purpose/duration), yes/no/numbers are read only from `interrupts.answer_part()`, the clauses that are not the question. Nothing left → answer, re-ask, no LLM.
29. **The lab never checked per-language expectations.** `O()`/`R()` put `expect_en`/`expect_te` inside the shared `expect`, so O23 (`lang_end`) and O48 (`owner_name`) were never checked; English O48 had been storing "Mr. Suresh Kumar".
    **DO NOT REPEAT:** `_make()` pops them out. Names drop titles (`clean_name(person=True)`: Mr./Dr./मिस्टर), PG names never do ("Sri Sai PG").
30. **Every bed-count answer waited for the LLM** (~0.7 s, all languages), although the rules always overrule it. Pure side questions ("who is this?") also went to the LLM.
    **DO NOT REPEAT:** when the rules read every room still asked for, `_understand` returns without the LLM (`rules_only` note). The LLM is for the replies rules can't read.
31. **Hindi gaps:** Hindi 21–99 are irregular words and only some were listed (चौबीस, निन्यानवे missed); "कॉल करना बंद करो" was not an opt-out; "क्या कहा?" not a repeat; "कोई पाबंदी नहीं" not "no gate time"; `_words()` split Devanagari and Telugu at vowel signs, so "हैलो? हैलो?" counted 4 words and missed the short-reply check.
    **DO NOT REPEAT:** run the scenario lab in all three languages after any keyword change; count words with `_WORD`, never `\w`.
32. **The console was slow and missed the owner** (Mahesh, 2026-12-13): CPU Whisper took 4–10 s per answer (more while anything else ran), the voice waited ~1 s for edge-tts, the last turn waited up to 15 s for the 4-layer check, a fixed loudness floor ignored quiet mics, and a misheard "…ఖాళీగా ఉన్నాయి? 3 షేరింగ్ పుల్" was answered as small talk.
    **DO NOT REPEAT:** Chrome speech in the console; mlx Whisper on Apple silicon; streamed + cached TTS; result after the goodbye (`/result`); adaptive noise floor; `talks_about_rooms()` stops an LLM "question/off_topic" for anything about beds/rooms.
33. **Sound-alike matching started mid-word in Hindi:** "लड़कियों के लिए" (girls only) matched "क्यों कॉल" (why call) and the caller explained the call 5 times.
    **DO NOT REPEAT:** fuzzy windows start at a word start; the same info question twice in a row is read as an answer.

### Known weak spots

- Telugu interruptions by Whisper: 11–13/18. The misses come back empty or unrecognisable, so the caller re-asks safely. In the console, Chrome speech avoids this; for phone calls Groq Whisper should fix most of them.
- Chrome speech sends audio to Google: fine for Mahesh testing; real owner calls (M5) use Whisper (Groq / GPU), never the browser.
- One-word Hindi and Telugu number answers by voice (item 15). Real owners usually answer in sentences, which work well. Test with real people in M4.
- The onboarding call is long, about 23 questions for 2 room types. Watch for drop-offs in M4 and M5. Amenities are already one list question rather than 10 yes/no questions.
- The rent band of ₹2,000–25,000 is global. Per-area bands need data from Tenent.

## 6. Next steps

1. **Mahesh:**
   - add free `GROQ_API_KEY` and `NVIDIA_API_KEY`, then run preflight. Groq Whisper should fix item 15.
   - generate `CALLER_SHARED_SECRET` (`python -c "import secrets; print(secrets.token_hex(32))"`), put it in `.env`, and set it as a Tenent Cloudflare Secret;
   - set a random `CALLER_PEPPER`;
   - get `GOOGLE_MAPS_API_KEY` with the caps from DATA-SOURCING §1.4.
2. **Mahesh:** apply caller `001` and `002` and Tenent `009` in the SQL Editor, then enable RLS on every new table.
3. **Tenent session:** build `/api/internal/caller/*` exactly as in `docs/TENENT-CONTRACT.md`, the claim-link start parameter in the bot, and the leads tab. Then `run_scheduler.py --dry-run` must list due items, and preflight's "signed GET /amenities" must pass.
4. **M3 done criterion:** a simulator call on a test listing changes `stock_count` on the live site and the student alert fires. Needs step 3, plus a `--listing` option on the scheduler to call one real test listing with a scripted owner.
5. **M4:** Mahesh talks to the console (`./scripts/console.sh`) in Telugu, Tenglish and English, and re-runs `scripts/scenario_lab.py` after every rule change. Tune `numbers.py` and `lexicon.py` from the transcripts (`runtime/`).
6. **M5:**
   - an Exotel account and KYC, with Tenent registered on DLT as the Principal Entity;
   - a 140-series number for onboarding and a 1600-series number for refresh;
   - DND/NCPR scrubbing through the provider's API;
   - then write `app/transports/exotel.py`.
   - Test with Mahesh's own number, then 5 friendly owners, then 20 a day.
