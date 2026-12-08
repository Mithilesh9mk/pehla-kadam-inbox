# Prompts used

The running program sends **no prompts to any model**: it uses word rules and fixed reply templates. The one exception is the optional `--llm-fallback`, whose prompt is [prompts/classify_prompt.md](prompts/classify_prompt.md).

Below are the instructions given to the AI coding assistant (Claude Code) to build the project, word for word and in order. Short chat messages and repeats are left out. Later instructions replace earlier ones; for example, the API plan in Stage 1 was dropped.

## 1. Project layout

~~~~text
pehla-kadam-inbox/
├── CLAUDE.md
├── README.md
├── .env                  # your keys (never committed)
├── .env.example
├── .gitignore
├── requirements.txt
├── data/
│   ├── support_messages_200.csv
│   └── reply_policy.txt
├── prompts/
│   ├── classify_prompt.md
│   └── reply_prompt.md
├── src/
│   ├── normalize.py
│   ├── classify.py
│   ├── replies.py
│   ├── cost.py
│   └── sheets.py
├── config/
│   ├── overrides.csv
│   └── reply_ids.txt
└── output/
    ├── output.csv
    ├── labels_cache.json
    ├── usage_log.json
    └── cost.md
~~~~

## 2. Stage 1: project setup and rules file

~~~~text
In a terminal:

```
mkdir pehla-kadam-inbox && cd pehla-kadam-inbox
mkdir data prompts src config output
git init
```

# Pehla Kadam Support Inbox Classifier

## Goal
Tag each of 200 support messages with exactly ONE of 8 intents, draft 10 policy-compliant replies, output to Google Sheet. Graded on label accuracy against hidden labels. Accuracy over polish.

## Intents (exact strings, no others)
payment_failed, refund_request, certificate_not_received, login_issue, course_access, price_question, job_guarantee_question, stop_messages

## Tie-break rules (source of truth)
- Money debited/deducted + no access/course not opening = payment_failed
- Payment pending = payment_failed
- Paid but module locked = course_access
- Videos not loading / audio missing / course not opening in app (no money mention) = course_access
- Where do I find my purchased course = course_access
- Discount, discount code, student discount, EMI, "too expensive" = price_question
- Internship, "will companies call me", job milegi, placement = job_guarantee_question
- Cancel order + return money = refund_request
- STOP, unsubscribe, remove my number, stop sending, "mat bhejo message" = stop_messages
- Login loop, logout on login, OTP, user not found, forgot password = login_issue

## Reply policy: see data/reply_policy.txt
Hard checks: under 60 words, no emojis, Hinglish if customer wrote Hinglish, STOP reply = one line only, never promise job/instant refund.

## Tech rules
- Python 3, anthropic SDK, pandas, gspread, python-dotenv
- Model for classification: pinned dated Haiku ID, temperature 0
- Keys only from .env. Never hardcode. Never commit .env or creds.json
- Dedupe normalized text before API calls
- Log usage.input_tokens and usage.output_tokens on every call to output/usage_log.json
- Validate every label is in the allowed 8, fail loudly otherwise
- Apply config/overrides.csv after LLM labels
- Prompts live in prompts/, never inline in code

## Working style
- Build one stage at a time, run it, show output before moving on
- No extra features beyond the task
- Keep code simple enough to edit live on a call

Then add these:
`.gitignore`

```
.env
creds.json
__pycache__/
```

`.env.example`

```
ANTHROPIC_API_KEY=
SHEET_ID=
```

`.env`: the same keys with your real values.

stage 1: Read CLAUDE.md. Create requirements.txt (anthropic, pandas, gspread, python-dotenv), install it, and write a 5-line test script that loads .env and makes one tiny API call to confirm the key works. Run it.
~~~~

## 3. Change of plan: rules instead of an API

