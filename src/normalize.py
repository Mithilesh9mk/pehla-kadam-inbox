"""Add a normalized column to the inbox and show how often each text appears."""
import os
import re
import string
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
INBOX = ROOT / "data" / "support_messages_200.csv"
# Where saved results live. The Colab notebook points this at Google Drive.
OUTPUT_DIR = Path(os.environ.get("PK_OUTPUT_DIR") or ROOT / "output")
OUTPUT = OUTPUT_DIR / "normalized.csv"

PREFIXES = ["pls reply", "please help", "urgent", "hello sir", "hello", "hi", "sir", "bhai"]
SUFFIXES = ["asap", "thanks", "pls"]  # "!!" and "?" go with the rest of the punctuation

# Hinglish spellings -> the one form the rules and the similarity model see
VARIANTS = {"nhi": "nahi", "nai": "nahi", "kia": "kya", "chaiye": "chahiye",
            "paise": "paisa", "milegi": "milega"}

PREFIX_RE = re.compile(rf"^(?:(?:{'|'.join(PREFIXES)})\b\s*)+")
SUFFIX_RE = re.compile(rf"(?:\s*\b(?:{'|'.join(SUFFIXES)}))+$")
PUNCTUATION = str.maketrans(string.punctuation, " " * len(string.punctuation))


def normalize(message: str) -> str:
    words = message.lower().translate(PUNCTUATION).split()
    text = " ".join(VARIANTS.get(word, word) for word in words)
    core = SUFFIX_RE.sub("", PREFIX_RE.sub("", text)).strip()
    return core or text  # never return an empty string


def load_inbox() -> pd.DataFrame:
    df = pd.read_csv(INBOX)
    df["normalized"] = df["message"].map(normalize)
    return df


if __name__ == "__main__":
    df = load_inbox()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT, index=False)

    counts = df["normalized"].value_counts()
    print(f"{len(df)} messages, {len(counts)} unique normalized texts\n")
    for text, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        print(f"{count:>3}  {text}")
