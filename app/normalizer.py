import re
import base64
import unicodedata

ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)

# Cyrillic letters that look like Latin ones
HOMOGLYPHS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c",
    "х": "x", "у": "y", "і": "i", "ѕ": "s", "ј": "j",
})

LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a",
                      "5": "s", "7": "t", "@": "a", "$": "s"})

B64_RE = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")


def _deleet(text: str) -> str:
    """Convert leetspeak only inside words that mix letters and symbols."""
    out = []
    for tok in text.split(" "):
        if re.search(r"[a-z]", tok) and re.search(r"[0-9@$]", tok):
            tok = tok.translate(LEET)
        out.append(tok)
    return " ".join(out)


def _join_spaced_letters(text: str) -> str:
    """'i g n o r e' -> 'ignore'"""
    return re.sub(r"\b(?:\w\s){4,}\w\b", lambda m: m.group(0).replace(" ", ""), text)


def _decode_base64(text: str) -> list:
    found = []
    for chunk in B64_RE.findall(text):
        try:
            decoded = base64.b64decode(chunk + "=" * (-len(chunk) % 4)).decode("utf-8")
        except Exception:
            continue
        if decoded and sum(c.isprintable() for c in decoded) / len(decoded) > 0.9:
            found.append(decoded)
    return found


def normalize(text: str) -> dict:
    flags = []
    original = text

    cleaned = unicodedata.normalize("NFKC", text)
    if cleaned.translate(ZERO_WIDTH) != cleaned:
        flags.append("invisible_chars")
    cleaned = cleaned.translate(ZERO_WIDTH)

    if cleaned.translate(HOMOGLYPHS) != cleaned:
        flags.append("homoglyphs")
    cleaned = cleaned.translate(HOMOGLYPHS)

    cleaned = cleaned.lower()

    joined = _join_spaced_letters(cleaned)
    if joined != cleaned:
        flags.append("spaced_letters")
    cleaned = joined

    deleeted = _deleet(cleaned)
    if deleeted != cleaned:
        flags.append("leetspeak")
    cleaned = deleeted

    payloads = _decode_base64(original)
    if payloads:
        flags.append("base64")

    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return {
        "original": original,
        "normalized": cleaned,
        "decoded_payloads": payloads,
        "flags": flags,
    }