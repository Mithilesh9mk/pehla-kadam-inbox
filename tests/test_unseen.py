"""20 messages that are not in the data, with the intent each one should get.

    python tests/test_unseen.py

Written before the fuzzy and similarity code. Do not tune rules to these and then
quote the score as "unseen" accuracy.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from classify import classify_text  # noqa: E402
from normalize import normalize  # noqa: E402

CASES = [
    ("refnd kar do bhai, galat course le liya", "refund_request"),
    ("I want my money back for this course", "refund_request"),
    ("certifcate abhi tak nhi aaya", "certificate_not_received"),
    ("when will I receive my completion certificat?", "certificate_not_received"),
    ("lgin nahi ho raha mera", "login_issue"),
    ("can't sign in to my account, it keeps throwing me out", "login_issue"),
    ("otp nhi mil rha hai", "login_issue"),
    ("paymnt failed but paise kat gye", "payment_failed"),
    ("money went from my bank but the order shows unsuccessful", "payment_failed"),
    ("UPI ho gaya, balance cut ho gaya par kuch unlock nai hua", "payment_failed"),
    ("lecture videos keep buffering and never play", "course_access"),
    ("mera course open nahi ho raha", "course_access"),
    ("chapter 5 lockd dikha raha hai", "course_access"),
    ("how much does the excel course cost", "price_question"),
    ("koi discont milega kia?", "price_question"),
    ("fees kitni hai, installment me de sakte hain?", "price_question"),
    ("will you help me get a jobb after this?", "job_guarantee_question"),
    ("placment pakka milegi na", "job_guarantee_question"),
    ("please dont msg me again", "stop_messages"),
    ("unsubscrib karo, aur message mat bhejna", "stop_messages"),
]


def main() -> None:
    failures = []
    for message, expected in CASES:
        intent, confidence, score, nearest = classify_text(normalize(message))
        ok = intent == expected
        how = confidence if score is None else f"{confidence} {score:.2f} like '{nearest}'"
        print(f"{'ok  ' if ok else 'FAIL'}  {intent:<26}{message}\n        {how}")
        if not ok:
            failures.append((message, expected, intent, how))

    passed = len(CASES) - len(failures)
    print(f"\nAccuracy on unseen set: {passed}/{len(CASES)} ({passed / len(CASES):.0%})")
    for message, expected, got, how in failures:
        print(f"  '{message}'\n      expected {expected}, got {got} ({how})")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
