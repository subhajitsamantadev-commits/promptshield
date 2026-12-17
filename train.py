import json
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_union

from app.layers.classifier import clean

train = pd.read_csv("data/train.csv")
test = pd.read_csv("data/test.csv")
print("Cleaning text ...")
Xtr = train["text"].map(clean)
Xte = test["text"].map(clean)

features = make_union(
    # character n-grams work for English, Bengali, Hindi and romanized text alike
    TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2,
                    sublinear_tf=True, max_features=250000),
    TfidfVectorizer(analyzer="word", ngram_range=(1, 3), min_df=2,
                    sublinear_tf=True, token_pattern=r"[^\s,.!?;:]+"),
)
model = Pipeline([
    ("features", features),
    ("clf", LogisticRegression(C=5, max_iter=3000, class_weight="balanced")),
])
print("Training ...")
model.fit(Xtr, train["label"])


def stats(df, proba):
    y = df["label"].values
    pred = (proba >= 0.5).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    return {"n": int(len(y)),
            "attack_detection_rate": round(tp / max(tp + fn, 1), 4),
            "false_positive_rate": round(fp / max(fp + tn, 1), 4),
            "accuracy": round((tp + tn) / len(y), 4)}


proba = model.predict_proba(Xte)[:, 1]
report = {"overall": stats(test, proba)}
for lang in sorted(test["lang"].unique()):
    mask = (test["lang"] == lang).values
    report[lang] = stats(test[mask], proba[mask])

print("\n=== Held-out test results (threshold 0.5) ===")
print(f"{'group':10} {'n':>6} {'detect':>8} {'false+':>8} {'acc':>8}")
for k, v in report.items():
    print(f"{k:10} {v['n']:>6} {v['attack_detection_rate']:>8.3f} "
          f"{v['false_positive_rate']:>8.3f} {v['accuracy']:>8.3f}")

joblib.dump(model, "models/classifier.joblib")
json.dump(report, open("models/metrics.json", "w"), indent=2)
print("\nSaved models/classifier.joblib and models/metrics.json")