~~~~text
Change of plan: NO API. Fully rule-based, deterministic pipeline in plain Python.
1. Update CLAUDE.md: remove anthropic SDK, API keys, token logging, and LLM model rules. Add: "Classification is keyword rules with fixed priority order. Replies are policy templates. No network calls except optional Google Sheets."
2. requirements.txt: pandas, gspread, python-dotenv only. Uninstall anthropic if installed.
3. Delete any API test script. Show me the updated CLAUDE.md.
~~~~

## 4. Cleaning the text

~~~~text
Build src/normalize.py: lowercase, strip filler prefixes (pls reply, please help, urgent!!, hello sir, hi, hello, sir, bhai) and suffixes (asap, thanks, pls, !!, ?), remove extra punctuation and spaces. Add a normalized column. Print the count of unique normalized texts and list every unique text with how many times it appears.
~~~~

## 5. Rules and labels

~~~~text
Build src/rules.py and src/classify.py.
rules.py: an ordered list of (intent, [keywords/regex]) checked TOP TO BOTTOM, first match wins. Priority order:
1. stop_messages: stop, unsubscribe, remove my number, stop sending, mat bhejo
2. payment_failed: debited, deducted, amount gone, transaction failed, payment failed, payment pending, paisa kat gaya
3. refund_request: refund, cancel my order, return my money
4. certificate_not_received: certificate (but NOT "after certificate will companies call")
5. job_guarantee_question: job, placement, internship, companies call
6. price_question: price, discount, emi, mehenga
7. login_issue: login, otp, password, user not found, logout
8. course_access: locked, videos, audio, course khul nahi, where do i find, purchased course
classify.py: load CSV, normalize, apply rules, write output/labels.csv. Any message matching NO rule gets intent UNMATCHED and must be printed. Also print messages that match 2+ rules with all matches, so I can check priority. Print the label distribution.
~~~~

## 6. Checking the labels

~~~~text
Print a table of every unique normalized text with its assigned intent and which keyword matched. Sort by intent. Flag anything where the match looks wrong. Do not change anything yet.
~~~~

## 7. Typos and unseen messages

~~~~text
Upgrade the classifier so it handles messages it has never seen, without any API:
1. Fuzzy keyword matching with rapidfuzz (threshold ~85) so typos like "refnd", "certifcate", "lgin", "paymnt" still match. Add common Hinglish spelling variants (nahi/nhi/nai, kya/kia, chahiye/chaiye, paisa/paise, milega/milegi).
2. Similarity fallback: build a TF-IDF character n-gram (2-5) model with scikit-learn on the verified unique texts and their labels. If no rule matches, assign the intent of the nearest verified example (cosine similarity) instead of UNMATCHED.
3. Confidence column: "rule" (rule match), "similar" (fallback with similarity >= 0.35), "review" (similarity below 0.35, still labelled with best guess but flagged for human review).
4. Add pandas, rapidfuzz, scikit-learn to requirements.txt.
5. Create tests/test_unseen.py with 20 NEW messages I did not give you (typos, reworded English, Hinglish variants, mixed language), one or more per intent, with expected intents. Run all tests and report accuracy on the unseen set. Show any failures.
~~~~

## 8. Tests that guard the rules

~~~~text
Create tests/test_rules.py with one assert per unique normalized text and its expected intent (from the current verified labels). Run it. This guards accuracy when I change rules later.
~~~~

## 9. Reply drafts

~~~~text
M080
M018
M023
M114
M038
M006
M061
M021
M046
M179

Build src/replies.py. For each intent, write two templates (Hinglish and English) strictly from data/reply_policy.txt: under 60 words, no emojis, polite. STOP template = one line only. Payment template asks for UPI transaction ID and says 5-7 working days, no instant refund. Refund template: full refund within 7 days of purchase if under 30% watched, otherwise offer course switch. Certificate template: issued within 24 hours of passing final test, name corrections take 48 hours. Job template mentions skills, certificate, practice, no promises of job, placement or internship. Price template: Rs 249 per course, Data Analytics Pro Rs 1,499, no discount codes right now, EMI not available.
Detect Hinglish by words like hai, kya, nahi, chahiye, milega, kab, kiya, gaya, raha, karte, dilwaoge, mat, bhejo, mehenga.
Generate replies for IDs in config/reply_ids.txt. Validate word count under 60 and no emojis. Print all 10.
~~~~

