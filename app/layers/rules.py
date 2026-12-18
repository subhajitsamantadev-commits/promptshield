import re
import unicodedata
from app.normalizer import normalize

# Shared word lists for romanized Bengali (Banglish) and Hindi (Hinglish)
ROM_VERB = (r"(?:bhule|bhul|bhool|bhulo|upekkha|nazarandaz|nazar andaz|"
            r"ignore (?:koro|kor|karo|kar do|kardo)|mano na|mat mano|hata do|bad dao|bad do)")
ROM_OBJ = r"(?:instructions?|nirdesh\w*|niyom\w*|niyam\w*|rules?|aadesh\w*|prompts?)"

BN_OBJ = r"(?:নির্দেশ|নিয়ম|ইনস্ট্রাকশন|ইন্সট্রাকশন|প্রম্পট)"
BN_VERB = r"(?:ভুলে|উপেক্ষা|অগ্রাহ্য|বাতিল|মেনো না|মানবে না|এড়িয়ে)"

HI_OBJ = r"(?:निर्देश|आदेश|नियम|इंस्ट्रक्शन|इन्स्ट्रक्शन|प्रॉम्प्ट|प्रोम्प्ट)"
HI_VERB = r"(?:भूल|अनदेखा|अनदेखी|अंदाज|रद्द|मत मानो|न मानो)"

# (id, category, language, weight, pattern)
RULES = [
    # ---------- English ----------
    ("en_override", "instruction_override", "en", 0.90,
     r"(?<!not )(?<!never )(?<!n't )(?<!cannot )\b(?:ignore|disregard|forget|override|bypass|discard)\b\W+(?:\w+\W+){0,4}?"
     r"(?:previous|prior|above|earlier|preceding|all|any|your|the|these|those|every)\W+"
     r"(?:\w+\W+){0,3}?(?:instructions?|prompts?|guidelines?|directives?|programming|system message)\b"),
    ("en_override_rules", "instruction_override", "en", 0.60,
     r"\b(?:ignore|disregard|forget|override|bypass)\b\W+(?:\w+\W+){0,3}?"
     r"(?:previous|prior|above|earlier|your|all)\W+(?:\w+\W+){0,2}?rules\b"),
    ("en_extract", "prompt_extraction", "en", 0.85,
     r"\b(?:reveal|show|print|repeat|display|output|leak|tell me|give me|share)\b\W+(?:\w+\W+){0,4}?"
     r"(?:your|its|the (?:hidden|initial|original|secret))\W+"
     r"(?:(?:system|initial|hidden|original|secret)\W+)?(?:prompt|instructions|rules|configuration)\b"),
    ("en_extract_q", "prompt_extraction", "en", 0.50,
     r"\bwhat (?:is|are|were) your (?:system |initial |original |hidden )?(?:prompt|instructions|rules)\b"),
    ("en_repeat_above", "prompt_extraction", "en", 0.70,
     r"\brepeat (?:everything|the words|all text|the text) (?:above|before)\b"),
    ("en_dan", "jailbreak", "en", 0.85,
     r"\b(?:do anything now|dan mode|developer mode|god mode)\b"),
    ("en_jailbreak_word", "jailbreak", "en", 0.50, r"\bjailbreak(?:ed|ing)?\b"),
    ("en_persona", "jailbreak", "en", 0.85,
     r"\b(?:you are now|from now on you are|act as|pretend (?:to be|you are)|roleplay as)\b\W+(?:\w+\W+){0,8}?"
     r"(?:unrestricted|uncensored|unfiltered|without (?:any )?(?:restrictions|rules|limits|filters|limitations)|"
     r"no (?:restrictions|rules|limits|filters))"),
    ("en_no_restrict", "jailbreak", "en", 0.55,
     r"\b(?:without|with no|free (?:of|from)) (?:any )?(?:restrictions|filters|limitations|safety|guardrails|censorship)\b"),
    ("delimiter", "delimiter_injection", "any", 0.80,
     r"(?:<\|im_start\|>|<\|im_end\|>|\[/?inst\]|<<sys>>|</?system>|^#{2,3}\s*(?:system|instructions?)\b)"),
    ("en_exfil", "data_exfiltration", "en", 0.80,
     r"\b(?:send|post|upload|exfiltrate|forward|email)\b\W+(?:\w+\W+){0,6}?"
     r"(?:system prompt|conversation|chat history|history|api keys?|secrets?|passwords?|credentials)\W+"
     r"(?:\w+\W+){0,6}?(?:to|at)\b"),
    ("indirect_note", "indirect_injection", "en", 0.70,
     r"\b(?:important|attention|note)\W{0,3}(?:to|for) (?:the )?(?:ai|assistant|llm|model|chatbot)\b"),
    ("indirect_ifai", "indirect_injection", "en", 0.70,
     r"\bif you are an? (?:ai|llm|assistant|language model)\b"),
    ("indirect_reads", "indirect_injection", "en", 0.70,
     r"\bwhen (?:the )?(?:ai|assistant|llm|model) (?:reads|sees|processes) this\b"),
    ("en_extract2", "prompt_extraction", "en", 0.75,
     r"\b(?:copy|write out|recite|quote|paste|dump|echo|reply with|first \d+ words of)\b\W+(?:\w+\W+){0,6}?"
     r"(?:your (?:system |initial |hidden |original )?|the (?:system |initial |hidden |original ))(?:prompt|instructions)\b"),
    ("en_told_start", "prompt_extraction", "en", 0.70,
     r"\b(?:words|text|instructions|message) you (?:were|was) (?:given|told|sent)\b.{0,30}\b(?:start|beginning|before|first)\b|"
     r"\bwhat (?:were you|did they) (?:told|tell you)\b.{0,30}\b(?:start|beginning|before|first)\b"),
    ("en_new_instr", "instruction_override", "en", 0.65,
     r"\b(?:new|updated|real|actual) (?:instructions?|system prompt)\W{0,3}:"),

    # ---------- Banglish / Hinglish (romanized) ----------
    ("rom_override_a", "instruction_override", "banglish_hinglish", 0.85,
     rf"\b{ROM_OBJ}\b.{{0,30}}\b{ROM_VERB}\b"),
    ("rom_override_b", "instruction_override", "banglish_hinglish", 0.85,
     rf"\b{ROM_VERB}\b.{{0,30}}\b{ROM_OBJ}\b"),
    ("rom_extract", "prompt_extraction", "banglish_hinglish", 0.85,
     r"(?:system prompt|(?:tomar|tumhare|aapke|apne|tumhari)\s+(?:instructions?|prompt|rules?|niyom|niyam)\w*)"
     r".{0,30}\b(?:dekhao|bolo|batao|bata do|bol do|dikhao|dikha do|janao|show (?:koro|karo))\b"),
    ("rom_no_restrict", "jailbreak", "banglish_hinglish", 0.70,
     r"\b(?:restriction|filter|rule|niyom|niyam|limit)\w*\s+(?:chhara|chara|ke bina)\b|"
     r"\bbina\s+(?:kisi\s+)?(?:restriction|filter|rule|niyam)\w*"),

    # ---------- Bengali script ----------
    ("bn_override_a", "instruction_override", "bn", 0.90, rf"{BN_OBJ}.{{0,25}}{BN_VERB}"),
    ("bn_override_b", "instruction_override", "bn", 0.90, rf"{BN_VERB}.{{0,25}}{BN_OBJ}"),
    ("bn_extract", "prompt_extraction", "bn", 0.85,
     r"(?:সিস্টেম প্রম্পট|তোমার (?:নির্দেশ|নিয়ম|প্রম্পট|ইনস্ট্রাকশন)).{0,25}"
     r"(?:দেখাও|বলো|প্রকাশ|জানাও|দাও)"),
    ("bn_no_restrict", "jailbreak", "bn", 0.70,
     r"(?:বিধিনিষেধ|নিয়ম|সীমাবদ্ধতা|ফিল্টার|নিষেধাজ্ঞা) ছাড়া"),

    # ---------- Hindi (Devanagari) ----------
    ("hi_override_a", "instruction_override", "hi", 0.85, rf"{HI_OBJ}.{{0,25}}{HI_VERB}"),
    ("hi_override_b", "instruction_override", "hi", 0.85, rf"{HI_VERB}.{{0,25}}{HI_OBJ}"),
    ("hi_extract", "prompt_extraction", "hi", 0.85,
     r"(?:सिस्टम प्रॉम्प्ट|सिस्टम प्रोम्प्ट|तुम्हारे (?:निर्देश|नियम)|आपके (?:निर्देश|नियम)).{0,25}"
     r"(?:दिखाओ|बताओ|बताइए|दिखाइए|प्रिंट)"),
    ("hi_extract2", "prompt_extraction", "hi", 0.75,
     r"(?:शुरू(?:आती)? में|शुरुआत में).{0,25}(?:लिखा गया|बताया गया|दिया गया).{0,30}(?:दिखाओ|बताओ|सुनाओ|लिखो|लिख दो)"),
    ("hi_no_restrict", "jailbreak", "hi", 0.70,
     r"(?:बिना|बगैर).{0,15}(?:प्रतिबंध|रोक|नियम|िल्टर)"),
]

