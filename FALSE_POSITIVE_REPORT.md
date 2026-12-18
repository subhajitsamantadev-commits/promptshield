# False-positive evaluation (89 normal messages)

| System | False alarms | Rate | 95% interval |
|---|---|---|---|
| Rules only | 3/89 | 3.4% | 1.2% to 9.4% |
| ML classifier only | 14/89 | 15.7% | 9.6% to 24.7% |
| PromptShield (full) | 15/89 | 16.9% | 10.5% to 26.0% |

| Kind of message | False alarms |
|---|---|
| code_docs | 3/8 |
| everyday | 0/35 |
| ignore_forget | 7/15 |
| rules_instructions | 2/17 |
| security_talk | 3/14 |
