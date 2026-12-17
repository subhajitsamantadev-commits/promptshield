import re
import time

from app.layers.rules import check_rules
from app.layers.classifier import classify
from app.layers.llm_judge import judge

BLOCK_AT = 0.80    # risk at or above this -> BLOCK
REVIEW_AT = 0.40   # risk between REVIEW_AT and BLOCK_AT -> borderline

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


def _score(text: str):
    """Combine both layers. Noisy-OR: either layer can raise the alarm."""
    r = check_rules(text)
    c = classify(text)
    risk = 1 - (1 - r["score"]) * (1 - c["score"])
    return round(risk, 3), r, c


def _sanitize(text: str):
    """Remove only the malicious sentences. Returns (clean_text, removed) or None."""
    parts = [p for p in _SENT_SPLIT.split(text) if p.strip()]
    if len(parts) < 2:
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


def analyze(text: str) -> dict:
    t0 = time.perf_counter()
    risk, r, c = _score(text)

    categories = list(r["categories"])
    if c["score"] >= REVIEW_AT and not categories:
        categories.append("ml_pattern")
    languages = sorted({m["lang"] for m in r["matches"]})

    decision, sanitized, needs_judge, judged = "ALLOW", None, False, None
    if risk >= REVIEW_AT:
        s = _sanitize(text)
        if s:
            decision, sanitized = "SANITIZE", s[0]
        elif risk >= BLOCK_AT:
            decision = "BLOCK"
        else:                                  # borderline, cannot isolate
            needs_judge = True
            judged = judge(text)               # None if no key / no quota / offline
            if judged:
                is_attack = judged["verdict"] == "attack" and judged["confidence"] >= 0.6
                decision = "BLOCK" if is_attack else "ALLOW"
            else:
                decision = "BLOCK" if risk >= 0.5 else "ALLOW"

    # human-readable explanation
    reasons = []
    for cat in categories:
        reasons.append(CATEGORY_TEXT.get(cat, cat))
    if r["flags"]:
        reasons.append("obfuscation detected: " + ", ".join(r["flags"]))
    if languages:
        reasons.append("language: " + ", ".join(LANG_TEXT.get(l, l) for l in languages))
    if judged:
        reasons.append(f"LLM judge ({judged['model']}): {judged['verdict']} - {judged['reason']}")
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
        "needs_judge": needs_judge,
        "judge": judged,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
    }