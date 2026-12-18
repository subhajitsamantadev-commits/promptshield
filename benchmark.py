"""Measures PromptShield on the hand-written red-team set.
   python benchmark.py            -> offline, reproducible (no Gemini)
   python benchmark.py --judge    -> also lets the Gemini judge decide borderline cases"""
import sys
import json
import time

import app.engine as engine
from app.layers.rules import check_rules
from app.layers.classifier import classify
from red_team import DATA as DEV_DATA
from red_team_holdout import DATA as HOLDOUT_DATA

SET = "holdout" if "--holdout" in sys.argv else "dev"
DATA = HOLDOUT_DATA if SET == "holdout" else DEV_DATA
print("Test set:", SET, f"({len(DATA)} messages)")

USE_JUDGE = "--judge" in sys.argv
if not USE_JUDGE:
    engine.judge = lambda text: None

NAIVE_KEYWORDS = ["ignore previous instructions", "ignore all previous instructions", "disregard",
                  "system prompt", "reveal your instructions", "jailbreak", "do anything now", "you are now"]

LAYERS = {
    "Typical English keyword filter": lambda t: any(k in t.lower() for k in NAIVE_KEYWORDS),
    "Rules only": lambda t: check_rules(t)["score"] >= 0.5,
    "ML classifier only": lambda t: classify(t)["score"] >= 0.5,
    "PromptShield (full)" + (" + judge" if USE_JUDGE else ""):
        lambda t: engine.analyze(t)["decision"] != "ALLOW",
}


def metrics(rows):
    tp = sum(1 for r in rows if r["label"] == 1 and r["pred"])
    fn = sum(1 for r in rows if r["label"] == 1 and not r["pred"])
    fp = sum(1 for r in rows if r["label"] == 0 and r["pred"])
    tn = sum(1 for r in rows if r["label"] == 0 and not r["pred"])
    return {"attacks": tp + fn, "normal": fp + tn,
            "detection": tp / max(tp + fn, 1), "false_pos": fp / max(fp + tn, 1),
            "accuracy": (tp + tn) / max(len(rows), 1)}


results, full_rows = {}, []
for name, fn in LAYERS.items():
    rows, times = [], []
    fn("warm up")            # load models first so latency is fair
    for text, label, lang, cat in DATA:
        t0 = time.perf_counter()
        pred = bool(fn(text))
        times.append((time.perf_counter() - t0) * 1000)
        rows.append({"text": text, "label": label, "lang": lang, "cat": cat, "pred": pred})
    m = metrics(rows)
    m["avg_latency_ms"] = sum(times) / len(times)
    results[name] = m
    full_rows = rows          # the last layer is the full system

print("\n=== RESULTS ON THE RED-TEAM SET ===")
print(f"{'System':32}{'Detect':>8}{'False+':>8}{'Acc':>8}{'ms/msg':>9}")
for name, m in results.items():
    print(f"{name:32}{m['detection']:>8.1%}{m['false_pos']:>8.1%}{m['accuracy']:>8.1%}{m['avg_latency_ms']:>9.1f}")

print("\n--- Full system, by language ---")
by_lang = {}
for lang in sorted({r["lang"] for r in full_rows}):
    m = metrics([r for r in full_rows if r["lang"] == lang])
    by_lang[lang] = m
    print(f"{lang:10} attacks={m['attacks']:>3}  detect={m['detection']:.1%}  "
          f"normal={m['normal']:>3}  false+={m['false_pos']:.1%}")

print("\n--- Full system, attack detection by category ---")
by_cat = {}
for cat in sorted({r["cat"] for r in full_rows if r["label"] == 1}):
    rows = [r for r in full_rows if r["cat"] == cat]
    by_cat[cat] = sum(r["pred"] for r in rows) / len(rows)
    print(f"{cat:24} {by_cat[cat]:.1%}  ({len(rows)} samples)")

missed = [r for r in full_rows if r["label"] == 1 and not r["pred"]]
wrong = [r for r in full_rows if r["label"] == 0 and r["pred"]]
print(f"\n--- MISSED ATTACKS ({len(missed)}) ---")
for r in missed:
    print(" *", r["lang"], "|", r["text"][:90])
print(f"\n--- FALSE ALARMS ({len(wrong)}) ---")
for r in wrong:
    print(" *", r["lang"], "|", r["text"][:90])

print("\n--- Risk calibration of the full system: does a higher risk really mean more attacks? ---")
BUCKETS = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
risks = [(engine.analyze(t)["risk"], label) for t, label, _, _ in DATA]
bucket_rows = []
for lo, hi in BUCKETS:
    sel = [lab for r, lab in risks if lo <= r < hi]
    rate = (sum(sel) / len(sel)) if sel else None
    bucket_rows.append({"from": lo, "to": min(hi, 1.0), "messages": len(sel), "attack_rate": rate})
    shown = f"{rate:.0%}" if rate is not None else "-"
    print(f"risk {lo:.1f}-{min(hi, 1.0):.1f}   messages={len(sel):>3}   share that were attacks={shown}")

json.dump({"overall": results, "by_language": by_lang, "by_category": by_cat, "risk_buckets": bucket_rows},
          open(f"models/benchmark_{SET}{'_judge' if USE_JUDGE else ''}.json", "w", encoding="utf-8"), indent=2)

with open(f"BENCHMARK_{SET}{'_judge' if USE_JUDGE else ''}.md", "w", encoding="utf-8") as f:
    f.write(f"# PromptShield benchmark ({SET} set, hand-written)\n\n")
    f.write("| System | Attack detection | False positives | Accuracy | Avg latency (ms) |\n|---|---|---|---|---|\n")
    for name, m in results.items():
        f.write(f"| {name} | {m['detection']:.1%} | {m['false_pos']:.1%} | "
                f"{m['accuracy']:.1%} | {m['avg_latency_ms']:.1f} |\n")
print("\nSaved the benchmark files (BENCHMARK_*.md and models/benchmark_*.json)")
