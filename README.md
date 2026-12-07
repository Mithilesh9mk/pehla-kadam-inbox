# Pehla Kadam support inbox

Gives each customer support message (English and Hinglish) exactly one of 8 intents and writes policy-based draft replies for selected messages. It uses fixed word rules and a small text-similarity fallback, with no paid AI service. Nothing is sent to customers.

## Run it in Google Colab

[Open the notebook in Colab](https://colab.research.google.com/github/Mithilesh9mk/pehla-kadam-inbox/blob/main/pehla_kadam_inbox.ipynb) and choose **Runtime → Run all**. Results are saved in your Google Drive.

## Run it on your computer

```powershell
pip install -r requirements.txt
```

```powershell
python run.py
```

Only messages not processed before are handled; saved rows are never changed.

| Command | What it does |
|---|---|
| `python run.py --add batch.csv` | Also take in messages from another CSV (`message_id,received_at,message`). |
| `python run.py --full` | Reprocess everything. The old `output.csv` is backed up first. |

Results are in `output/output.csv` (`message_id, intent, draft_reply`).

## Google Sheet (optional)

See [docs/sheet_setup.md](docs/sheet_setup.md).

## Files you edit

| File | Purpose |
|---|---|
| `data/support_messages_200.csv` | The inbox. |
| `data/reply_policy.txt` | The facts replies may state. |
| `config/reply_ids.txt` | Which messages get a draft reply. |
| `config/overrides.csv` | Correct a label by hand: `message_id,intent,note`. |
| `config/verified_examples.csv` | Checked examples used when no rule matches. |

## Intents

`payment_failed`, `refund_request`, `certificate_not_received`, `login_issue`, `course_access`, `price_question`, `job_guarantee_question`, `stop_messages`

## How a label is chosen

1. **rule**: a known word matches (exact first, then small typos).
2. **similar**: it looks like a checked example.
3. **review**: unsure, so a person should check.

*rule* and *similar* can also be wrong.

## Tests

```powershell
python tests/test_rules.py
```

```powershell
python tests/test_unseen.py
```

```powershell
python tests/test_incremental.py
```
