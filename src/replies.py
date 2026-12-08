"""Fill a policy template for each ID in config/reply_ids.txt, check it, print it.

Facts come from data/reply_policy.txt. Run classify.py first. Nothing is sent.
"""
import sys

import pandas as pd

from normalize import ROOT, normalize
from rules import ALLOWED_INTENTS

LABELS = ROOT / "output" / "labels.csv"
REPLY_IDS = ROOT / "config" / "reply_ids.txt"
OUTPUT = ROOT / "output" / "replies.csv"
MAX_WORDS = 60  # replies must be under this

HINGLISH_WORDS = {"hai", "kya", "nahi", "chahiye", "milega", "kab", "kiya", "gaya",
                  "raha", "karte", "dilwaoge", "mat", "bhejo", "mehenga",
                  # common in new messages, including short spellings
                  "yaar", "yr", "dedo", "paisa", "paise", "mera", "meri", "karo", "kardo", "krdo", "kaise",
                  "kyun", "kyu", "hua", "nhi", "nahin", "wapas", "abhi", "bhi", "aur", "wala", "ka", "ke",
                  "ko", "liye", "chaiye"}

TEMPLATES = {
    "payment_failed": {
        "hinglish": "Aapko hui pareshani ke liye sorry. Agar paisa kat gaya hai aur payment fail ya pending hai, toh amount 5-7 working days mein apne aap wapas aa jata hai, turant nahi. Kripya apni UPI transaction ID bhejiye taaki hamari team check kar sake.",
        "english": "Sorry for the trouble. If money was debited and the payment failed or is pending, it is auto-reversed in 5-7 working days, not instantly. Please share your UPI transaction ID so our team can check. Thank you for your patience.",
    },
    "refund_request": {
        "hinglish": "Message karne ke liye dhanyavaad. Purchase ke 7 din ke andar, agar course 30% se kam dekha hai, toh full refund milta hai. Warna refund nahi milta, lekin hum aapko course switch ka option de sakte hain. Kripya apna registered mobile number bhejiye.",
        "english": "Thank you for writing to us. You can get a full refund within 7 days of purchase if you have watched under 30% of the course. Otherwise there is no refund, but we can offer you a course switch. Please share your registered mobile number so we can check.",
    },
    "certificate_not_received": {
        "hinglish": "Final test pass karne ke 24 ghante ke andar certificate issue hota hai. Name correction mein 48 ghante lagte hain. Agar 24 ghante se zyada ho gaye hain, toh kripya apna registered mobile number aur course name bhejiye. Dhanyavaad.",
        "english": "Your certificate is issued within 24 hours of passing the final test. Name corrections take 48 hours. If it has been more than 24 hours since you passed, please share your registered mobile number and course name. Thank you.",
    },
    "login_issue": {
        "hinglish": "Login mein dikkat ke liye sorry. Kripya apna registered mobile number ya email bhejiye taaki hamari team account check kar sake. Apna password ya OTP kisi ko na bhejein. Dhanyavaad.",
        "english": "Sorry you are having trouble logging in. Please share your registered mobile number or email so our team can check your account. Please do not send your password or OTP to anyone. Thank you.",
    },
    "course_access": {
        "hinglish": "Course access mein dikkat ke liye sorry. Kripya apna registered mobile number ya email, course name aur problem wala module ya lesson bhejiye, taaki hamari team check kar sake. Dhanyavaad.",
        "english": "Sorry you are unable to access your course. Please share your registered mobile number or email, the course name and the module or lesson with the problem, so our team can check. Thank you.",
    },
    "price_question": {
        "hinglish": "Aapke interest ke liye dhanyavaad. Hamare courses Rs 249 each hain aur Data Analytics Pro Rs 1,499 ka hai. Abhi koi discount code nahi hai aur EMI available nahi hai. Koi aur sawaal ho toh zaroor puchiye.",
        "english": "Thank you for your interest. Our courses are Rs 249 each, and Data Analytics Pro is Rs 1,499. There are no discount codes right now, and EMI is not available. Please let us know if you have any other question.",
    },
    "job_guarantee_question": {
        "hinglish": "Puchne ke liye dhanyavaad. Hamare courses practice se skills banane mein madad karte hain, aur final test pass karne par certificate milta hai. Hum job, placement ya internship ki guarantee nahi dete. Koi aur sawaal ho toh zaroor puchiye.",
        "english": "Thank you for asking. Our courses help you build skills through practice, and you get a certificate after passing the final test. We do not guarantee a job, placement or internship. Please let us know if you have other questions.",
    },
    "stop_messages": {
        "hinglish": "Aapko unsubscribe kar diya gaya hai, ab message nahi aayenge.",
        "english": "You are unsubscribed and will not receive more messages.",
    },
}


def detect_language(message: str) -> str:
    return "hinglish" if HINGLISH_WORDS & set(normalize(message).split()) else "english"


def problems(intent: str, reply: str) -> list[str]:
    found = []
    if len(reply.split()) >= MAX_WORDS:
        found.append(f"{len(reply.split())} words")
    if not reply.isascii():  # catches every emoji
        found.append("emoji or other non-ASCII character")
    if intent == "stop_messages" and "\n" in reply:
        found.append("STOP reply is more than one line")
    return found


def check_templates() -> None:
    if set(TEMPLATES) != set(ALLOWED_INTENTS):
        sys.exit("TEMPLATES must have exactly the 8 intents")
    bad = [f"{intent}/{language}: {', '.join(problems(intent, text))}"
           for intent, pair in TEMPLATES.items() for language, text in pair.items()
           if problems(intent, text)]
    if bad:
        sys.exit("Invalid templates:\n  " + "\n  ".join(bad))


def read_reply_ids() -> list[str]:
    lines = REPLY_IDS.read_text(encoding="utf-8-sig").splitlines()
    return [line.split("#")[0].strip() for line in lines if line.split("#")[0].strip()]


def main() -> None:
    check_templates()
    if not LABELS.exists():
        sys.exit("output/labels.csv not found. Run: python src/classify.py")
    labels = pd.read_csv(LABELS).set_index("message_id")
    ids = read_reply_ids()
    unknown = [i for i in ids if i not in labels.index]
    if unknown:
        sys.exit(f"reply_ids.txt: no such message_id: {', '.join(unknown)}")

    rows = []
    for message_id in ids:
        message, intent = labels.loc[message_id, ["message", "intent"]]
        language = detect_language(message)
        reply = TEMPLATES[intent][language]
        rows.append({"message_id": message_id, "message": message, "intent": intent,
                     "language": language, "words": len(reply.split()), "reply": reply})
        print(f"{message_id}  {intent}  [{language}, {len(reply.split())} words]")
        print(f"  Customer: {message}")
        print(f"  Reply:    {reply}\n")

    pd.DataFrame(rows).to_csv(OUTPUT, index=False)
    print(f"{len(rows)} replies, all under {MAX_WORDS} words with no emojis. Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
