"""Classify and draft NEW messages only, then append them. Saved rows are never changed.

A draft reply is written for the IDs in config/reply_ids.txt and for every message that is not
one of the 200 sample messages (M001 to M200).

    python run.py                     # new messages only
    python run.py --add batch.csv     # also take in the messages from another CSV
    python run.py --full              # reprocess everything and replace the saved rows
    python run.py --llm-fallback      # ask Claude about "review" rows (optional, costs money)
"""
import time

START = time.perf_counter()  # before the slow imports, so they are counted

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import pandas as pd  # noqa: E402

import llm_fallback  # noqa: E402
import sheets  # noqa: E402
from classify import classify_text, read_overrides  # noqa: E402
from normalize import INBOX, OUTPUT_DIR, ROOT, normalize  # noqa: E402
from replies import TEMPLATES, check_templates, detect_language, read_reply_ids  # noqa: E402

OUTPUT = sheets.OUTPUT
PROCESSED = OUTPUT_DIR / "processed_ids.txt"
CACHE = OUTPUT_DIR / "labels_cache.json"
RUN_LOG = OUTPUT_DIR / "run_log.csv"
SAMPLE_IDS = {f"M{n:03d}" for n in range(1, 201)}  # the given inbox: only the chosen 10 of these get a reply
CONFIDENCE = OUTPUT_DIR / "confidence.csv"  # rule / similar / review / override / llm per message
ADDED = OUTPUT_DIR / "added_messages.csv"  # every extra batch, so it is still known next time
INPUT_COLUMNS = ["message_id", "received_at", "message"]
# A cached label is only valid for the code and examples that produced it.
LABEL_SOURCES = ["src/normalize.py", "src/rules.py", "src/classify.py", "config/verified_examples.csv"]


def read_csv_messages(path) -> pd.DataFrame:
    name = Path(path).name
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    if list(df.columns) != INPUT_COLUMNS:
        sys.exit(f"{name} must have exactly the columns: {', '.join(INPUT_COLUMNS)}")
    if df[["message_id", "message"]].isna().any().any():
        sys.exit(f"{name} has a row with no message_id or no message")
    df["message_id"] = df["message_id"].str.strip()
    return df


def read_messages(add: str | None = None) -> pd.DataFrame:
    """The inbox, every batch added before, and the new file if one is given."""
    base = read_csv_messages(INBOX)
    extra = [read_csv_messages(path) for path in (ADDED if ADDED.exists() else None, add) if path]
    every = pd.concat([base, *extra], ignore_index=True).drop_duplicates(["message_id", "message"])
    clash = every.loc[every["message_id"].duplicated(), "message_id"]
    if len(clash):
        sys.exit(f"Same message_id used for two different messages: {', '.join(clash.head(10))}")
    if add:
        every[~every["message_id"].isin(base["message_id"])].to_csv(ADDED, index=False)
    every["normalized"] = every["message"].map(normalize)
    return every


def read_saved() -> pd.DataFrame:
    if not OUTPUT.exists():
        return pd.DataFrame(columns=sheets.COLUMNS)
    saved = pd.read_csv(OUTPUT, dtype=str, encoding="utf-8-sig").fillna("")
    if list(saved.columns) != sheets.COLUMNS:
        sys.exit(f"{OUTPUT.name} must have the columns {sheets.COLUMNS}")
    return saved


def processed_ids(saved: pd.DataFrame) -> set[str]:
    if saved.empty:  # nothing is saved, so nothing counts as done
        return set()
    recorded = set(PROCESSED.read_text(encoding="utf-8").split()) if PROCESSED.exists() else set()
    return recorded | set(saved["message_id"])


def label(new: pd.DataFrame, full: bool) -> list[tuple[str, str]]:
    """(intent, confidence) per row, classifying each distinct text only once."""
    fingerprint = hashlib.sha256(b"".join((ROOT / p).read_bytes() for p in LABEL_SOURCES)).hexdigest()
    cache = {}
    if CACHE.exists() and not full:
        stored = json.loads(CACHE.read_text(encoding="utf-8"))
        if stored.get("fingerprint") == fingerprint:
            cache = stored["labels"]
    for text in new["normalized"]:
        if text not in cache:
            cache[text] = list(classify_text(text)[:2])
    CACHE.write_text(json.dumps({"fingerprint": fingerprint, "labels": cache}, indent=1), encoding="utf-8")
    return [tuple(cache[text]) for text in new["normalized"]]


