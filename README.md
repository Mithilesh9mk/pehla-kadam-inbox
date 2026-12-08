# Pehla Kadam support inbox

Gives each customer support message (English and Hinglish) exactly one of 8 intents and writes policy-based draft replies: for 10 selected messages of the sample inbox, and for every new message added later. It uses fixed word rules and a small text-similarity fallback, so it runs without any paid AI service. Nothing is sent to customers.

Output: `message_id, intent, draft_reply` (in the 200 sample messages the reply is blank except for the 10).

## How to run (pick one)

### A. Google Colab (nothing to install)

[Open the notebook in Colab](https://colab.research.google.com/github/Mithilesh9mk/pehla-kadam-inbox/blob/main/pehla_kadam_inbox.ipynb), choose **Runtime → Run all**, and click **Allow** when Google asks you to sign in and to connect your Drive.

The first run makes two Google Sheets: **Pehla Kadam - Input Messages** (paste new messages into the `message` column; the ID is filled in for you) and **Pehla Kadam - Output Results** (new results are added at the bottom). The program's memory is kept in your Drive folder `pehla_kadam_inbox_output`.

### B. Windows double-click

Install [Python](https://www.python.org/downloads/) (tick **Add python.exe to PATH**), download this project, then double-click **`run.bat`**. Results are in `output\output.csv`.

### C. Terminal

```powershell
pip install -r requirements.txt
```

```powershell
python run.py
```

## Append mode

Only messages that have **not been processed before** are handled. New rows are added to the end of `output.csv`; saved rows and replies are never changed.

| Command | What it does |
|---|---|
| `python run.py` | Process new messages only. |
| `python run.py --add batch.csv` | Also take in another CSV with the columns `message_id,received_at,message`. |
| `python run.py --full` | Reprocess everything. The old `output.csv` is backed up first. Off unless you type it. |

A message is "done" when its ID is in `output/processed_ids.txt` or `output/output.csv`. Each run adds a line to `output/run_log.csv` (time, new, skipped, seconds). If you change a rule or a reply, saved rows keep the old result until you use `--full`.

## How a label is chosen

1. **rule**: a known word matches (exact first, then small typos). The rules in `src/rules.py` are checked top to bottom and the first match wins.
2. **similar**: it looks like a checked example.
3. **review**: unsure. It still gets the best guess, and a person should check it.

*rule* and *similar* can also be wrong. This note is kept in `output/confidence.csv`, not in the final output.

Intents: `payment_failed`, `refund_request`, `certificate_not_received`, `login_issue`, `course_access`, `price_question`, `job_guarantee_question`, `stop_messages`

## How to add a rule

1. Open `src/rules.py` and find the intent in the `RULES` list.
2. Add the word or phrase in lower case without punctuation, for example `"installment"` under `price_question`.
3. Order matters: an intent higher in the list wins. To stop a rule firing on a certain phrase, add it to `EXCEPTIONS`.
4. Run the tests below.

To fix one message without touching the rules, add a line to `config/overrides.csv`: `message_id,intent,note`.

## How to run the tests

```powershell
python tests/test_rules.py
```

```powershell
python tests/test_incremental.py
```

```powershell
python tests/test_llm_fallback.py
```

```powershell
python tests/test_unseen.py
```

The first three must pass. `test_unseen.py` is a score, not a pass/fail gate: it currently gets **17 of 20** and ends with an error because of the 3 misses. The rules are deliberately not tuned to it.

`test_rules.py` also checks that the main inbox file has not changed, so add new messages with `--add` instead of editing it.

## Optional: ask Claude about unsure messages

Off by default. `python run.py --llm-fallback` sends only **new messages flagged "review"** to Claude Haiku, using [prompts/classify_prompt.md](prompts/classify_prompt.md). It sends the message text to Anthropic and costs money.

```powershell
pip install anthropic
```

Then sign in with `ant auth login   # or set ANTHROPIC_API_KEY` (a key goes in `.env`). Without a sign-in, the run still finishes and keeps the best guess.

## Google Sheet (optional)

See [docs/sheet_setup.md](docs/sheet_setup.md). No key files or Google Cloud setup. Without it the program still writes `output.csv`.

## Cost and prompts

- [cost.md](cost.md): cost per 1,000 messages (`python src/cost.py` recalculates it).
- [PROMPTS.md](PROMPTS.md): the prompts used to build this.

## Files you edit

| File | Purpose |
|---|---|
| `data/support_messages_200.csv` | The inbox. |
| `data/reply_policy.txt` | The facts replies may state. The wording itself is in `src/replies.py`. |
| `config/reply_ids.txt` | Which of the sample messages get a draft reply. New messages always get one. |
| `config/overrides.csv` | Correct a label by hand. |
| `config/verified_examples.csv` | Checked examples used when no rule matches. |

## Limits and decisions

**The rules are tuned to this sample.** The 200 messages are only 40 different texts once greetings and punctuation are removed, and the rules were written from them. All 200 match a rule, but that does not show they are all correct, and says little about new messages. Accuracy against hidden labels is unknown.

**On new messages it is clearly weaker:**

- 20 unseen messages: 17 correct.
- 50 more written for this project (`data/test_batch_50.csv`), first-run result, expected labels not changed afterwards: **37 of 50 correct (74%)**, or 36 of 48 leaving out the 2 deliberately ambiguous ones.
- By confidence in that test: rule 20 of 23, similar 13 of 17, review 4 of 10.
- **7 of the 13 mistakes were not flagged for review**, so spot-check unflagged rows too.

**Judgment calls:**

- Money taken but no access is `payment_failed`; paid but a module is locked is `course_access`.
- "After certificate will companies call me" is a job question, not a certificate one.
- Asking how refunds work counts as `refund_request`.
- A stop request wins over everything else in the same message.

**Replies** are fixed templates. Hinglish is detected from a short word list, so an unusual spelling can get an English reply. A new message with the wrong intent gets the wrong draft, so a person should read each draft before sending it. The policy has no rule for login or course access problems, so those replies only ask for details. The login reply also tells the customer not to send their password or OTP; that safety line is my addition, not part of the policy.

**Automatic IDs:** a row in the input sheet with a message and no ID gets the next free one. A message is known only by its ID, so clearing an old ID makes it count as new again, and pasting the same message twice processes it twice.

**Not tested for real:** the PC-to-Google-Sheet route (`apps_script/Code.gs`) has only been run against a stand-in, never a real sheet.

**The optional Claude fallback is not deterministic:** the same message can get a different answer another time. It has been tested only with a stand-in, never with a real call.
