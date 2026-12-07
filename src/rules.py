"""Keyword rules, checked TOP TO BOTTOM. The first match wins.

Exact words are tried across all rules first. Only if nothing matches are typos
allowed. Keywords are matched against normalized text (see normalize.py).
"""
from rapidfuzz import fuzz

FUZZY_THRESHOLD = 85
MIN_FUZZY_LENGTH = 5  # shorter keywords must be exact: "top" scores 86 against "stop"

ALLOWED_INTENTS = [
    "payment_failed", "refund_request", "certificate_not_received", "login_issue",
    "course_access", "price_question", "job_guarantee_question", "stop_messages",
]

RULES = [
    ("stop_messages", ["stop", "unsubscribe", "remove my number", "stop sending", "mat bhejo"]),
    ("payment_failed", ["debited", "deducted", "amount gone", "transaction failed",
                        "payment failed", "payment pending", "paisa kat gaya"]),
    ("refund_request", ["refund", "cancel my order", "return my money"]),
    ("certificate_not_received", ["certificate"]),
    ("job_guarantee_question", ["job", "placement", "internship", "companies call"]),
    ("price_question", ["price", "discount", "emi", "mehenga"]),
    ("login_issue", ["login", "otp", "password", "user not found", "logout"]),
    ("course_access", ["locked", "videos", "audio", "course khul nahi",
                       "where do i find", "purchased course"]),
]

# An intent is skipped when the message contains one of these phrases.
EXCEPTIONS = {"certificate_not_received": ["companies call"]}


def _same_word(word: str, keyword: str, fuzzy: bool) -> bool:
    if word == keyword:
        return True
    return (fuzzy and len(keyword) >= MIN_FUZZY_LENGTH
            and word[0] == keyword[0]  # stops "edited" matching "debited"
            and fuzz.ratio(word, keyword) >= FUZZY_THRESHOLD)


def _contains(words: list[str], phrase: str, fuzzy: bool) -> bool:
    parts = phrase.split()
    return any(
        all(_same_word(word, part, fuzzy) for word, part in zip(words[start:], parts))
        for start in range(len(words) - len(parts) + 1)
    )


def _find(words: list[str], fuzzy: bool) -> list[str]:
    return [
        intent for intent, keywords in RULES
        if not any(_contains(words, phrase, True) for phrase in EXCEPTIONS.get(intent, []))
        and any(_contains(words, keyword, fuzzy) for keyword in keywords)
    ]


def match_intents(text: str) -> list[str]:
    """Every intent whose rules match, in priority order."""
    words = text.split()
    return _find(words, fuzzy=False) or _find(words, fuzzy=True)