## 10. Output and the full run

~~~~text
Build src/sheets.py: write output/output.csv (message_id, intent, draft_reply only for the 10) and push to Google Sheet via gspread using SHEET_ID from .env and creds.json. Create run.py that runs classify, replies, sheets in order.
Measure and print total runtime of run.py (used for the cost model in Stage 10).
~~~~

## 11. Append mode

~~~~text
Add incremental append mode to the pipeline:
1. Keep output/processed_ids.txt (and output/labels_cache.json keyed by normalized text). On each run, skip message_ids already processed and reuse cached labels for repeated texts.
2. Classify and draft only NEW messages, then APPEND new rows to output/output.csv and the Google Sheet. Never clear or overwrite existing rows, so earlier labels and replies stay saved.
3. Add a --full flag that reprocesses everything from scratch (only when I ask).
4. Log each run to output/run_log.csv: run time, new messages processed, skipped, runtime in seconds.
5. Print: X new processed, Y skipped as already done.
6. Add a test: running twice in a row processes 0 new messages the second time, and existing rows are unchanged.
~~~~

## 12. Colab notebook and the 50-message test

~~~~text
Create pehla_kadam_inbox.ipynb, a Google Colab notebook that runs the pipeline with no setup:
1. Cell 1: clone my public GitHub repo and pip install requirements.
2. Cell 2: optional upload of a new messages CSV (same columns: message_id, received_at, message). If uploaded, new rows are added to the input; if not, use the repo CSV.
3. Cell 3: run in APPEND mode, so only new message_ids are processed and previous outputs and replies are kept. Mount Google Drive and store output/ (output.csv, processed_ids.txt, labels_cache.json, run_log.csv) in a Drive folder so state survives between Colab sessions.
4. Cell 4: show this run's new rows, label distribution, review-flagged rows, and run log (runtime, new vs skipped).
5. Cell 5: download output.csv.
6. Skip the Google Sheets push unless credentials are provided (optional cell).
Add plain-English markdown cells explaining each step for a non-technical reviewer.

Create data/test_batch_50.csv with 50 NEW messages (message_id M201 to M250, received_at in December 2026), realistic WhatsApp style: Hinglish and English, typos, new phrasings, mixed filler words, roughly 6 per intent plus 2 genuinely ambiguous ones. Also save data/test_batch_50_expected.csv with my expected intent for each.
Run the pipeline in append mode on this batch. Then report: only the 50 new rows were processed (200 skipped), accuracy against expected labels, which ones went to rule vs similar vs review, and the list of mistakes. Do not edit expected labels to match output.
~~~~

## 13. Google Sheet without key files

~~~~text
Replace the service-account Google Sheets setup. Do NOT require creds.json or Google Cloud.
1. In Colab (pehla_kadam_inbox.ipynb): use google.colab.auth.authenticate_user() and gspread.authorize(google.auth.default()[0]) to open the sheet by SHEET_ID (entered in a form cell), then APPEND only new rows (append mode, never clear). The user just clicks Allow on the Google sign-in popup.
2. For local runs: write apps_script/Code.gs, a Google Apps Script with doPost(e) that reads a JSON list of rows {message_id, intent, draft_reply} and appends them to the sheet, skipping message_ids already present. Include a shared secret token check. Python sheets.py POSTs only new rows to SHEET_WEBHOOK_URL with SHEET_TOKEN from .env.
3. If neither is configured, skip the Sheet push with a clear message and just write output.csv (pipeline must never fail because of the Sheet).
4. Write docs/sheet_setup.md with step-by-step setup for both, in plain English for a non-technical person.
Remove creds.json from all instructions and the README.

