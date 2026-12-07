"""Label every message and write output/labels.csv.

Rules first. If no rule matches, take the intent of the most similar verified
example. Overrides are applied last.
"""
import sys
from functools import lru_cache

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from normalize import ROOT, load_inbox, normalize
from rules import ALLOWED_INTENTS, RULES, match_intents

VERIFIED = ROOT / "config" / "verified_examples.csv"  # hand-checked; never auto-updated
OVERRIDES = ROOT / "config" / "overrides.csv"
OUTPUT = ROOT / "output" / "labels.csv"
SIMILARITY_CUTOFF = 0.35


@lru_cache(maxsize=1)
def similarity_model():
    examples = pd.read_csv(VERIFIED)
    unknown = set(examples["intent"]) - set(ALLOWED_INTENTS)
    if unknown:
        sys.exit(f"{VERIFIED.name} uses unknown intents: {unknown}")
    examples["text"] = examples["text"].map(normalize)
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))
    return examples, vectorizer, vectorizer.fit_transform(examples["text"])


def classify_text(text: str) -> tuple[str, str, float | None, str | None]:
    """For normalized text: (intent, confidence, similarity, nearest example)."""
    matches = match_intents(text)
    if matches:
        return matches[0], "rule", None, None
    examples, vectorizer, matrix = similarity_model()
    scores = linear_kernel(vectorizer.transform([text]), matrix)[0]
    best = scores.argmax()
    confidence = "similar" if scores[best] >= SIMILARITY_CUTOFF else "review"
    return examples["intent"][best], confidence, float(scores[best]), examples["text"][best]


def read_overrides(known_ids: set[str]) -> dict[str, str]:
    overrides = {}
    for row in pd.read_csv(OVERRIDES, dtype=str).fillna("").itertuples():
        message_id, intent = row.message_id.strip(), row.intent.strip()
        if message_id not in known_ids:
            sys.exit(f"overrides.csv: no such message_id '{message_id}'")
        if intent not in ALLOWED_INTENTS:
            sys.exit(f"overrides.csv: {message_id} has unknown intent '{intent}'")
        overrides[message_id] = intent
    return overrides


def apply_overrides(df: pd.DataFrame) -> pd.DataFrame:
    for message_id, intent in read_overrides(set(df["message_id"])).items():
        df.loc[df["message_id"] == message_id, ["intent", "confidence"]] = [intent, "override"]
    return df


def main() -> None:
    unknown = {intent for intent, _ in RULES} - set(ALLOWED_INTENTS)
    if unknown:
        sys.exit(f"rules.py uses unknown intents: {unknown}")

    df = load_inbox()
    results = df["normalized"].map(classify_text)
    df["intent"] = results.str[0]
    df["confidence"] = results.str[1]
    df = apply_overrides(df)
    OUTPUT.parent.mkdir(exist_ok=True)
    df.to_csv(OUTPUT, index=False)

    matches = df["normalized"].map(match_intents)
    multi = df[matches.map(len) > 1]
    print(f"Messages matching 2+ rules: {len(multi)}")
    for index, row in multi.iterrows():
        print(f"  {row['message_id']}  {row['message']}  ->  {', '.join(matches[index])}")

    review = df[df["confidence"] == "review"]
    print(f"\nNeeds human review: {len(review)}")
    for row in review.itertuples():
        print(f"  {row.message_id}  {row.message}  ->  {row.intent}")

    print("\nConfidence:", df["confidence"].value_counts().to_dict())
    print("\nLabel distribution:")
    counts = df["intent"].value_counts()
    for intent in ALLOWED_INTENTS:
        print(f"  {intent:<26}{counts.get(intent, 0):>4}")
    print(f"  {'total':<26}{len(df):>4}")
    print(f"\nWrote {OUTPUT}")


if __name__ == "__main__":
    main()
