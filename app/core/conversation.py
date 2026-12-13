"""Call conversation engine: GREET -> COLLECT -> READBACK -> CLOSE.

Design choices:
  * What the caller SAYS comes from fixed per-language templates (Telugu, Hindi,
    English). It never improvises, so it cannot promise or state anything wrong.
  * What the owner MEANS is worked out in two steps: deterministic rules first
    (number words -> digits, yes/no/busy/opt-out keywords), then the LLM only to
    map numbers to room types. Rules take priority for busy/opt-out.
  * Numbers are only accepted after an explicit read-back and "yes"
    (readback_confirmed). A correction during read-back updates the draft and
    reads back again.

Transport-agnostic: feed owner text in, get caller text out. Simulator, browser
mic and telephony transports all drive the same CallSession.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum

from app.core import interrupts
from app.core import lexicon as lx
from app.core.llm_router import LLMError, LLMRouter
from app.core.numbers import (DONT_KNOW, SAME_AS_BEFORE, _contains, detect_intent_keywords, fuzzy_yes_no, has_digits,
                               normalize_numbers, rule_all_rooms, rule_extract, rule_extract_zeros,
                               talks_about_rooms)

MAX_OWNER_TURNS = 10
MAX_REASKS = 2
MAX_CORRECTIONS = 2


class State(str, Enum):
    GREET = "GREET"
    COLLECT = "COLLECT"
    READBACK = "READBACK"
    DONE = "DONE"


@dataclass
class Variant:
    id: str
    label: str
    stock_count: int  # what Tenent currently shows
    total_beds: int | None = None


@dataclass
class CallContext:
    listing_id: str
    hostel_name: str
    owner_name: str
    language: str  # te-IN / hi-IN / en-IN
    variants: list[Variant]


@dataclass
class CallOutcome:
    status: str = "in_progress"  # confirmed | unconfirmed | callback | opted_out | dropped | closed | wrong_number
    counts: dict[str, int] = field(default_factory=dict)  # variant_id -> confirmed free beds
    readback_confirmed: bool = False
    transcript: list[dict] = field(default_factory=list)
    llm_calls: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- templates
TEMPLATES = {
    "te-IN": {
        "greet": "నమస్తే {owner} గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. "
                 "మీ {hostel} బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?",
        "greet_q": "మీ {hostel} బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?",
        "ask": "ప్రస్తుతం {rooms} లో ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?",
        "ask_missing": "మరి {rooms} లో ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?",
        "join": " మరియు ",
        "item": "{room} లో {n} బెడ్లు ఖాళీ",
        "item_one": "{room} లో 1 బెడ్ ఖాళీ",
        "item_zero": "{room} ఫుల్",
        "readback": "కన్ఫర్మ్ చేస్తున్నాను సార్, {items}. ఇది కరెక్టేనా?",
        "sorry": "క్షమించండి సార్, సరిగ్గా వినపడలేదు. ",
        "close_ok": "ధన్యవాదాలు సార్, మీ లిస్టింగ్ త్వరలో అప్డేట్ అవుతుంది. శుభదినం!",
        "close_unconfirmed": "పర్వాలేదు సార్, మేము టెలిగ్రామ్ లో కన్ఫర్మ్ చేసుకుంటాము. ధన్యవాదాలు!",
        "busy": "సరే సార్, కొంచెం సేపటి తర్వాత మళ్ళీ కాల్ చేస్తాను. ధన్యవాదాలు!",
        "opt_out": "క్షమించండి సార్, ఇకపై మీకు కాల్ చేయము. ధన్యవాదాలు.",
        "wrong_number": "క్షమించండి, ఇబ్బంది పెట్టినందుకు. శుభదినం!",
        "dont_know": "పర్వాలేదు సార్, మీ దగ్గర వివరాలు ఉన్నప్పుడు మళ్ళీ కాల్ చేస్తాము. ధన్యవాదాలు!",
        "words": {"Sharing": "షేరింగ్", "Non-AC": "నాన్ ఏసీ", "Non AC": "నాన్ ఏసీ", "AC": "ఏసీ",
                  "Single": "సింగిల్", "Dormitory": "డార్మిటరీ"},
    },
    "hi-IN": {
        "greet": "नमस्ते {owner} जी, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। "
                 "आपके {hostel} की बेड जानकारी अपडेट करने के लिए एक मिनट बात कर सकते हैं?",
        "greet_q": "आपके {hostel} की बेड जानकारी अपडेट करने के लिए एक मिनट बात कर सकते हैं?",
        "ask": "अभी {rooms} में कितने बेड खाली हैं?",
        "ask_missing": "और {rooms} में कितने बेड खाली हैं?",
        "join": " और ",
        "item": "{room} में {n} बेड खाली",
        "item_one": "{room} में 1 बेड खाली",
        "item_zero": "{room} फुल",
        "readback": "कन्फर्म कर रही हूँ, {items}। क्या यह सही है?",
        "sorry": "माफ़ कीजिए, ठीक से सुनाई नहीं दिया। ",
        "close_ok": "धन्यवाद, आपकी लिस्टिंग जल्द ही अपडेट हो जाएगी। आपका दिन शुभ हो!",
        "close_unconfirmed": "कोई बात नहीं, हम टेलीग्राम पर कन्फर्म कर लेंगे। धन्यवाद!",
        "busy": "ठीक है, मैं थोड़ी देर बाद फिर कॉल करूँगी। धन्यवाद!",
        "opt_out": "माफ़ कीजिए, अब हम आपको कॉल नहीं करेंगे। धन्यवाद।",
        "wrong_number": "परेशानी के लिए माफ़ कीजिए। आपका दिन शुभ हो!",
        "dont_know": "कोई बात नहीं, जब आपके पास जानकारी हो तब हम फिर कॉल करेंगे। धन्यवाद!",
        "words": {"Sharing": "शेयरिंग", "Non-AC": "नॉन एसी", "Non AC": "नॉन एसी", "AC": "एसी",
                  "Single": "सिंगल", "Dormitory": "डॉर्मिटरी"},
    },
    "en-IN": {
        "greet": "Namaste {owner}, this is an automated call from Tenent, and this call is recorded. "
                 "Do you have a minute to update bed availability at {hostel}?",
        "greet_q": "Do you have a minute to update bed availability at {hostel}?",
        "ask": "How many beds are free right now in {rooms}?",
        "ask_missing": "And how many beds are free in {rooms}?",
        "join": " and ",
        "item": "{room}: {n} beds free",
        "item_one": "{room}: 1 bed free",
        "item_zero": "{room}: full",
        "readback": "Let me confirm: {items}. Is that correct?",
        "sorry": "Sorry, I didn't catch that. ",
        "close_ok": "Thank you! Your listing will be updated shortly. Have a great day!",
        "close_unconfirmed": "No problem, we'll confirm with you on Telegram. Thank you!",
        "busy": "Sure, I'll call back a little later. Thank you!",
        "opt_out": "Sorry for the trouble. We won't call you again. Thank you.",
        "wrong_number": "Sorry for the trouble. Have a good day.",
        "dont_know": "No problem. We'll call back later when you have the numbers. Thank you!",
        "words": {},
    },
}

LANGUAGE_NAMES = {"te-IN": "Telugu", "hi-IN": "Hindi", "en-IN": "Indian English"}


def spoken_label(label: str, language: str) -> str:
    words = TEMPLATES[language]["words"]
    out = label
    for en in sorted(words, key=len, reverse=True):  # "Non-AC" before "AC"
        out = out.replace(en, words[en])
    return out


# --------------------------------------------------------------------------- session
class CallSession:
    def __init__(self, ctx: CallContext, llm: LLMRouter):
        if ctx.language not in TEMPLATES:
            raise ValueError(f"unsupported language {ctx.language}")
        self.ctx = ctx
        self.llm = llm
        self.t = TEMPLATES[ctx.language]
        self.state = State.GREET
        self.draft: dict[str, int] = {}
        self.outcome = CallOutcome()
        self._owner_turns = 0
        self._reasks = 0
        self._corrections = 0
        self._last_question = ""
        self._interrupts = 0
        self._last_kind: str | None = None
        self._streak = 0  # how many turns in a row the same interruption came up
        self._waiting = False
        self._started = time.time()

    # ---- helpers
    def _say(self, text: str, is_question: bool = True) -> str:
        if is_question:
            self._last_question = text
        self.outcome.transcript.append({"role": "caller", "text": text, "state": self.state.value,
                                        "ts": round(time.time() - self._started, 2)})
        return text

    def _rooms(self, ids: list[str]) -> str:
        by_id = {v.id: v for v in self.ctx.variants}
        return self.t["join"].join(spoken_label(by_id[i].label, self.ctx.language) for i in ids)

    def _missing(self) -> list[str]:
        return [v.id for v in self.ctx.variants if v.id not in self.draft]

    def _readback_text(self) -> str:
        items = []
        for v in self.ctx.variants:
            n = self.draft[v.id]
            key = "item_zero" if n == 0 else "item_one" if n == 1 else "item"
            items.append(self.t[key].format(room=spoken_label(v.label, self.ctx.language), n=n))
        return self.t["readback"].format(items=", ".join(items))

    def _say_q(self, prefix: str, question: str) -> str:
        """Say an answer/apology and then the question; remember only the question for the listener."""
        text = self._say(prefix + question)
        self._last_question = question
        return text

    def _current_question(self, short: bool = False) -> str:
        """The question the owner still owes an answer to, in the current language.

        short: after answering a side question, ask just the question, not the whole greeting again."""
        if self.state == State.GREET:
            key = "greet_q" if short else "greet"
            return self.t[key].format(owner=self.ctx.owner_name, hostel=self.ctx.hostel_name)
        if self.state == State.READBACK:
            return self._readback_text()
        missing = self._missing() or [v.id for v in self.ctx.variants]
        return self.t["ask_missing" if self.draft else "ask"].format(rooms=self._rooms(missing))

    def _switch_language(self, language: str) -> None:
        self.outcome.notes.append(f"language_switch:{self.ctx.language}->{language}")
        self.ctx.language = language
        self.t = TEMPLATES[language]

    def _interrupt(self, kind: str, extra: str | None) -> str | None:
        """Handle an interruption. Returns the caller's line, or None to read the text as an answer too."""
        self._streak = self._streak + 1 if self._last_kind == kind else 0
        again = self._streak % 2 == 1  # alternate the wording: never the same line 3 times in a row
        self._last_kind = kind
        say = lambda k: interrupts.reply(k, self.ctx.language, "refresh", again, hostel=self.ctx.hostel_name)  # noqa: E731
        if kind == "hostile":
            self.outcome.notes.append("hostile")
            return self._finish("opted_out", say("hostile"))
        if kind == "closed":
            self.outcome.notes.append("owner_says_closed")
            return self._finish("closed", say("closed"))
        if kind == "human":
            self.outcome.notes.append("wants_human")
            return self._finish("callback", say("human"))
        self._interrupts += 1
        if self._interrupts > interrupts.MAX_INTERRUPTS:
            return self._finish("unconfirmed", self.t["close_unconfirmed"])
        if kind == "language":
            self._switch_language(extra)
            return self._say_q(say("language"), self._current_question())
        if kind == "wait":
            self._waiting = True
            return self._say(say("wait"), is_question=False)
        if kind in ("repeat", "off_topic"):
            return self._say_q(say(kind), self._current_question(short=kind == "off_topic"))
        return None  # who / source / robot / cost / scam: answered together with whatever else was said

    def _finish(self, status: str, text: str) -> str:
        self.state = State.DONE
        self.outcome.status = status
        if status == "confirmed":
            self.outcome.counts = dict(self.draft)
            self.outcome.readback_confirmed = True
        return self._say(text)

    # ---- understanding the owner
    async def _understand(self, raw: str, normalized: str) -> tuple[str, dict[str, int]]:
        """Returns (intent, counts) where intent in counts|yes|no|busy|opt_out|dont_know|unclear|question|off_topic."""
        rule = detect_intent_keywords(raw) or (fuzzy_yes_no(raw) if not has_digits(normalized) else None)
        if rule in ("opt_out", "busy"):
            return rule, {}
        pairs = [(v.id, v.label) for v in self.ctx.variants]
        ids = [v.id for v in self.ctx.variants]
        if self.state != State.READBACK:
            if _contains(raw, SAME_AS_BEFORE) or _contains(normalized, SAME_AS_BEFORE):
                # "no change" / "2 sharing 4, rest same as before": named rooms get the new number, the rest stay
                said = {**rule_extract_zeros(normalized, pairs), **rule_extract(normalized, pairs)}
                counts = {v.id: v.stock_count for v in self.ctx.variants if v.id not in self.draft}
                counts.update(said)
                self.outcome.notes.append(f"same_as_before: kept {sorted(set(counts) - set(said))}")
                return "counts", counts
            if not has_digits(normalized) and _contains(raw, DONT_KNOW):
                return "dont_know", {}
            everything = rule_all_rooms(normalized, [i for i in ids if i not in self.draft])
            if everything:
                self.outcome.notes.append(f"rule_all_rooms: {everything}")
                return "counts", everything
        if not has_digits(normalized) and rule in ("yes", "no"):
            return rule, {}
        # The rules win over the LLM anyway; when they already read every room still asked for, the LLM
        # cannot change the answer, so don't wait for it.
        ruled = {**rule_extract_zeros(normalized, pairs), **rule_extract(normalized, pairs)}
        wanted = ids if self.state == State.READBACK else [i for i in ids if i not in self.draft]
        if ruled and wanted and set(wanted) <= set(ruled):
            self.outcome.notes.append(f"rules_only: {ruled}")
            return "counts", ruled

        rooms = "\n".join(f'  "{v.id}": "{v.label}" (listed now: {v.stock_count} free'
                          f'{f", total {v.total_beds} beds" if v.total_beds else ""})' for v in self.ctx.variants)
        system = (
            "You are the listening module of a phone agent that calls hostel owners in India to update how many "
            f"beds are vacant. The owner speaks {LANGUAGE_NAMES[self.ctx.language]}, possibly mixed with English. "
            "Number words were already converted to digits; '0 (full)' means zero beds free.\n"
            f"Room types (id: label):\n{rooms}\n"
            "IMPORTANT: the number inside a room type's name (the 2 in '2 sharing') is NOT a bed count. "
            "The bed count is the other number said for that room type.\n"
            "Return ONLY a JSON object: "
            '{"intent": "counts"|"yes"|"no"|"busy"|"opt_out"|"same_as_before"|"question"|"off_topic"|"unclear", '
            '"counts": {' + ", ".join(f'"{i}": integer or null' for i in ids) + "}}\n"
            "Rules: fill a count only if the owner clearly said it for that room type, else null. Never guess. "
            "If the owner corrects an earlier number, give the corrected number. "
            "'Same as before / no change' -> intent same_as_before. "
            "A question about the call or about Tenent -> question. Talk about anything unrelated to the hostel "
            "(cricket, loans, jokes, personal questions) -> off_topic."
        )
        user = f'The agent asked: "{self._last_question}"\nThe owner replied: "{normalized}"'
        try:
            parsed, res = await self.llm.chat_json(
                [{"role": "system", "content": system}, {"role": "user", "content": user}], max_tokens=200)
            self.outcome.llm_calls.append({"provider": res.provider, "model": res.model, "latency_ms": res.latency_ms})
        except LLMError as exc:
            # No LLM answered: the deterministic rules below still work on their own.
            self.outcome.notes.append(f"llm_failed: {str(exc)[:120]}")
            parsed = {"intent": rule or "unclear", "counts": {}}

        counts: dict[str, int] = {}
        for vid, value in (parsed.get("counts") or {}).items():
            if vid not in ids or value is None or isinstance(value, bool):
                continue
            try:
                n = int(value)
            except (TypeError, ValueError):
                continue
            if n >= 0:
                counts[vid] = n
        # Deterministic "<N> sharing ... <count>" matches fill gaps and win disagreements:
        # they only fire on unambiguous clauses, small LLMs sometimes drop or swap numbers.
        ruled = {**rule_extract_zeros(normalized, pairs), **rule_extract(normalized, pairs)}
        for vid, n in ruled.items():
            if vid in counts and counts[vid] != n:
                self.outcome.notes.append(f"rule_overrode_llm: {vid} llm={counts[vid]} rule={n}")
            elif vid not in counts:
                self.outcome.notes.append(f"rule_filled: {vid}={n}")
            counts[vid] = n

        intent = str(parsed.get("intent", "unclear"))
        if intent in ("question", "off_topic") and talks_about_rooms(raw):
            intent = "unclear"  # a misheard answer about beds ("...ఖాళీగా ఉన్నాయి?") is not small talk
        if counts:
            intent = "counts"
        elif intent == "counts":
            intent = rule or "unclear"
        return intent, counts

    # ---- public API
    def opening(self) -> str:
        return self._say(self.t["greet"].format(owner=self.ctx.owner_name, hostel=self.ctx.hostel_name))

    async def handle(self, owner_text: str) -> str:
        if self.state == State.DONE:
            raise RuntimeError("call already finished")
        normalized = normalize_numbers(owner_text, self.ctx.language)
        self.outcome.transcript.append({"role": "owner", "text": owner_text, "normalized": normalized,
                                        "state": self.state.value, "ts": round(time.time() - self._started, 2)})
        self._owner_turns += 1
        if self._owner_turns > MAX_OWNER_TURNS:
            return self._finish("unconfirmed", self.t["close_unconfirmed"])

        if owner_text.strip() in ("", "..."):  # silence: never read as a yes
            return self._reask(self._current_question())
        if self.state == State.GREET and lx.find_any(owner_text, lx.WRONG_NUMBER):
            self.outcome.notes.append("wrong_number")
            return self._finish("wrong_number", self.t["wrong_number"])
        info = None
        last_kind, self._last_kind = self._last_kind, None
        if detect_intent_keywords(owner_text) != "opt_out":
            hit = interrupts.detect(owner_text, self.ctx.language, normalized=normalized)
            self._last_kind = last_kind
            if hit and hit[0] in interrupts.INFO_KINDS and hit[0] == last_kind:
                hit = None  # the same question twice in a row: more likely an answer we mistook for one
                self._last_kind = None
            if hit:
                self.outcome.transcript[-1]["interrupt"] = hit[0]
                line = self._interrupt(*hit)
                if line is not None:
                    return line
                info = interrupts.reply(hit[0], self.ctx.language, "refresh")
        waiting, self._waiting = self._waiting, False

        answer = owner_text
        if info:  # read yes / no / numbers only from the part that is not the question
            answer = interrupts.answer_part(owner_text)
        if info and not answer:
            intent, counts = "unclear", {}  # it was only a question: answer it, no LLM needed
        else:
            intent, counts = await self._understand(
                answer, normalized if answer == owner_text else normalize_numbers(answer, self.ctx.language))
        self.outcome.transcript[-1]["understood"] = {"intent": intent, "counts": counts}

        if not counts and intent in ("unclear", "question", "off_topic") and (info or waiting or intent != "unclear"):
            # nothing usable, but it was a question we answered, the end of a "wait", or small talk
            if not info and intent != "unclear":
                self._interrupts += 1
                if self._interrupts > interrupts.MAX_INTERRUPTS:
                    return self._finish("unconfirmed", self.t["close_unconfirmed"])
                self._streak = self._streak + 1 if last_kind == "off_topic" else 0
                again = self._streak % 2 == 1
                self._last_kind = "off_topic"
                info = interrupts.reply("off_topic", self.ctx.language, "refresh", again)
            return self._say_q(info or "", self._current_question(short=bool(info) or not waiting))

        reply = await self._respond(intent, counts)
        if info:  # "Yes, who is this?": answer the question, then carry on
            reply = info + reply
            self.outcome.transcript[-1]["text"] = reply
            # the listener keeps seeing just the question, without our answer in front of it
        return reply

    async def _respond(self, intent: str, counts: dict[str, int]) -> str:

        if intent == "opt_out":
            return self._finish("opted_out", self.t["opt_out"])
        if intent == "busy":
            return self._finish("callback", self.t["busy"])
        if intent == "dont_know":
            self.outcome.notes.append("owner_does_not_know")
            return self._finish("callback", self.t["dont_know"])

        if intent == "same_as_before":
            asked = self._missing() or [v.id for v in self.ctx.variants]
            counts = {v.id: v.stock_count for v in self.ctx.variants if v.id in asked}
            intent = "counts"

        if self.state == State.READBACK:
            if intent == "yes":
                return self._finish("confirmed", self.t["close_ok"])
            if intent == "counts":
                self._corrections += 1
                if self._corrections > MAX_CORRECTIONS:
                    return self._finish("unconfirmed", self.t["close_unconfirmed"])
                self.draft.update(counts)
                self.outcome.notes.append(f"correction: {counts}")
                return self._say(self._readback_text())
            if intent == "no":
                self.state = State.COLLECT
                self.draft.clear()
                return self._say(self.t["ask"].format(rooms=self._rooms([v.id for v in self.ctx.variants])))
            return self._reask(self._readback_text())

        # GREET or COLLECT
        if intent == "counts":
            self.draft.update(counts)
        elif self.state == State.GREET and intent in ("yes", "unclear"):
            self.state = State.COLLECT
            return self._say(self.t["ask"].format(rooms=self._rooms(self._missing())))
        elif self.state == State.GREET and intent == "no":
            return self._finish("callback", self.t["busy"])

        self.state = State.COLLECT
        missing = self._missing()
        if not missing:
            self.state = State.READBACK
            return self._say(self._readback_text())
        key = "ask_missing" if self.draft else "ask"
        question = self.t[key].format(rooms=self._rooms(missing))
        return self._reask(question) if intent != "counts" else self._say(question)

    def _reask(self, question: str) -> str:
        self._reasks += 1
        if self._reasks > MAX_REASKS:
            return self._finish("unconfirmed", self.t["close_unconfirmed"])
        return self._say(self.t["sorry"] + question)

    def hangup(self) -> None:
        """The line dropped or the owner hung up. Nothing unconfirmed is ever kept."""
        if self.state != State.DONE:
            self.state = State.DONE
            self.outcome.status = "dropped"
            self.outcome.notes.append("hangup_before_done")

    @property
    def done(self) -> bool:
        return self.state == State.DONE
