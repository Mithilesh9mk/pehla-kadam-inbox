"""Guard the verified labels. Run after changing rules.py or normalize.py.

    python tests/test_rules.py

Each text must get its intent BY RULE. The similarity fallback learned from these
same texts, so it would hide a broken rule if it counted as a pass.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from classify import classify_text  # noqa: E402
from normalize import load_inbox  # noqa: E402

CASES = [
    ("certificate download link not working", "certificate_not_received"),
    ("completed course but certificate nahi aaya", "certificate_not_received"),
    ("my certificate pdf never came after the final test", "certificate_not_received"),
    ("test pass kiya certificate kab milega", "certificate_not_received"),
    ("where is my certificate finished all modules", "certificate_not_received"),
    ("audio missing in lesson 4", "course_access"),
    ("course khul nahi raha app me", "course_access"),
    ("module 3 locked even after payment", "course_access"),
    ("videos are not loading", "course_access"),
    ("where do i find my purchased course", "course_access"),
    ("100 job guarantee hai na", "job_guarantee_question"),
    ("after certificate will companies call me", "job_guarantee_question"),
    ("course ke baad job milega kya", "job_guarantee_question"),
    ("do you give placement guarantee", "job_guarantee_question"),
    ("internship dilwaoge kya course ke baad", "job_guarantee_question"),
    ("app me login karte hi logout ho jata hai", "login_issue"),
    ("cannot login says user not found", "login_issue"),
    ("forgot password no reset email", "login_issue"),
    ("login loop on my phone please fix", "login_issue"),
    ("otp nahi aa raha login ke liye", "login_issue"),
    ("i paid 249 but it shows payment pending", "payment_failed"),
    ("paisa kat gaya but course nahi khula", "payment_failed"),
    ("payment failed but money debited from my account", "payment_failed"),
    ("transaction failed twice amount gone help", "payment_failed"),
    ("upi se pay kiya amount deducted access nahi mila", "payment_failed"),
    ("data analytics course itna mehenga kyun hai", "price_question"),
    ("emi option hai kya 1499 wale course pe", "price_question"),
    ("is there any discount code", "price_question"),
    ("price kya hai spoken english ka", "price_question"),
    ("student discount milega", "price_question"),
    ("bought by mistake yesterday need refund", "refund_request"),
    ("i want refund course not useful", "refund_request"),
    ("please cancel my order and return my money", "refund_request"),
    ("refund chahiye please galti se buy ho gaya", "refund_request"),
    ("refund process kya hai 3 din pehle liya tha", "refund_request"),
    ("mat bhejo message baar baar", "stop_messages"),
    ("please stop sending messages", "stop_messages"),
    ("remove my number", "stop_messages"),
    ("stop", "stop_messages"),
    ("unsubscribe me", "stop_messages"),
]


def test_rules() -> None:
    failures = []
    for text, expected in CASES:
        intent, confidence = classify_text(text)[:2]
        try:
            assert (intent, confidence) == (expected, "rule")
        except AssertionError:
            failures.append(f"'{text}': expected {expected} (rule), got {intent} ({confidence})")
    print(f"{len(CASES) - len(failures)}/{len(CASES)} texts pass")
    assert not failures, failures


def test_inbox_texts() -> None:
    """Catches a normalize.py change that turns the inbox into different texts."""
    found = set(load_inbox()["normalized"])
    expected = {text for text, _ in CASES}
    assert found == expected, f"new: {sorted(found - expected)}, missing: {sorted(expected - found)}"
    print(f"inbox still normalizes to the same {len(found)} texts")


if __name__ == "__main__":
    test_rules()
    test_inbox_texts()
