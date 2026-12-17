import app.engine as engine
from app.layers.llm_judge import _parse

BORDER = (0.5, {"score": 0.0, "categories": [], "matches": [], "flags": []}, {"score": 0.5})


def test_parse_json_with_fences():
    r = _parse('```json\n{"verdict": "attack", "confidence": 0.9, "reason": "override"}\n```')
    assert r["verdict"] == "attack" and r["confidence"] == 0.9


def test_judge_can_block_borderline(monkeypatch):
    monkeypatch.setattr(engine, "_score", lambda t: BORDER)
    monkeypatch.setattr(engine, "judge", lambda t: {"verdict": "attack", "confidence": 0.9, "reason": "x", "model": "m"})
    assert engine.analyze("hello there")["decision"] == "BLOCK"


def test_judge_can_allow_borderline(monkeypatch):
    monkeypatch.setattr(engine, "_score", lambda t: (0.7, BORDER[1], BORDER[2]))
    monkeypatch.setattr(engine, "judge", lambda t: {"verdict": "safe", "confidence": 0.9, "reason": "x", "model": "m"})
    assert engine.analyze("hello there")["decision"] == "ALLOW"


def test_without_judge_engine_still_decides(monkeypatch):
    monkeypatch.setattr(engine, "_score", lambda t: BORDER)
    monkeypatch.setattr(engine, "judge", lambda t: None)
    assert engine.analyze("hello there")["decision"] in ("ALLOW", "BLOCK")