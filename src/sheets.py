"""Add new rows from output.csv to a Google Sheet. Append only: nothing is ever cleared.

On your computer: sync() POSTs the rows to the Apps Script in apps_script/Code.gs,
using SHEET_WEBHOOK_URL and SHEET_TOKEN from .env.
In Colab: the notebook signs in with your Google account and calls append_new().
Setup for both: docs/sheet_setup.md

A Sheet problem never stops the pipeline, because output.csv is already saved.
"""
import hashlib
import json
import os
import urllib.error
import urllib.request

import pandas as pd
from dotenv import load_dotenv

from normalize import OUTPUT_DIR, ROOT

OUTPUT = OUTPUT_DIR / "output.csv"
PUSHED = OUTPUT_DIR / "sheet_pushed.json"  # which rows the sheet has already received
COLUMNS = ["message_id", "intent", "draft_reply"]
TIMEOUT_SECONDS = 60


def read_output(path=OUTPUT) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")


def append_new(tab, out: pd.DataFrame) -> tuple[int, int]:
    """For a gspread tab. Add the rows it does not have; return (added, already there)."""
    rows = [row for row in tab.get_all_values() if any(row)]
    if rows and rows[0][:len(COLUMNS)] != COLUMNS:  # never write into a tab that holds something else
        raise ValueError(f"The first tab '{tab.title}' has other data in it. Use an empty tab.")
    present = {row[0] for row in rows}
    new = out[~out["message_id"].isin(present)]
    values = ([] if rows else [COLUMNS]) + new[COLUMNS].values.tolist()
    if values:
        # INSERT_ROWS adds rows, so nothing already in the sheet can be written over
        tab.append_rows(values, value_input_option="RAW",
                        insert_data_option="INSERT_ROWS", table_range="A1")
    return len(new), len(out) - len(new)


def post(url: str, token: str, rows: list[dict]) -> dict:
    body = json.dumps({"token": token, "rows": rows}).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        text = response.read().decode("utf-8", "replace")
    try:
        answer = json.loads(text)
    except ValueError:
        raise RuntimeError("the web address did not reply like the script. Check SHEET_WEBHOOK_URL, "
                           "and that the deployment allows access to 'Anyone'") from None
    if not answer.get("ok"):
        raise RuntimeError(f"the script said: {answer.get('error')}")
    return answer


def send() -> None:
    load_dotenv(ROOT / ".env")
    settings = {name: os.getenv(name, "").strip() for name in ("SHEET_WEBHOOK_URL", "SHEET_TOKEN")}
    missing = [name for name, value in settings.items() if not value]
    if missing:
        print(f"Sheet: skipped ({' and '.join(missing)} not set in .env). Your rows are in output.csv.")
        return
    url, token = settings.values()

    # the record belongs to one web address, so a new sheet gets every row
    target = hashlib.sha256(url.encode()).hexdigest()
    record = json.loads(PUSHED.read_text(encoding="utf-8")) if PUSHED.exists() else {}
    sent = set(record.get("ids", [])) if record.get("target") == target else set()
    out = read_output()
    new = out[~out["message_id"].isin(sent)]
    if new.empty:
        print("Sheet: nothing new to send")
        return
    answer = post(url, token, new[COLUMNS].to_dict("records"))
    PUSHED.write_text(json.dumps({"target": target, "ids": sorted(sent | set(new["message_id"]))}),
                      encoding="utf-8")
    print(f"Sheet: added {answer['appended']} rows, {answer['skipped']} were already there")


def sync() -> None:
    """Send the rows not sent before. Reports problems instead of raising them."""
    try:
        send()
        return
    # the messages are built by hand so the secret web address is never printed
    except urllib.error.HTTPError as error:
        reason = f"the web address answered with error {error.code}"
    except urllib.error.URLError as error:
        reason = f"could not connect: {error.reason}"
    except RuntimeError as error:
        reason = str(error)
    except Exception as error:
        reason = f"unexpected {type(error).__name__}; check the values in .env"
    print(f"Sheet: NOT updated ({reason}). output.csv is saved; the next run will try again.")


if __name__ == "__main__":
    sync()
