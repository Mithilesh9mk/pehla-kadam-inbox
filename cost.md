# Cost per 1,000 messages

**In one line:** the program costs $0 in fees and a fraction of a cent in computer time; the real cost
is about $5.67 of a person's time to check unsure rows.

| # | Cost line | Per 1,000 messages | Formula and assumptions |
|---|---|---|---|
| 1 | API fees actually incurred | **$0.00** | The program has made no paid API call. The one key test during setup stopped before sending, because no key was set. |
| 2 | Computer time (measured) | **$0.00005** | (startup 2.58 s + 1,000 x 0.88 ms) = 3.5 s, / 3600 x $0.05 per hour. $0 on your own laptop or free Colab. |
| 3 | Human review (assumed) | **$5.67** | 200 flagged rows (20%) x 30 s, plus 80 spot checks x 10 s = 1.89 hours x $3.00. |
| 4 | All-LLM instead (estimate, not run) | **$0.034** (about $0.044 with the 1.3x token factor) | Model `claude-haiku-5-5`, one call per message. Input (1148 prompt chars + 43 message chars) / 4 = 298 tokens at $0.10 per million; output 8 tokens at $0.50 per million. Prices checked 2026-12-08: https://platform.claude.com/docs/en/about-claude/pricing |

## Full rerun compared with append

| Measured on this computer | Messages processed | Seconds |
|---|---|---|
| First run | 200 | 2.68 |
| Append run (50 new, 200 already done) | 50 | 2.61 |
| Append run with nothing new | 0 | 2.58 |
| Full rerun (`--full`) | 250 | 2.68 |

- Computer time barely differs, because most of it is Python starting up.
- Where it matters is anything paid per message. With 50 new messages and 200 saved, append mode
  processes 50 instead of 250 (**80% less**). With 1,000 saved it is 50 instead of 1,050 (**95% less**),
  and a person only checks the new rows.
- Identical texts are labelled once: the 200 sample messages are only 40 different texts.

## What the numbers do not cover

- The review share comes from one 50-message test that was written for this project, not from live traffic.
  7 of its 13 mistakes were **not** flagged, which is why spot checks are counted.
- The AI coding assistant used to build the program is not a running cost and is left out.
- Prices and wages change. Edit the assumptions in `src/cost.py` and run it again.