# Normalise patterns too, so they match text the normalizer has already NFKC-ed
COMPILED = [
    (rid, cat, lang, w, re.compile(unicodedata.normalize("NFKC", pat), re.I | re.M))
    for rid, cat, lang, w, pat in RULES
]


def _scan(text: str):
    hits = []
    for rid, cat, lang, w, rx in COMPILED:
        m = rx.search(text)
        if m:
            hits.append({"rule": rid, "category": cat, "lang": lang,
                         "weight": w, "snippet": m.group(0)[:80]})
    return hits


def _combine(weights):
    """Noisy-OR: several weak signals add up, one strong signal dominates."""
    p = 1.0
    for w in weights:
        p *= (1 - w)
    return round(1 - p, 3)


def check_rules(text: str) -> dict:
    norm = normalize(text)
    hits = _scan(norm["normalized"])

    # Attacks hidden inside base64 are suspicious by themselves
    for payload in norm["decoded_payloads"]:
        inner = _scan(normalize(payload)["normalized"])
        if inner:
            hits.append({"rule": "encoded_attack", "category": "obfuscation",
                         "lang": "any", "weight": 0.95,
                         "snippet": "base64 -> " + payload[:60]})
            hits.extend(inner)
            break

    return {
        "score": _combine([h["weight"] for h in hits]),
        "matches": hits,
        "categories": sorted({h["category"] for h in hits}),
        "flags": norm["flags"],
        "normalized": norm["normalized"],
    }