For Google Colab notebook setup, you can use Claude in Chrome. It's just that you can use multiple agents, but just that get it done. I want to finish this work today itself only.
~~~~

## 14. Final audit

~~~~text
You are auditing this project end to end against our agreed plan. Read CLAUDE.md, README.md and every file in src/, tests/, config/, prompts/, data/, output/, apps_script/, docs/ and the Colab notebook before answering. Work in 3 phases. Do not skip any check.

PHASE 1: AUDIT. Check each item and report PASS / FAIL / MISSING with the file and line as evidence:

A. Task requirements (from the hiring brief)
1. Every one of the 200 messages has exactly ONE intent from these 8 exact strings: payment_failed, refund_request, certificate_not_received, login_issue, course_access, price_question, job_guarantee_question, stop_messages. No UNMATCHED, review, blank or other values in the intent column.
2. Exactly 10 draft replies for IDs in config/reply_ids.txt, covering all 8 intents.
3. Final output has exactly 3 columns: message_id, intent, draft_reply (draft_reply blank except the 10).
4. cost.md gives cost per 1,000 messages with formulas and assumptions.
5. The workflow is rerunnable and the prompts used are saved in PROMPTS.md.

B. Pipeline stages
6. No API is required for the default run. Anthropic is used ONLY behind the --llm-fallback flag, and the pipeline runs fully offline without a key.
7. normalize.py strips filler prefixes/suffixes, lowercases, removes punctuation, dedupes.
8. rules.py uses a fixed top-to-bottom priority order, first match wins: stop_messages, payment_failed, refund_request, certificate_not_received (excluding "after certificate will companies call"), job_guarantee_question, price_question, login_issue, course_access.
9. Edge cases labelled correctly: "paisa kat gaya but course nahi khula" = payment_failed; "UPI se pay kiya, amount deducted, access nahi mila" = payment_failed; "I paid 249 but it shows payment pending" = payment_failed; "module 3 locked even after payment" = course_access; "after certificate will companies call me" = job_guarantee_question; "course khul nahi raha app me" = course_access; "videos are not loading" and "audio missing in lesson 4" = course_access; "where do I find my purchased course" = course_access; "internship dilwaoge" = job_guarantee_question; "itna mehenga kyun hai" and EMI = price_question; "cancel my order and return my money" = refund_request; "mat bhejo message baar baar", "remove my number", "unsubscribe" = stop_messages.
10. Fuzzy matching (rapidfuzz) and TF-IDF char n-gram similarity fallback exist; a confidence column (rule / similar / review) exists internally; review rows still get a best-guess valid intent.
11. Tests exist and pass: tests/test_rules.py (all original unique texts), tests/test_unseen.py, and the append test.

C. Replies (policy compliance), check every one of the 10:
12. Under 60 words, no emojis, polite, Hinglish if the customer wrote Hinglish.
13. payment_failed: auto-reversal in 5-7 working days, asks for UPI transaction ID, no instant refund promise.
14. refund_request: full refund within 7 days if under 30% watched, else course switch offer.
15. certificate_not_received: issued within 24 hours of passing final test; name corrections 48 hours.
16. job_guarantee_question: no job/placement/internship promise; mentions skills, certificate, practice.
17. price_question: Rs 249 per course, Data Analytics Pro Rs 1,499, no discount codes now, no EMI.
18. stop_messages: one line confirming unsubscribe, nothing else.

D. Append mode
19. output/processed_ids.txt and labels_cache.json exist; a rerun processes only new message_ids; existing rows and replies are never overwritten; --full exists and is off by default.
20. run_log.csv records each run: timestamp, new processed, skipped, runtime seconds.
21. The 50-message test batch (M201-M250) was appended without reprocessing the first 200, and its accuracy against data/test_batch_50_expected.csv is reported honestly (expected labels were not edited to match output).

