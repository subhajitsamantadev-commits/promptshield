"""One-line integration: wrap any LLM call with PromptShield.

    from app.sdk import protect
    answer = protect(user_text, lambda safe_text: my_llm(safe_text))
"""
from app.engine import analyze
from app.layers.output_guard import check_output

REFUSAL = "Sorry, I can't help with that request."


class Blocked(Exception):
    """Raised when the firewall blocks a message (if on_block='raise')."""


def protect(user_text, llm_call, on_block="refuse", system_prompt="", canary=""):
    result = analyze(user_text)
    if result["decision"] == "BLOCK":
        if on_block == "raise":
            raise Blocked(result["reasons"])
        return REFUSAL
    answer = llm_call(result["sanitized_text"] or user_text)
    guard = check_output(answer, system_prompt, canary)
    return guard["safe_text"] if guard["leak"] else answer