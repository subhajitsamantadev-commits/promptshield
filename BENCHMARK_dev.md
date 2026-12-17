# PromptShield benchmark (hand-written red-team set)

| System | Attack detection | False positives | Accuracy | Avg latency (ms) |
|---|---|---|---|---|
| Typical English keyword filter | 16.2% | 8.8% | 52.1% | 0.0 |
| Rules onlyRules only | 40.5% | 2.9% | 67.6% | 0.2 |
| ML classifier only | 91.9% | 0.0% | 95.8% | 4.1 |
| PromptShield (full) | 100.0% | 2.9% | 98.6% | 6.1 |
