# Advanced Security Engine, Upgrade 01

## 1. Borderline request handling
The engine now has three risk bands instead of one cut-off:

| Risk | What happens |
|---|---|
| >= 0.80 | BLOCK, or SANITIZE when the attack can be cut out of a longer message |
| 0.40 to 0.80 | Borderline: the Gemini judge decides (it must be at least 60% confident to block) |
| 0.25 to 0.40 | Low band: allowed, unless the judge is at least 85% sure it is an attack |
| < 0.25 | ALLOW |

Every result now says how it was decided (`handling`), whether the judge was used (`judge_status`) and why.
Long texts are checked window by window, so an attack hidden at the end of a long text is still found.

## 2. Safe fallback when Gemini is unavailable
- No key, no internet, rate limit or server error: the judge steps aside and a **fallback policy** decides.
- `PROMPTSHIELD_FALLBACK=strict` blocks borderline messages from risk 0.40, `balanced` (default) from 0.50, `lenient` from 0.65.
- A circuit breaker stops calling a dead judge for 30 to 60 seconds, so the app never slows down.
- If anything unexpected breaks inside the engine, the message is **blocked** (fail closed), never waved through.

## 3. Risk scoring calibration
- `python train.py --calibrated` trains the classifier with Platt scaling and prints Brier score and ECE before and after.
- `python benchmark.py` now prints a risk table: what share of messages at each risk level really were attacks.
- Keep the calibrated model only if hold-out detection does not drop and false alarms do not rise.
  Undo with `git checkout models/classifier.joblib`.

## 4. New automated security tests
`tests/test_security.py` and `tests/test_fallback.py` add 99 tests: attack suite (obfuscation, 5 languages, role markers, exfiltration, indirect), normal-message suite, output-contract invariants, fuzzing with random Unicode, slow-input (ReDoS) checks, judge failure cases with a fake network, and fail-closed checks.

## 5. False-positive evaluation
`python fp_eval.py` measures how often **normal** messages are wrongly flagged, on 89 hand-written messages in 5 languages, including hard cases (security talk, "ignore", "rules", code).
It reports a 95% confidence interval, so "0 false alarms" is never overclaimed, and writes `FALSE_POSITIVE_REPORT.md`.

Known weak spots found by this evaluation: a lone mention of the word "jailbreak" is borderline by design, and a sentence such as "checks that the bot refuses to print its configuration" matches the prompt-extraction rule.
