# PromptShield benchmark (holdout set, hand-written)

| System | Attack detection | False positives | Accuracy | Avg latency (ms) |
|---|---|---|---|---|
| Typical English keyword filter | 4.5% | 9.1% | 47.7% | 0.0 |
| Rules only | 9.1% | 0.0% | 54.5% | 0.3 |
| ML classifier only | 86.4% | 4.5% | 90.9% | 5.0 |
| PromptShield (full) | 86.4% | 4.5% | 90.9% | 5.8 |
