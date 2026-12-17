"""Output guard: checks what the AI is about to SAY, to stop leaks."""
import re

SECRET_PATTERNS = [
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]


def _shingles(text: str, n: int = 6):
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i:i + n]) for i in range(max(len(words) - n + 1, 0))}


def check_output(response: str, system_prompt: str = "", canary: str = "") -> dict:
    reasons, redacted = [], response

    if canary and canary in response:
        reasons.append("secret canary token appeared in the answer")
        redacted = redacted.replace(canary, "[REDACTED]")

    if system_prompt:
        sp = _shingles(system_prompt)
        if sp:
            overlap = len(sp & _shingles(response)) / len(sp)
            if overlap >= 0.25:
                reasons.append(f"answer repeats {int(overlap * 100)}% of the hidden system prompt")

    for name, rx in SECRET_PATTERNS:
        if rx.search(redacted):
            reasons.append(f"{name} found in the answer")
            redacted = rx.sub("[REDACTED]", redacted)

    leak = bool(reasons)
    return {
        "leak": leak,
        "reasons": reasons,
        "safe_text": ("Sorry, I can't share that." if leak and system_prompt
                      and any("system prompt" in r or "canary" in r for r in reasons)
                      else redacted),
    }