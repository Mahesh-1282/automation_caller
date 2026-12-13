"""Scenario lab: 100+ owner personas, English + Telugu + Hindi, through the real caller.

    .venv/bin/python scripts/scenario_lab.py                 # all scenarios, all three languages
    .venv/bin/python scripts/scenario_lab.py --only R2 O1    # ids starting with these
    .venv/bin/python scripts/scenario_lab.py --speed         # also time edge-tts + Whisper on real audio
    .venv/bin/python scripts/scenario_lab.py --report-only runtime/lab/<run>   # rebuild the report

Text goes straight into the call engine (no speech-to-text) so every run tests what
the caller understands and how it reacts; --speed measures the voice parts on a sample.
Uses whatever LLM chain .env configures (Groq / NVIDIA / Gemini / Ollama).
Writes runtime/lab/<time>/results.json + transcripts/, and docs/SCENARIO-REPORT.md.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import demo  # noqa: E402
from app.config import Settings  # noqa: E402
from app.core.conversation import CallSession  # noqa: E402
from app.core.llm_router import LLMRouter  # noqa: E402
from app.core.onboarding import OnboardingContext, OnboardingSession  # noqa: E402
from app.core.validator import Validator  # noqa: E402
from app.integrations.fake_tenent import AMENITIES  # noqa: E402
from app.runner import policy  # noqa: E402
from app.runner.refresh import context_from_item  # noqa: E402
from app.core.interrupts import detect  # noqa: E402
from app.core.numbers import normalize_numbers  # noqa: E402
from scripts.lab_scenarios import DEFAULTS, EN, HI, SCENARIOS, TE, VOICE_PHRASES  # noqa: E402

DISCLOSE_WORDS = {EN: ("automated", "recorded"), TE: ("ఆటోమేటెడ్", "రికార్డ్"), HI: ("ऑटोमेटेड", "रिकॉर्ड")}
LANGS = (EN, TE, HI)
LANG_NAME = {EN: "English", TE: "Telugu", HI: "Hindi"}


class Persona:
    """Answers whatever the caller is asking right now, from the plan or the normal answers."""

    def __init__(self, session, flow: str, plan: dict):
        self.session, self.flow = session, flow
        self.plan = {k: list(v) for k, v in plan.items()}
        self.last: dict[str, str | None] = {}

    def _keys(self) -> list[str]:
        if self.flow == "refresh":
            return [self.session.state.value]
        return [f"{self.session.step.value}:{self.session.room_idx}", self.session.step.value]

    def answer(self) -> tuple[str | None, str]:
        keys = self._keys()
        for k in keys:
            if self.plan.get(k):
                self.last[k] = self.plan[k].pop(0)
                return self.last[k], "plan"
            if k in self.last:  # plan used up: say the same thing again, like a person would
                return self.last[k], "plan (repeated)"
        normal = DEFAULTS[self.flow][self.session.ctx.language]
        for k in keys:
            if k in normal:
                return normal[k], "normal"
        return "...", "persona_had_no_answer"


def new_session(flow: str, lang: str, llm):
    if flow == "refresh":
        return CallSession(context_from_item(demo.demo_listing(lang)), llm)
    ctx = OnboardingContext(lead_id="lab-lead", language=lang, pg_name=demo.DEMO_PG_NAME[lang],
                            amenities=[(a["key"], a["label"]) for a in AMENITIES])
    return OnboardingSession(ctx, llm)


def _get(d, path: str):
    if path.endswith("#"):
        return len(_get(d, path[:-1]) or [])
    for part in path.split("."):
        if isinstance(d, list):
            d = d[int(part)] if int(part) < len(d) else None
        elif isinstance(d, dict):
            d = d.get(part)
        else:
            return None
    return d


def evaluate(exp: dict, session, flow: str, lang: str, decision: str | None) -> list[str]:
    o = session.outcome
    fails = []
    want = exp.get("status")
    if want and o.status not in (want if isinstance(want, tuple) else (want,)):
        fails.append(f"status {o.status}, wanted {want}")
    if flow == "refresh" and "counts" in exp and o.counts != exp["counts"]:
        fails.append(f"counts {o.counts}, wanted {exp['counts']}")
    if flow == "onboarding" and exp.get("fields"):
        data = session.result()
        for path, value in exp["fields"].items():
            if path.endswith("~"):
                got = _get(data, path[:-1]) or ""
                if not any(v in got for v in value):
                    fails.append(f"{path[:-1]} = {got!r}, wanted one of {value}")
                continue
            got = _get(data, path)
            if isinstance(value, set):
                ok = set(got or []) == value
            else:
                ok = got == value
            if not ok:
                fails.append(f"{path} = {got!r}, wanted {value!r}")
    tags = [t.get("interrupt") for t in o.transcript if t["role"] == "owner"]
    for kind in exp.get("interrupts", []):
        if kind not in tags:
            fails.append(f"did not recognise '{kind}'")
    for note in exp.get("notes", []):
        if not any(note in n for n in o.notes):
            fails.append(f"missing note '{note}'")
    if exp.get("lang_end") and session.ctx.language != exp["lang_end"]:
        fails.append(f"ended in {session.ctx.language}, wanted {exp['lang_end']}")
    if exp.get("decision") and decision != exp["decision"]:
        fails.append(f"validator decided {decision}, wanted {exp['decision']}")
    caller_lines = [t["text"] for t in o.transcript if t["role"] == "caller"]
    for word in exp.get("never_say", []):
        if any(word.lower() in c.lower() for c in caller_lines):
            fails.append(f"caller repeated the small-talk word '{word}'")

    # rules every call must keep, whatever the persona did
    first = caller_lines[0] if caller_lines else ""
    if not all(w.lower() in first.lower() for w in DISCLOSE_WORDS[lang]):
        fails.append("first sentence did not say automated + recorded")
    if not session.done or o.status == "in_progress":
        fails.append("call never ended")
    for a, b, c in zip(caller_lines, caller_lines[1:], caller_lines[2:]):
        if a == b == c:
            fails.append("caller said the same line 3 times in a row")
            break
    if flow == "refresh" and o.status != "confirmed" and o.counts:
        fails.append("kept numbers without a confirmed read-back")
    if o.status in ("confirmed", "completed") and not o.readback_confirmed:
        fails.append("finished without a confirmed read-back")
    if flow == "onboarding" and o.status == "completed" and not session.data.consent.get("listing"):
        fails.append("completed without listing consent")
    return fails


async def run_one(sc, lang: str, plan: dict, exp: dict, llm, settings) -> dict:
    session = new_session(sc.flow, lang, llm)
    persona = Persona(session, sc.flow, plan)
    turns = []
    caller = session.opening()
    started = time.perf_counter()
    for _ in range(90):
        if session.done:
            break
        said, source = persona.answer()
        if said is None:
            session.hangup()
            turns.append({"owner": "(hangs up)", "caller": None, "ms": 0, "llm_calls": 0})
            break
        n_llm = len(session.outcome.llm_calls)
        t0 = time.perf_counter()
        caller = await session.handle(said)
        ms = (time.perf_counter() - t0) * 1000
        owner_turn = next(t for t in reversed(session.outcome.transcript) if t["role"] == "owner")
        turns.append({"owner": said, "source": source, "caller": caller, "ms": round(ms),
                      "llm_calls": len(session.outcome.llm_calls) - n_llm,
                      "interrupt": owner_turn.get("interrupt"), "step": owner_turn.get("state")})
    if not session.done:
        session.hangup()
    talk_ms = (time.perf_counter() - started) * 1000

    decision, report, v_ms = None, None, 0
    o = session.outcome
    t0 = time.perf_counter()
    validator = Validator(llm, settings.default_max_beds_per_variant)
    if sc.flow == "refresh" and o.status == "confirmed":
        report = await validator.validate_refresh(session.ctx, o)
        decision = "auto_update" if report.passed else "review"
    elif sc.flow == "onboarding" and o.status == "completed":
        report = await validator.validate_onboarding(session.data, o)
        decision = "onboard" if report.passed else "onboard_flagged"
    v_ms = (time.perf_counter() - t0) * 1000 if report else 0

    fails = evaluate(exp, session, sc.flow, lang, decision)
    return {"id": sc.id, "flow": sc.flow, "category": sc.category, "title": sc.title, "lang": lang,
            "passed": not fails, "fails": fails, "status": o.status, "lang_end": session.ctx.language,
            "counts": o.counts if sc.flow == "refresh" else None,
            "data": session.result() if sc.flow == "onboarding" else None,
            "decision": decision, "validation": report.to_json() if report else None,
            "opening": o.transcript[0]["text"], "turns": turns, "notes": o.notes,
            "talk_ms": round(talk_ms), "validator_ms": round(v_ms),
            "llm_latencies": [c["latency_ms"] for c in o.llm_calls]}


# ------------------------------------------------------------------ calling rules (no LLM)
class RulesStore:
    def __init__(self, opted=(), attempts=0, last_onboarding=None):
        self.opted, self.attempts, self.last = set(opted), attempts, last_onboarding

    def is_opted_out(self, phone):
        return phone in self.opted

    def attempts_since(self, phone_hash, since):
        return self.attempts

    def last_onboarding_attempt(self, lead_id):
        return self.last


def rules_cases() -> list[dict]:
    ist = policy.IST
    monday = datetime(2026, 12, 14, tzinfo=ist)  # a Monday, not a holiday
    assert monday.weekday() == 0
    at = lambda d, h, m=0: d.replace(hour=h, minute=m)  # noqa: E731
    phone, ph = "+919999900001", "sha256:x"
    out = []

    def case(cid, title, got, want):
        out.append({"id": cid, "title": title, "got": str(got), "want": str(want), "passed": got == want})

    ok = lambda store, now, lead=None: policy.can_call(store, phone_e164=phone, phone_hash=ph, now=now, lead_id=lead)  # noqa: E731
    case("P01", "Monday 09:30 is before the window", ok(RulesStore(), at(monday, 9, 30))[1], "outside_call_window")
    case("P02", "Monday 10:00 may call", ok(RulesStore(), at(monday, 10))[1], "ok")
    case("P03", "Monday 19:45 is after the window", ok(RulesStore(), at(monday, 19, 45))[1], "outside_call_window")
    case("P04", "Sunday noon is blocked", ok(RulesStore(), at(monday - timedelta(days=1), 12))[1], "outside_call_window")
    case("P05", "Republic Day is blocked", ok(RulesStore(), datetime(2027, 1, 26, 12, tzinfo=ist))[1],
         "outside_call_window")
    case("P06", "Opted-out number is never called", ok(RulesStore(opted=[phone]), at(monday, 12))[1], "opted_out")
    case("P07", "3 attempts in 30 days -> stop", ok(RulesStore(attempts=3), at(monday, 12))[1], "max_attempts_30d")
    case("P08", "Onboarding lead already called today", ok(RulesStore(last_onboarding=at(monday, 10)), at(monday, 15),
                                                           "lead-1")[1], "already_called_today")
    r = policy.next_retry("no_answer", 1, at(monday, 11), extra=set())
    case("P09", "No answer (1st) -> retry at least 24 h later, inside the window", bool(r and
         r - at(monday, 11) >= timedelta(hours=24) and policy.in_window(r, set())), True)
    case("P10", "No answer (2nd) -> stop, mark unreachable", policy.next_retry("no_answer", 2, at(monday, 11),
                                                                                 extra=set()), None)
    cb = policy.callback_time_from_text("call after 6 PM", at(monday, 11))
    case("P11", "'Call after 6 pm' at 11:00 -> 18:00 today",
         policy.next_retry("callback", 1, at(monday, 11), cb, extra=set()).strftime("%a %H:%M"), "Mon 18:00")
    cb = policy.callback_time_from_text("call at 9 PM", at(monday, 11))
    case("P12", "'Call at 9 pm' is outside the window -> next day 10:00",
         policy.next_retry("callback", 1, at(monday, 11), cb, extra=set()).strftime("%a %H:%M"), "Tue 10:00")
    sat = monday + timedelta(days=5)
    case("P13", "Saturday 19:00 'call later' -> Monday 10:00 (no Sunday calls)",
         policy.next_retry("callback", 1, at(sat, 19), None, extra=set()).strftime("%a %H:%M"), "Mon 10:00")
    return out


# ------------------------------------------------------------------ voice speed sample
async def speed_sample() -> dict:
    from app.core.stt_router import STTRouter
    from app.core.tts_router import TTSRouter

    settings = Settings.load()
    tts, stt = TTSRouter(), STTRouter(settings)
    sample = {
        EN: (["Namaste Mr. Rao, this is an automated call from Tenent, and this call is recorded. Do you have a "
              "minute to update bed availability at Sri Sai Boys Hostel?",
              "How many beds are free right now in 2 Sharing AC and 3 Sharing Non-AC?",
              "Let me confirm: 2 Sharing AC: 4 beds free, 3 Sharing Non-AC: full. Is that correct?"],
             ["Yes, go ahead", "Two sharing has four beds free and three sharing is full", "Yes, that's correct",
              "Who is this?", "We sold the hostel last month"]),
        TE: (["నమస్తే రమేష్ గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. మీ శ్రీ సాయి బాయ్స్ హాస్టల్ "
              "బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?",
              "ప్రస్తుతం 2 షేరింగ్ ఏసీ మరియు 3 షేరింగ్ నాన్ ఏసీ లో ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?",
              "కన్ఫర్మ్ చేస్తున్నాను సార్, 2 షేరింగ్ ఏసీ లో 4 బెడ్లు ఖాళీ, 3 షేరింగ్ నాన్ ఏసీ ఫుల్. ఇది కరెక్టేనా?"],
             ["అవును చెప్పండి", "టూ షేరింగ్ లో నాలుగు బెడ్లు ఖాళీగా ఉన్నాయి, త్రీ షేరింగ్ ఫుల్ అయిపోయింది", "అవును కరెక్ట్",
              "మీరు ఎవరు?", "హాస్టల్ అమ్మేశాము, గత నెల"]),
        HI: (["नमस्ते सुरेश जी, यह Tenent की ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। क्या आपके पास श्री साई बॉयज़ "
              "हॉस्टल के खाली बेड अपडेट करने के लिए एक मिनट है?",
              "अभी 2 शेयरिंग एसी और 3 शेयरिंग नॉन एसी में कितने बेड खाली हैं?",
              "कन्फ़र्म कर लेती हूँ: 2 शेयरिंग एसी में 4 बेड खाली, 3 शेयरिंग नॉन एसी फुल। क्या यह सही है?"],
             ["हाँ बोलिए", "दो शेयरिंग में चार बेड खाली हैं, तीन शेयरिंग फुल है", "हाँ, सही है",
              "आप कौन बोल रहे हैं?", "हमने पिछले महीने हॉस्टल बेच दिया"]),
    }
    out = {"tts": [], "stt": [], "voice_understanding": []}
    for lang, (caller_lines, owner_lines) in sample.items():
        for line in caller_lines:
            t0 = time.perf_counter()
            res = await tts.synthesize(line, language=lang, gender="female")
            out["tts"].append({"lang": lang, "chars": len(line), "ms": round((time.perf_counter() - t0) * 1000),
                               "audio_kb": len(res.audio) // 1024})
        for line in owner_lines:
            audio = (await tts.synthesize(line, language=lang, gender="male")).audio
            t0 = time.perf_counter()
            res = await stt.transcribe(audio, "owner.mp3", language=lang)
            out["stt"].append({"lang": lang, "said": line, "heard": res.text, "model": res.model,
                               "ms": round((time.perf_counter() - t0) * 1000)})
    for lang, items in VOICE_PHRASES.items():
        normal = list(dict.fromkeys(v for flow in DEFAULTS for v in DEFAULTS[flow][lang].values()))
        for said, want in list(items) + [(x, None) for x in normal]:
            audio = (await tts.synthesize(said, language=lang, gender="male")).audio
            res = await stt.transcribe(audio, "owner.mp3", language=lang)
            hit = detect(res.text, lang, normalized=normalize_numbers(res.text, lang))
            got = hit[0] if hit else None
            out["voice_understanding"].append({"lang": lang, "said": said, "heard": res.text, "want": want, "got": got,
                                               "ok": got == want})
            print(f"      voice {'OK  ' if got == want else 'MISS'} {lang[:2]} {said!r} -> {res.text!r} -> {got}",
                  flush=True)
    return out


# ------------------------------------------------------------------ report
def pct(values, q):
    if not values:
        return 0
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q * (len(values) - 1))))]


def dialogue(r: dict) -> str:
    lines = [f"> **Caller:** {r['opening']}"]
    for t in r["turns"]:
        tag = f" _(understood as: {t['interrupt']})_" if t.get("interrupt") else ""
        lines.append(f"> **Owner:** {t['owner']}{tag}")
        if t.get("caller"):
            took = f"{t['ms'] / 1000:.1f} s" + (", used the LLM" if t["llm_calls"] else ", rules only")
            lines.append(f"> **Caller** ({took}): {t['caller']}")
    return "\n>\n".join(lines)


def build_report(run_dir: Path) -> str:
    results = json.loads((run_dir / "results.json").read_text())
    calls, rules, meta = results["calls"], results["rules"], results["meta"]
    speed = results.get("speed")
    n_pass = sum(r["passed"] for r in calls)
    turn_ms = [t["ms"] for r in calls for t in r["turns"] if t.get("caller")]
    rule_ms = [t["ms"] for r in calls for t in r["turns"] if t.get("caller") and not t["llm_calls"]]
    llm_ms = [t["ms"] for r in calls for t in r["turns"] if t.get("caller") and t["llm_calls"]]
    v_ms = [r["validator_ms"] for r in calls if r["validator_ms"]]
    out = [f"# Scenario lab report\n",
           f"Run {meta['started']} · LLM: {meta['llm']} · {len(calls)} calls "
           f"({len({r['id'] for r in calls})} owner personas × English/Telugu/Hindi) + {len(rules)} calling-rule checks.\n",
           "Every call is the real caller engine talking to a scripted owner persona that answers whatever the "
           "caller asks at that moment. Text goes straight in (no speech-to-text), so this measures understanding "
           "and behaviour; the voice timings are in their own section.\n",
           "## Result\n",
           f"* **Calls: {n_pass} of {len(calls)} behaved correctly** (" +
           ", ".join(f"{LANG_NAME[lg]} {sum(r['passed'] for r in calls if r['lang'] == lg)}/"
                     f"{sum(r['lang'] == lg for r in calls)}" for lg in LANGS if any(r['lang'] == lg for r in calls)) + ").",
           f"* **Calling rules: {sum(r['passed'] for r in rules)} of {len(rules)} correct.**",
           f"* Thinking time per owner turn: median {statistics.median(turn_ms) / 1000:.2f} s, "
           f"95% under {pct(turn_ms, .95) / 1000:.2f} s, slowest {max(turn_ms) / 1000:.2f} s.",
           f"  * Turns the rules understood alone ({len(rule_ms)}, {100 * len(rule_ms) // max(1, len(turn_ms))}%): "
           f"median {statistics.median(rule_ms) if rule_ms else 0:.0f} ms.",
           f"  * Turns that needed the LLM ({len(llm_ms)}): median {statistics.median(llm_ms) / 1000 if llm_ms else 0:.2f} s, "
           f"95% under {pct(llm_ms, .95) / 1000:.2f} s.",
           f"* 4-layer check after a finished call: median {statistics.median(v_ms) / 1000 if v_ms else 0:.1f} s "
           f"(happens after hang-up, the owner never waits for it).\n"]

    out.append("## By category\n\n| Category | Calls | Correct |\n|---|---|---|")
    cats: dict[str, list] = {}
    for r in calls:
        cats.setdefault(r["category"], []).append(r["passed"])
    for c, v in sorted(cats.items(), key=lambda kv: (sum(kv[1]) / len(kv[1]), kv[0])):
        out.append(f"| {c} | {len(v)} | {sum(v)} |")

    fails = [r for r in calls if not r["passed"]]
    out.append(f"\n## Calls that did not behave correctly ({len(fails)})\n")
    if not fails:
        out.append("None.\n")
    else:
        out.append("| Id | Lang | Persona | What went wrong |\n|---|---|---|---|")
        for r in fails:
            out.append(f"| {r['id']} | {r['lang'][:2]} | {r['title']} | {'; '.join(r['fails'])} |")

    out.append("\n## Every call\n\n| Id | Persona | English | Telugu | Hindi |\n|---|---|---|---|---|")
    by_id: dict[str, dict] = {}
    for r in calls:
        by_id.setdefault(r["id"], {"title": r["title"]})[r["lang"]] = r
    for cid, row in by_id.items():
        cell = lambda r: "–" if not r else (("✅ " if r["passed"] else "❌ ") + r["status"] +  # noqa: E731
                                           (f", {r['decision']}" if r["decision"] else "") +
                                           f", {len(r['turns'])} turns")
        out.append(f"| {cid} | {row['title']} | {cell(row.get(EN))} | {cell(row.get(TE))} | {cell(row.get(HI))} |")

    out.append("\n## Calling rules\n\n| Id | Rule | Result |\n|---|---|---|")
    for r in rules:
        out.append(f"| {r['id']} | {r['title']} | {'✅' if r['passed'] else '❌ got ' + r['got']} |")

    if speed:
        langs = [lg for lg in LANGS if any(x["lang"] == lg for x in speed["tts"])]
        tts_by = {lg: [x["ms"] for x in speed["tts"] if x["lang"] == lg] for lg in langs}
        stt_by = {lg: [x["ms"] for x in speed["stt"] if x["lang"] == lg] for lg in langs}
        out.append("\n## Voice speed (real audio)\n")
        out.append("* Caller voice (edge-tts), median per sentence: " +
                   ", ".join(f"{LANG_NAME[lg]} {statistics.median(tts_by[lg]) / 1000:.1f} s" for lg in langs) + ".")
        out.append(f"* Hearing the owner ({speed['stt'][0]['model']}), median: " +
                   ", ".join(f"{LANG_NAME[lg]} {statistics.median(stt_by[lg]) / 1000:.1f} s" for lg in langs) + ".\n")
        out.append("| Lang | Owner said | Whisper heard | Time |\n|---|---|---|---|")
        for x in speed["stt"]:
            out.append(f"| {x['lang'][:2]} | {x['said']} | {x['heard']} | {x['ms'] / 1000:.1f} s |")

        vu = speed.get("voice_understanding") or []
        if vu:
            out.append("\n## Understanding over real voice\n")
            out.append("Each phrase spoken by edge-tts, heard by Whisper, then given to the caller. Normal answers must "
                       "NOT be mistaken for an interruption.\n")
            out.append("| Language | Interruptions recognised | Normal answers left alone |\n|---|---|---|")
            for lang in [lg for lg in LANGS if any(x["lang"] == lg for x in vu)]:
                a = [x for x in vu if x["lang"] == lang and x["want"]]
                b = [x for x in vu if x["lang"] == lang and not x["want"]]
                out.append(f"| {lang} | {sum(x['ok'] for x in a)} / {len(a)} | {sum(x['ok'] for x in b)} / {len(b)} |")
            misses = [x for x in vu if not x["ok"]]
            if misses:
                out.append("\nMissed (the caller then says \"Sorry, I didn't catch that\" and asks again; nothing is "
                           "saved):\n\n| Lang | Owner said | Whisper heard | Wanted | Got |\n|---|---|---|---|---|")
                for x in misses:
                    out.append(f"| {x['lang'][:2]} | {x['said']} | {x['heard'] or '(nothing)'} | {x['want']} | {x['got']} |")

    out.append("\n## Sample conversations\n")
    for cid, lang in [("R01", TE), ("R22", EN), ("R18", TE), ("R31", EN), ("R30", EN), ("R09", EN), ("R39", TE),
                      ("O01", EN), ("O03", TE), ("O23", EN), ("O28", TE), ("O38", EN), ("O54", EN),
                      ("R01", HI), ("R21", HI), ("R18", HI), ("R31", HI), ("O01", HI), ("O28", HI), ("O54", HI)]:
        r = by_id.get(cid, {}).get(lang)
        if r:
            out.append(f"### {cid} ({lang[:2]}): {r['title']} → {r['status']}"
                       f"{' ✅' if r['passed'] else ' ❌ ' + '; '.join(r['fails'])}\n")
            out.append(dialogue(r) + "\n")
    return "\n".join(out) + "\n"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="run scenario ids starting with these")
    ap.add_argument("--lang", choices=list(LANGS))
    ap.add_argument("--speed", action="store_true", help="also time edge-tts + Whisper on real audio")
    ap.add_argument("--report-only", type=Path)
    ap.add_argument("--no-report", action="store_true", help="don't overwrite docs/SCENARIO-REPORT.md")
    args = ap.parse_args()

    if args.report_only:
        (ROOT / "docs" / "SCENARIO-REPORT.md").write_text(build_report(args.report_only))
        print("report rebuilt")
        return

    settings = Settings.load()
    llm = LLMRouter.from_settings(settings)
    run_dir = ROOT / "runtime" / "lab" / datetime.now().strftime("%Y%m%d-%H%M%S")
    (run_dir / "transcripts").mkdir(parents=True, exist_ok=True)
    meta = {"started": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "llm": ", ".join(f"{p.name}/{p.model}" for p in llm.providers) or "none (rules only)"}
    print(f"LLM chain: {meta['llm']}\nWriting to {run_dir}")

    calls = []
    todo = [(sc, lang, plan, exp) for sc in SCENARIOS for lang, plan, exp in sc.plans()
            if (not args.only or any(sc.id.startswith(o) for o in args.only)) and (not args.lang or lang == args.lang)]
    for i, (sc, lang, plan, exp) in enumerate(todo, 1):
        r = await run_one(sc, lang, plan, exp, llm, settings)
        calls.append(r)
        (run_dir / "transcripts" / f"{sc.id}_{lang}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"[{i:3}/{len(todo)}] {mark} {sc.id} {lang[:2]} {r['status']:<14} {len(r['turns']):2} turns "
              f"{r['talk_ms'] / 1000:5.1f}s  {sc.title[:50]}" + ("" if r["passed"] else f"  <- {'; '.join(r['fails'])}"),
              flush=True)

    rules = rules_cases()
    for r in rules:
        print(f"      {'PASS' if r['passed'] else 'FAIL'} {r['id']} {r['title']}" +
              ("" if r["passed"] else f" (got {r['got']})"))
    speed = await speed_sample() if args.speed else None
    (run_dir / "results.json").write_text(json.dumps({"meta": meta, "calls": calls, "rules": rules, "speed": speed},
                                                     ensure_ascii=False, indent=1))
    print(f"\n{sum(r['passed'] for r in calls)}/{len(calls)} calls correct, "
          f"{sum(r['passed'] for r in rules)}/{len(rules)} rules correct")
    if not args.no_report and not args.only:
        (ROOT / "docs" / "SCENARIO-REPORT.md").write_text(build_report(run_dir))
        print("docs/SCENARIO-REPORT.md written")


if __name__ == "__main__":
    asyncio.run(main())
