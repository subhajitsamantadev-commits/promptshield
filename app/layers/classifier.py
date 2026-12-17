import os
import sys
import subprocess
import joblib
from app.normalizer import normalize

MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "models", "classifier.joblib")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_model = None


def clean(text: str) -> str:
    return normalize(str(text))["normalized"]


def _try_load():
    try:
        return joblib.load(MODEL_PATH) if os.path.exists(MODEL_PATH) else None
    except Exception:
        return None


def _load():
    """Load the model. If the file is missing or built by another library version
    (common on a fresh server), retrain it once from data/train.csv."""
    global _model
    if _model is None:
        _model = _try_load()
    if _model is None and os.path.exists(os.path.join(ROOT, "data", "train.csv")):
        subprocess.run([sys.executable, "train.py"], cwd=ROOT, check=False)
        _model = _try_load()
    return _model


def classify(text: str) -> dict:
    """Returns the probability (0-1) that the text is an attack."""
    model = _load()
    if model is None:
        return {"score": 0.0, "available": False}
    norm = normalize(text)
    texts = [norm["normalized"]] + [normalize(p)["normalized"] for p in norm["decoded_payloads"]]
    probs = model.predict_proba(texts)[:, 1]
    return {"score": round(float(probs.max()), 3), "available": True}