def save(rows: pd.DataFrame, full: bool) -> None:
    if full or not OUTPUT.exists():
        if OUTPUT.exists():
            backup = OUTPUT.with_name(f"output_before_full_{datetime.now():%Y%m%d_%H%M%S_%f}.csv")
            shutil.copy(OUTPUT, backup)
            print(f"Backed up the old rows to {backup.name}")
        rows.to_csv(OUTPUT, index=False)
    elif len(rows):
        if not OUTPUT.read_bytes().endswith(b"\n"):  # hand edits can drop the last newline
            with open(OUTPUT, "a", encoding="utf-8") as f:
                f.write("\n")
        rows.to_csv(OUTPUT, mode="a", header=False, index=False)


def log_run(new: int, skipped: int) -> float:
    seconds = time.perf_counter() - START
    row = pd.DataFrame([{"run_time": datetime.now().isoformat(timespec="seconds"),
                         "new_processed": new, "skipped": skipped,
                         "runtime_seconds": round(seconds, 2)}])
    row.to_csv(RUN_LOG, mode="a", header=not RUN_LOG.exists(), index=False)
    return seconds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help="reprocess everything from scratch")
    parser.add_argument("--add", metavar="CSV", help="extra messages: " + ",".join(INPUT_COLUMNS))
    parser.add_argument("--llm-fallback", action="store_true", help="ask Claude about review rows")
    args = parser.parse_args()
    full = args.full

    check_templates()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    inbox = read_messages(args.add)
    saved = read_saved()
    done = set() if full else processed_ids(saved)
    new = inbox[~inbox["message_id"].isin(done)]
    skipped = len(inbox) - len(new)

    # IDs are checked against everything known, then used for the new rows only
    known = set(inbox["message_id"]) | done
    overrides = read_overrides(known)
    reply_ids = set(read_reply_ids())
    if reply_ids - known:
        sys.exit(f"reply_ids.txt: no such message_id: {', '.join(sorted(reply_ids - known))}")

    labels = label(new, full)
    asked = {}  # answers from Claude: never cached, and only for new rows flagged "review"
    if args.llm_fallback:
        asked = llm_fallback.relabel(
            {i: m for i, m, (_, c) in zip(new["message_id"], new["message"], labels)
             if c == "review" and i not in overrides})

    rows, review, how = [], [], []
    for message_id, message, (intent, confidence) in zip(new["message_id"], new["message"], labels):
        if message_id in overrides:
            intent, confidence = overrides[message_id], "override"
        elif message_id in asked:
            intent, confidence = asked[message_id], "llm"
        elif confidence == "review":
            review.append(f"{message_id} ({intent}?)")
        wanted = message_id in reply_ids or message_id not in SAMPLE_IDS
        reply = TEMPLATES[intent][detect_language(message)] if wanted else ""
        rows.append({"message_id": message_id, "intent": intent, "draft_reply": reply})
        how.append({"message_id": message_id, "confidence": confidence})

    save(pd.DataFrame(rows, columns=sheets.COLUMNS), full)
    fresh = full or not CONFIDENCE.exists()
    pd.DataFrame(how, columns=["message_id", "confidence"]).to_csv(
        CONFIDENCE, mode="w" if fresh else "a", header=fresh, index=False)
    PROCESSED.write_text("".join(f"{i}\n" for i in sorted(done | set(new["message_id"]))), encoding="utf-8")

    print(f"{len(new)} new processed, {skipped} skipped as already done")
    if review:
        print(f"Needs human review: {', '.join(review)}")
    old = saved[saved["message_id"].isin(done)]
    stale = [r.message_id for r in old.itertuples()
             if overrides.get(r.message_id, r.intent) != r.intent
             or (r.message_id in reply_ids and not r.draft_reply)]
    if stale:
        print(f"New override or reply ID NOT applied to saved rows (needs --full): {', '.join(stale)}")

    if full:
        print("Note: rows already in the Google Sheet are never changed, even with --full.")
    sheets.sync()  # never raises: a Sheet problem must not fail the run

    seconds = log_run(len(new), skipped)
    print(f"Runtime: {seconds:.2f} s")


if __name__ == "__main__":
    main()
