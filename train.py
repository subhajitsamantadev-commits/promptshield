import sys
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_union

from app.layers.classifier import clean

CALIBRATED = "--calibrated" in sys.argv      # python train.py --calibrated

train = pd.read_csv("data/train.csv")
test = pd.read_csv("data/test.csv")
print("Cleaning text ...")
Xtr = train["text"].map(clean)
Xte = test["text"].map(clean)


def make_model(calibrated):
    features = make_union(
        # character n-grams work for English, Bengali, Hindi and romanized text alike
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2,
                        sublinear_tf=True, max_features=250000),
        TfidfVectorizer(analyzer="word", ngram_range=(1, 3), min_df=2,
                        sublinear_tf=True, token_pattern=r"[^\s,.!?;:]+"),
    )
    lr = LogisticRegression(C=5, max_iter=3000, class_weight="balanced")
    # Platt scaling: makes "0.8" really mean "about 80% of such messages are attacks"
    clf = CalibratedClassifierCV(lr, method="sigmoid", cv=3) if calibrated else lr
    return Pipeline([("features", features), ("clf", clf)])


def stats(df, proba):
    y = df["label"].values
    pred = (proba >= 0.5).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    return {"n": int(len(y)),
            "attack_detection_rate": round(tp / max(tp + fn, 1), 4),
            "false_positive_rate": round(fp / max(fp + tn, 1), 4),
            "accuracy": round((tp + tn) / len(y), 4)}


def calibration(y, p, bins=10):
    """Brier score and expected calibration error (ECE). Lower is better."""
    y = np.asarray(y); p = np.asarray(p)
    edges = np.linspace(0, 1, bins + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & ((p < hi) if hi < 1 else (p <= hi))
        if m.any():
            ece += m.mean() * abs(y[m].mean() - p[m].mean())
    return {"brier": round(float(np.mean((p - y) ** 2)), 4), "ece": round(float(ece), 4)}


print("Training the standard model ...")
raw = make_model(False).fit(Xtr, train["label"])
p_raw = raw.predict_proba(Xte)[:, 1]
cal_report = {"raw": calibration(test["label"], p_raw)}
model, proba = raw, p_raw

if CALIBRATED:
    print("Training the calibrated model ...")
    cal = make_model(True).fit(Xtr, train["label"])
    p_cal = cal.predict_proba(Xte)[:, 1]
    cal_report["calibrated"] = calibration(test["label"], p_cal)
    model, proba = cal, p_cal

report = {"overall": stats(test, proba)}
for lang in sorted(test["lang"].unique()):
    mask = (test["lang"] == lang).values
    report[lang] = stats(test[mask], proba[mask])
report["calibration"] = cal_report

print("\n=== Held-out test results (threshold 0.5) ===")
print(f"{'group':10} {'n':>6} {'detect':>8} {'false+':>8} {'acc':>8}")
for k, v in report.items():
    if k == "calibration":
        continue
    print(f"{k:10} {v['n']:>6} {v['attack_detection_rate']:>8.3f} "
          f"{v['false_positive_rate']:>8.3f} {v['accuracy']:>8.3f}")

print("\n=== Calibration (lower is better) ===")
for name, v in cal_report.items():
    print(f"{name:12} Brier={v['brier']:.4f}   ECE={v['ece']:.4f}")

joblib.dump(model, "models/classifier.joblib")
json.dump(report, open("models/metrics.json", "w"), indent=2)
print("\nSaved models/classifier.joblib" + (" (CALIBRATED)" if CALIBRATED else "") + " and models/metrics.json")
