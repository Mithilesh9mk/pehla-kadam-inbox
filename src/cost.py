"""Work out the running cost and write cost.md.

    python src/cost.py

Times the program on a throwaway copy, so your saved results are not touched.
No paid service is called. Change the ASSUMPTIONS to match your own numbers.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd

from classify import classify_text, similarity_model
from llm_fallback import MODEL, PROMPT
from normalize import INBOX, ROOT, normalize

# ASSUMPTIONS: edit these
MACHINE_USD_PER_HOUR = 0.05     # a small rented server; your laptop or free Colab is $0
REVIEWER_USD_PER_HOUR = 3.00    # a support agent, roughly Rs 250 an hour
REVIEW_SHARE = 0.20             # flagged "review": 10 of the 50 new test messages
SECONDS_PER_REVIEW = 30
SPOT_CHECK_SHARE = 0.10         # of unflagged rows, because some mistakes are not flagged
SECONDS_PER_SPOT_CHECK = 10

# All-LLM comparison (an estimate; nothing is sent)
INPUT_USD_PER_MTOK = 0.10       # Claude Haiku 5.5, prompts up to 100,000 tokens
OUTPUT_USD_PER_MTOK = 0.50
PRICE_CHECKED = "2026-12-08"
PRICE_PAGE = "https://platform.claude.com/docs/en/about-claude/pricing"
OUTPUT_TOKENS = 8               # one label, thinking switched off
TOKENIZER_FACTOR = 1.3          # newer models make about 30% more tokens than chars/4 suggests


def timed_runs() -> list[float]:
    """Seconds for: 200 from scratch, 50 appended, nothing new, all 250 again with --full."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        shutil.copytree(ROOT, project, ignore=shutil.ignore_patterns(".env", ".git", "output", "__pycache__"))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SHEET_", "PK_"))}
        for args in ([], ["--add", "data/test_batch_50.csv"], [], ["--full"]):
            subprocess.run([sys.executable, "run.py", *args], cwd=project, env=env,
                           check=True, capture_output=True)
        return list(pd.read_csv(project / "output" / "run_log.csv")["runtime_seconds"])


def milliseconds_per_message(repeats: int = 20) -> float:
    texts = [normalize(m) for m in pd.read_csv(ROOT / "data" / "test_batch_50.csv", dtype=str)["message"]]
    similarity_model()  # loaded once per run, so not part of the per-message time
    start = time.perf_counter()
    for _ in range(repeats):
        for text in texts:
            classify_text(text)
    return (time.perf_counter() - start) / (repeats * len(texts)) * 1000


def report() -> str:
    full_200, append_50, nothing_new, full_250 = timed_runs()
    ms = milliseconds_per_message()
    seconds = nothing_new + 1000 * ms / 1000
    compute = seconds / 3600 * MACHINE_USD_PER_HOUR

    flagged = 1000 * REVIEW_SHARE
    checked = (1000 - flagged) * SPOT_CHECK_SHARE
    hours = (flagged * SECONDS_PER_REVIEW + checked * SECONDS_PER_SPOT_CHECK) / 3600
    review = hours * REVIEWER_USD_PER_HOUR

    inbox = pd.read_csv(INBOX, dtype=str)
    prompt_chars = len(PROMPT.read_text(encoding="utf-8"))
    message_chars = inbox["message"].str.len().mean()
    input_tokens = (prompt_chars + message_chars) / 4
    llm = 1000 * (input_tokens * INPUT_USD_PER_MTOK + OUTPUT_TOKENS * OUTPUT_USD_PER_MTOK) / 1_000_000
    unique = inbox["message"].map(normalize).nunique()

    return f"""# Cost per 1,000 messages

**In one line:** the program costs $0 in fees and a fraction of a cent in computer time; the real cost
is about ${review:.2f} of a person's time to check unsure rows.

| # | Cost line | Per 1,000 messages | Formula and assumptions |
|---|---|---|---|
| 1 | API fees actually incurred | **$0.00** | The program has made no paid API call. The one key test during setup stopped before sending, because no key was set. |
| 2 | Computer time (measured) | **${compute:.5f}** | (startup {nothing_new:.2f} s + 1,000 x {ms:.2f} ms) = {seconds:.1f} s, / 3600 x ${MACHINE_USD_PER_HOUR:.2f} per hour. $0 on your own laptop or free Colab. |
| 3 | Human review (assumed) | **${review:.2f}** | {flagged:.0f} flagged rows ({REVIEW_SHARE:.0%}) x {SECONDS_PER_REVIEW} s, plus {checked:.0f} spot checks x {SECONDS_PER_SPOT_CHECK} s = {hours:.2f} hours x ${REVIEWER_USD_PER_HOUR:.2f}. |
| 4 | All-LLM instead (estimate, not run) | **${llm:.3f}** (about ${llm * TOKENIZER_FACTOR:.3f} with the 1.3x token factor) | Model `{MODEL}`, one call per message. Input ({prompt_chars} prompt chars + {message_chars:.0f} message chars) / 4 = {input_tokens:.0f} tokens at ${INPUT_USD_PER_MTOK:.2f} per million; output {OUTPUT_TOKENS} tokens at ${OUTPUT_USD_PER_MTOK:.2f} per million. Prices checked {PRICE_CHECKED}: {PRICE_PAGE} |

## Full rerun compared with append

| Measured on this computer | Messages processed | Seconds |
|---|---|---|
| First run | 200 | {full_200:.2f} |
| Append run (50 new, 200 already done) | 50 | {append_50:.2f} |
| Append run with nothing new | 0 | {nothing_new:.2f} |
| Full rerun (`--full`) | 250 | {full_250:.2f} |

- Computer time barely differs, because most of it is Python starting up.
- Where it matters is anything paid per message. With 50 new messages and 200 saved, append mode
  processes 50 instead of 250 (**80% less**). With 1,000 saved it is 50 instead of 1,050 (**95% less**),
  and a person only checks the new rows.
- Identical texts are labelled once: the 200 sample messages are only {unique} different texts.

## What the numbers do not cover

- The review share comes from one 50-message test that was written for this project, not from live traffic.
  7 of its 13 mistakes were **not** flagged, which is why spot checks are counted.
- The AI coding assistant used to build the program is not a running cost and is left out.
- Prices and wages change. Edit the assumptions in `src/cost.py` and run it again.
"""


if __name__ == "__main__":
    text = report()
    (ROOT / "cost.md").write_text(text, encoding="utf-8")
    print(text)
