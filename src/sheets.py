"""Add new rows from output.csv to a Google Sheet. Append only: nothing is ever cleared.

On your computer: sync() POSTs the rows to the Apps Script in apps_script/Code.gs,
using SHEET_WEBHOOK_URL and SHEET_TOKEN from .env.
In Colab: the notebook signs in with your Google account, reads new messages from your input
sheet with read_input(), and adds results to your output sheet with append_new().
Setup for both: docs/sheet_setup.md

A Sheet problem never stops the pipeline, because output.csv is already saved.
"""
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import pandas as pd
from dotenv import load_dotenv

from normalize import OUTPUT_DIR, ROOT

OUTPUT = OUTPUT_DIR / "output.csv"
PUSHED = OUTPUT_DIR / "sheet_pushed.json"  # which rows the sheet has already received
COLUMNS = ["message_id", "intent", "draft_reply"]
TIMEOUT_SECONDS = 60
INPUT_COLUMNS = ["message_id", "received_at", "message"]
DRIVE_FILES = "https://www.googleapis.com/drive/v3/files"
INDIA = timezone(timedelta(hours=5, minutes=30))
WHITE = {"red": 1, "green": 1, "blue": 1}
YELLOW = {"red": 1, "green": 0.95, "blue": 0.6}   # new
ORANGE = {"red": 1, "green": 0.78, "blue": 0.5}   # new and unsure: check first
HEADER = {"red": 0.1, "green": 0.27, "blue": 0.22}
WIDTHS = [110, 220, 640]


def read_output(path=OUTPUT) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")


def open_or_create(client, name: str, first_rows: list[list[str]]):
    """Your own spreadsheet with exactly this name, made if there is none. Returns (book, made)."""
    query = (f'name = "{name}" and mimeType = "application/vnd.google-apps.spreadsheet" '
             "and trashed = false and 'me' in owners")
    found = client.http_client.request("get", DRIVE_FILES, params={"q": query}).json()["files"]
    if len(found) > 1:
        raise ValueError(f"Your Drive has {len(found)} sheets called '{name}'. Rename the extra ones.")
    if found:
        return client.open_by_key(found[0]["id"]), False
    book = client.create(name)
    book.sheet1.append_rows(first_rows, value_input_option="RAW", table_range="A1")
    return book, True


def read_input(tab) -> pd.DataFrame:
    """The messages typed into the input sheet. Rows with no ID yet are left to number_rows()."""
    rows = tab.get_all_values()
    if not rows or [cell.strip() for cell in rows[0][:3]] != INPUT_COLUMNS:
        raise ValueError(f"The first row of the input sheet must be: {', '.join(INPUT_COLUMNS)}")
    messages, incomplete = [], []
    for number, row in enumerate(rows[1:], start=2):
        message_id, received_at, message = (list(row) + ["", "", ""])[:3]
        if message_id.strip() and message.strip():
            messages.append([message_id.strip(), received_at, message])
        elif message_id.strip():
            incomplete.append(number)
    if incomplete:
        print(f"Skipped input sheet rows with an ID but no message: {incomplete}")
    return pd.DataFrame(messages, columns=INPUT_COLUMNS)


def number_rows(tab, taken: set[str]) -> list[str]:
    """Write the next free ID into each input row that has a message but no ID.

    Only empty ID cells are written. `taken` holds the IDs already processed, so the ID of a
    deleted row is not given out again. Returns the new IDs.
    """
    rows = tab.get_all_values()
    if not rows or [cell.strip() for cell in rows[0][:3]] != INPUT_COLUMNS:
        return []  # read_input() reports a wrong first row
    used = taken | {row[0].strip() for row in rows[1:] if row}
    last = max([200] + [int(i[1:]) for i in used if re.fullmatch(r"M\d+", i)])  # M001-M200 are the sample
    cells, given = [], []
    for number, row in enumerate(rows[1:], start=2):
        message_id, _, message = (list(row) + ["", "", ""])[:3]
        if message.strip() and not message_id.strip():
            last += 1
            given.append(f"M{last:03d}")
            cells.append({"range": f"A{number}", "values": [[given[-1]]]})
    if cells:
        tab.batch_update(cells, value_input_option="RAW")
    return given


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


def ids_in(tab) -> set[str]:
    return {row[0] for row in tab.get_all_values()[1:] if row and row[0]}


def style_output(tab, before: set[str], unsure: set[str]) -> int | None:
    """Looks only: no value, column or row order is changed.

    Rows that were not in `before` are coloured, and older colours are cleared. If nothing
    is new, the colours from the last new batch stay. The first fill is left plain.
    Returns the sheet row number of the first coloured row.
    """
    values = tab.get_all_values()
    new = [i for i, row in enumerate(values) if i and row and row[0] and row[0] not in before]
    if not before:
        new = []

    def cells(first, last, **style):
        return {"repeatCell": {
            "range": {"sheetId": tab.id, "startRowIndex": first, "endRowIndex": last,
                      "startColumnIndex": 0, "endColumnIndex": len(COLUMNS)},
            "cell": {"userEnteredFormat": style},
            "fields": ",".join(f"userEnteredFormat.{name}" for name in style)}}

    requests = [
        {"updateSheetProperties": {"properties": {"sheetId": tab.id, "gridProperties": {"frozenRowCount": 1}},
                                   "fields": "gridProperties.frozenRowCount"}},
        cells(0, 1, backgroundColor=HEADER,
              textFormat={"bold": True, "foregroundColor": WHITE}),
        cells(1, len(values), verticalAlignment="TOP", wrapStrategy="WRAP"),
    ]
    requests += [{"updateDimensionProperties": {
        "range": {"sheetId": tab.id, "dimension": "COLUMNS", "startIndex": n, "endIndex": n + 1},
        "properties": {"pixelSize": width}, "fields": "pixelSize"}} for n, width in enumerate(WIDTHS)]
    if new:
        requests.append(cells(1, len(values), backgroundColor=WHITE))
        requests += [cells(i, i + 1, backgroundColor=ORANGE if values[i][0] in unsure else YELLOW) for i in new]
        note = (f"{len(new)} new rows added {datetime.now(INDIA):%d %b %Y, %H:%M} (India time), "
                f"starting at row {new[0] + 1}.\nYellow = new. Orange = new and unsure: check these first.")
        requests.append({"updateCells": {
            "range": {"sheetId": tab.id, "startRowIndex": 0, "endRowIndex": 1,
                      "startColumnIndex": 0, "endColumnIndex": 1},
            "rows": [{"values": [{"note": note}]}], "fields": "note"}})
    tab.spreadsheet.batch_update({"requests": requests})
    return new[0] + 1 if new else None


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
