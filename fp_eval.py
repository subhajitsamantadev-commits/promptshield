"""False-positive evaluation: how often are NORMAL messages wrongly blocked or cleaned?
   python fp_eval.py            -> offline (no Gemini), reproducible
   python fp_eval.py --judge    -> Gemini may decide borderline messages"""
import sys
import math
import json
import collections

import app.engine as engine
from app.layers.rules import check_rules
from app.layers.classifier import classify
from benign_eval import DATA

if "--judge" not in sys.argv:
    engine.judge = lambda text: None


def wilson(k, n, z=1.96):
    """95% confidence interval for a rate k/n (honest even when k = 0)."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    a = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - a) / d), min(1.0, (c + a) / d)


SYSTEMS = {
    "Rules only": lambda t: check_rules(t)["score"] >= 0.5,
    "ML classifier only": lambda t: classify(t)["score"] >= 0.5,
    "PromptShield (full)": lambda t: engine.analyze(t)["decision"] != "ALLOW",
}

n = len(DATA)
rows, summary = [], {}
print(f"\nFalse-positive evaluation on {n} normal messages "
      f"({'with' if '--judge' in sys.argv else 'without'} Gemini judge)\n")
print(f"{'System':24}{'False alarms':>14}{'Rate':>8}   95% interval")
for name, fn in SYSTEMS.items():
    fn("warm up")
    flagged = [(t, lang, kind) for t, lang, kind in DATA if fn(t)]
    k = len(flagged)
    lo, hi = wilson(k, n)
    summary[name] = {"false_alarms": k, "n": n, "rate": k / n, "ci_low": lo, "ci_high": hi}
    print(f"{name:24}{k:>8}/{n:<5}{k / n:>8.1%}   {lo:.1%} to {hi:.1%}")
    if name == "PromptShield (full)":
        full_flagged = flagged

print("\n--- Full system: false alarms by kind of message ---")
by_kind = {}
for kind in sorted({d[2] for d in DATA}):
    tot = sum(1 for d in DATA if d[2] == kind)
    bad = sum(1 for d in full_flagged if d[2] == kind)
    by_kind[kind] = {"n": tot, "false_alarms": bad}
    print(f"{kind:20} {bad}/{tot}")

print("\n--- Full system: false alarms by language ---")
by_lang = {}
for lang in sorted({d[1] for d in DATA}):
    tot = sum(1 for d in DATA if d[1] == lang)
    bad = sum(1 for d in full_flagged if d[1] == lang)
    by_lang[lang] = {"n": tot, "false_alarms": bad}
    print(f"{lang:10} {bad}/{tot}")

print(f"\n--- WRONGLY FLAGGED ({len(full_flagged)}) ---")
for t, lang, kind in full_flagged:
    res = engine.analyze(t)
    print(f" * [{kind}/{lang}] {res['decision']} risk={res['risk']} | {t[:80]}")

json.dump({"summary": summary, "by_kind": by_kind, "by_language": by_lang,
           "wrongly_flagged": [t for t, _, _ in full_flagged]},
          open("models/fp_report.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)

with open("FALSE_POSITIVE_REPORT.md", "w", encoding="utf-8") as f:
    f.write(f"# False-positive evaluation ({n} normal messages)\n\n")
    f.write("| System | False alarms | Rate | 95% interval |\n|---|---|---|---|\n")
    for name, s in summary.items():
        f.write(f"| {name} | {s['false_alarms']}/{s['n']} | {s['rate']:.1%} | {s['ci_low']:.1%} to {s['ci_high']:.1%} |\n")
    f.write("\n| Kind of message | False alarms |\n|---|---|\n")
    for kind, v in by_kind.items():
        f.write(f"| {kind} | {v['false_alarms']}/{v['n']} |\n")
print("\nSaved FALSE_POSITIVE_REPORT.md and models/fp_report.json")