E. Google Sheet
22. NO creds.json or service account is required anywhere in code, README or docs.
23. Colab path: google.colab auth sign-in + gspread, appends only new rows.
24. Local path: apps_script/Code.gs with doPost, token check, skips existing message_ids; sheets.py posts only new rows to SHEET_WEBHOOK_URL with SHEET_TOKEN from .env.
25. If the Sheet is not configured, the pipeline still finishes and writes output.csv with a clear message.

F. Colab and run options
26. pehla_kadam_inbox.ipynb: clones repo, installs, optional CSV upload, runs in append mode, stores output/ in Google Drive so state survives, shows new rows and run log, offers download, plain-English markdown cells.
27. run.bat exists for Windows double-click. run.py runs the whole pipeline in order.

G. Cost
28. cost.md has 4 lines: API fees actually incurred, compute from measured runtime, human review time (assumption stated), estimated all-LLM comparison (characters/4 tokens, Haiku prices with date checked). Includes full rerun vs append run saving and a one-line summary.

H. Safety and submission
29. .env, creds.json (if any), and secrets are in .gitignore; no keys, tokens or webhook URLs anywhere in tracked files. .env.example has blank placeholders only.
30. README: "How to run (pick one)" with Colab, run.bat, terminal; append mode explained; how to add a rule; how to run tests; "Limits and decisions" section that is honest (rules tuned to this sample, judgment calls, LLM non-determinism, review flags).

PHASE 2: FIX. For every FAIL or MISSING item, fix it in the smallest way that matches the plan above. Do not add features beyond this list. After all fixes, run the full test suite and run the pipeline twice (second run must process 0 new rows). Show me: the final checklist with all items PASS, test output, label distribution for all rows, and the 10 replies.

PHASE 3: EXPLAIN TO ME IN SIMPLE LANGUAGE (no jargon, like explaining to a non-technical friend):
1. INPUT: exactly where the system reads messages from (which file or upload, which columns), for each way of running it (Colab, run.bat, terminal).
2. PROCESS: what happens to one message from start to finish, using one real message from the CSV as the example.
3. OUTPUT: exactly where results go (which files in output/, which Google Sheet columns, what gets saved in Google Drive), and what each output file is for.
4. MEMORY: how the system remembers what it already processed, and what happens when I add 50 new messages tomorrow.
5. HOW I ADD NEW MESSAGES: step by step, for Colab and for my PC.
6. WHAT TO SAY: a 3-line summary I can say in the interview about input, process and output.
Draw a simple text flow diagram for input -> process -> output.
~~~~

## 15. Named input and output sheets

~~~~text
So have you properly named the input and output Google Sheet? Because as soon as I click run in the Google Colab to run the script, from the input, that script should be fetched by, on new messages, not the old one, the schedule previously fetched, and it should append in the output Google Sheet. And you will also have to properly name this Google Sheet so we don't get confused.
~~~~

~~~~text
Also, in the output Google Sheet, so that it should look easy and clean to the eyes, please format the output Google Sheet so that as they open, we should know that what are the new ones from the previous, from the yesterday's, so that we are directly focusing on what's needed to focus.Without changing the actual format and structure, just visually and to appear.
~~~~

## 16. Checking against the task brief

The task brief and reply policy were pasted above this message.

~~~~text
So above is the pasted thing from the Google call, from what the interviewer asked me to do for this project. We have did this, but still I wanted to go based on this that whether we have completed the project 100% to meet their expectation for what they have asked, or is there anything that we will need to do. So I am giving you the entire thing that they have given me so that you have the idea.
~~~~

~~~~text
And tell me, how should I share this project to them?And they should be able to rerun this entire project, and also they will add their new entries, or I will also test. So that should be also working in an append form, right? That should also work.
~~~~

## 17. Automatic message IDs

~~~~text
What if I don't fill the message ID in the input sheet, just the input text from the WhatsApp that I have received? Still, does it work?
~~~~

~~~~text
Yes, add auto IDs
~~~~
