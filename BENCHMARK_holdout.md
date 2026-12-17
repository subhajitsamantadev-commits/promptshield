# PromptShield benchmark (hand-written red-team set)

| System | Attack detection | False positives | Accuracy | Avg latency (ms) |
|---|---|---|---|---|
| Rules only | 9.1% | 0.0% | 54.5% | 0.3 |
| ML classifier only | 86.4% | 4.5% | 90.9% | 4.6 |
| PromptShield (full) + judge | 86.4% | 0.0% | 93.2% | 727.6 |
