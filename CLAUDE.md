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
- Python 3, pandas, gspread, python-dotenv, rapidfuzz, scikit-learn (anthropic only for --llm-fallback)
- Classification is keyword rules with fixed priority order (exact words first, then typo matching). If no rule matches, use the nearest example in config/verified_examples.csv (TF-IDF). Replies are policy templates. No network calls except optional Google Sheets and the optional --llm-fallback flag (Claude, only for new "review" rows).
- Never hardcode credentials. Never commit .env
- Normalize text before matching rules
- Validate every label is in the allowed 8, fail loudly otherwise
- Apply config/overrides.csv after rule labels
- run.py is append-only: only new message_ids are processed; saved rows in output.csv and the Sheet are never changed. Run --full only when the owner asks.

## Working style
- Build one stage at a time, run it, show output before moving on
- No extra features beyond the task
- Keep code simple enough to edit live on a call
