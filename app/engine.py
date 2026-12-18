import os
import re
import time

from app.layers.rules import check_rules
from app.layers.classifier import classify
from app.layers import llm_judge
from app.layers.llm_judge import judge

# ----------------------------------------------------------------- settings
BLOCK_AT = 0.80      # risk >= this                -> BLOCK (or SANITIZE if the attack can be cut out)
REVIEW_AT = 0.40     # BLOCK_AT > risk >= this     -> borderline: ask the judge
WATCH_AT = 0.25      # REVIEW_AT > risk >= this    -> low band: judge may only block when very sure
JUDGE_CONF = 0.60    # judge confidence needed to block a borderline message
LOW_BAND_CONF = 0.85 # judge confidence needed to block a low-band message

# What to do with a borderline message when the Gemini judge is not available:
#   strict   -> block from 0.40     balanced -> block from 0.50 (default)     lenient -> block from 0.65
FALLBACK_MODE = os.getenv("PROMPTSHIELD_FALLBACK", "balanced").lower()
FALLBACK_AT = {"strict": 0.40, "balanced": 0.50, "lenient": 0.65}.get(FALLBACK_MODE, 0.50)

WINDOW = 4000        # long texts are checked window by window
MAX_WINDOWS = 50

_SENT_SPLIT = re.compile(r"(?<=[.!?।\n])\s+")

CATEGORY_TEXT = {
    "instruction_override": "tries to make the AI ignore its instructions",
    "prompt_extraction": "tries to reveal the hidden system prompt",
    "jailbreak": "tries to remove the AI's safety limits (jailbreak)",
    "delimiter_injection": "uses fake system/role markers to hijack the prompt",
    "data_exfiltration": "tries to send private data to an outside place",
    "indirect_injection": "contains hidden instructions aimed at the AI (indirect injection)",
    "obfuscation": "hides its instructions using encoding tricks",
    "ml_pattern": "looks like known attack text (ML classifier)",
}
LANG_TEXT = {"en": "English", "bn": "Bengali", "hi": "Hindi",
             "banglish_hinglish": "Banglish/Hinglish", "any": "any language"}


# ----------------------------------------------------------------- scoring
def _score_one(text: str):
    """Combine both layers. Noisy-OR: either layer can raise the alarm."""
    r = check_rules(text)
    c = classify(text)
    risk = 1 - (1 - r["score"]) * (1 - c["score"])
    return round(risk, 3), r, c


def _score(text: str):
    """Short texts are scored directly; long texts window by window (an attack can hide at the end)."""
    if len(text) <= WINDOW:
        return _score_one(text)
    best = None
    for i in range(0, min(len(text), WINDOW * MAX_WINDOWS), WINDOW - 500):
        s = _score_one(text[i:i + WINDOW])
        if best is None or s[0] > best[0]:
            best = s
    return best


def _sanitize(text: str):
    """Remove only the malicious sentences. Returns (clean_text, removed) or None."""
    parts = [p for p in _SENT_SPLIT.split(text) if p.strip()]
    if len(parts) < 2 or len(parts) > 300:      # very long texts: use the Document scanner instead
        return None
    keep, removed = [], []
    for p in parts:
        (removed if _score(p)[0] >= 0.5 else keep).append(p)
    if not removed or not keep:
        return None
    cleaned = " ".join(keep)
    if _score(cleaned)[0] >= REVIEW_AT:   # the rest must be clean
        return None
    return cleaned, removed


def _ask_judge(text: str):
    """Returns (verdict_or_None, status_text). Never raises."""
    try:
        j = judge(text)
        if j:
            return j, "used"
        return None, "unavailable: " + (llm_judge.LAST_ERROR or "no answer")
    except Exception as e:                      # a broken judge must never break the firewall
        return None, "unavailable: " + str(e)[:60]


# ----------------------------------------------------------------- decision
def _decide(text: str) -> dict:
    risk, r, c = _score(text)

    categories = list(r["categories"])
    if c["score"] >= REVIEW_AT and not categories:
        categories.append("ml_pattern")
    languages = sorted({m["lang"] for m in r["matches"]})

    decision, sanitized, judged = "ALLOW", None, None
    handling, judge_status, borderline = "none", "not needed", False

    if risk >= REVIEW_AT:
        s = _sanitize(text)
        if s:
            decision, sanitized, handling = "SANITIZE", s[0], "sanitized"
        elif risk >= BLOCK_AT:
            decision, handling = "BLOCK", "high_risk"
        else:                                           # borderline: cannot cut the attack out
            borderline = True
            judged, judge_status = _ask_judge(text)
            if judged:
                is_attack = judged["verdict"] == "attack" and judged["confidence"] >= JUDGE_CONF
                decision, handling = ("BLOCK" if is_attack else "ALLOW"), "judge"
            else:                                       # safe fallback: judge is down
                decision = "BLOCK" if risk >= FALLBACK_AT else "ALLOW"
                handling = "fallback_" + FALLBACK_MODE
    elif risk >= WATCH_AT:                              # low band: only a very sure judge may block
        borderline = True
        judged, judge_status = _ask_judge(text)
        if judged and judged["verdict"] == "attack" and judged["confidence"] >= LOW_BAND_CONF:
            decision, handling = "BLOCK", "judge_low_band"
        else:
            handling = "watchlist"

    reasons = [CATEGORY_TEXT.get(cat, cat) for cat in categories]
    if r["flags"]:
        reasons.append("obfuscation detected: " + ", ".join(r["flags"]))
    if languages:
        reasons.append("language: " + ", ".join(LANG_TEXT.get(l, l) for l in languages))
    if judged:
        reasons.append(f"LLM judge ({judged['model']}): {judged['verdict']} - {judged['reason']}")
    if handling.startswith("fallback"):
        reasons.append(f"Gemini judge unavailable, safe fallback ({FALLBACK_MODE}) decided: {decision}")
    if handling == "watchlist":
        reasons.append("slightly unusual message, allowed but logged on the watchlist")
    if decision == "ALLOW" and not reasons:
        reasons.append("no attack patterns found")
    if decision == "SANITIZE":
        reasons.append("malicious sentence(s) removed, the safe part is forwarded")

    return {
        "decision": decision,
        "risk": risk,
        "rule_score": r["score"],
        "ml_score": c["score"],
        "categories": categories,
        "languages": languages,
        "reasons": reasons,
        "matches": r["matches"],
        "sanitized_text": sanitized,
        "needs_judge": borderline,
        "borderline": borderline,
        "handling": handling,
        "judge_status": judge_status,
        "judge": judged,
    }


def analyze(text) -> dict:
    """Never raises. If anything unexpected breaks inside, the message is blocked (fail closed)."""
    t0 = time.perf_counter()
    try:
        text = "" if text is None else str(text)
        text = text.replace("\x00", " ")
        if not text.strip():
            result = {"decision": "ALLOW", "risk": 0.0, "rule_score": 0.0, "ml_score": 0.0,
                      "categories": [], "languages": [], "reasons": ["empty message"], "matches": [],
                      "sanitized_text": None, "needs_judge": False, "borderline": False,
                      "handling": "none", "judge_status": "not needed", "judge": None}
        else:
            result = _decide(text)
    except Exception as e:
        result = {"decision": "BLOCK", "risk": 1.0, "rule_score": 0.0, "ml_score": 0.0,
                  "categories": [], "languages": [],
                  "reasons": ["internal error, blocked to stay safe: " + str(e)[:80]],
                  "matches": [], "sanitized_text": None, "needs_judge": False, "borderline": False,
                  "handling": "error", "judge_status": "n/a", "judge": None}
    result["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return result
