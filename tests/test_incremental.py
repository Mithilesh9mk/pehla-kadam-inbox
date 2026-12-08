"""Append mode must never redo or change saved rows.

    python tests/test_incremental.py

Runs on a temporary copy of the project with no .env, so it cannot touch your
output folder or your Google Sheet.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

import sheets  # noqa: E402


SETTINGS = ("SHEET_WEBHOOK_URL", "SHEET_TOKEN", "PK_OUTPUT_DIR")


def run(project: Path, *args: str, fails: bool = False, sheet: dict | None = None) -> str:
    env = {k: v for k, v in os.environ.items() if k not in SETTINGS} | (sheet or {})
    result = subprocess.run([sys.executable, str(project / "run.py"), *args],
                            capture_output=True, text=True, env=env)
    if fails:
        assert result.returncode != 0, result.stdout
        return result.stderr
    assert result.returncode == 0, result.stdout + result.stderr
    if not sheet:
        assert "Sheet: skipped" in result.stdout  # nothing is configured in the copy
    return result.stdout


def test_append_mode() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        shutil.copytree(ROOT, project, ignore=shutil.ignore_patterns(
            ".env", ".git", "output", "__pycache__"))
        output = project / "output" / "output.csv"

        assert "200 new processed, 0 skipped" in run(project)
        first = output.read_bytes()
        assert "0 new processed, 200 skipped" in run(project)
        assert output.read_bytes() == first
        print("ok  second run: 0 new, existing rows unchanged")

        (project / "output" / "processed_ids.txt").unlink()
        assert "0 new processed, 200 skipped" in run(project)
        assert output.read_bytes() == first
        print("ok  output.csv alone is enough to know what is done")

        # a hand-edited reply must survive, and one new message must add exactly one row
        edited = first.replace(b"You are unsubscribed", b"EDITED BY HAND")
        assert edited != first
        output.write_bytes(edited)
        with open(project / "data" / "support_messages_200.csv", "a", encoding="utf-8") as f:
            f.write("\nM201,2026-12-01 10:00,refund chahiye\n")
        assert "1 new processed, 200 skipped" in run(project)
        after = output.read_bytes()
        assert after.startswith(edited)
        assert after[len(edited):].startswith(b'M201,refund_request,"Message karne')
        assert len(after[len(edited):].splitlines()) == 1  # a new message gets a draft reply
        print("ok  new message appended, earlier rows byte-for-byte the same")

        batch = project / "batch.csv"
        batch.write_text("message_id,received_at,message\nM900,2026-12-02 10:00,otp nahi aaya\n")
        assert "1 new processed, 201 skipped" in run(project, "--add", str(batch))
        assert "0 new processed, 202 skipped" in run(project, "--add", str(batch))
        assert "0 new processed, 202 skipped" in run(project)  # the batch is remembered
        batch.write_text("message_id,received_at,message\nM001,2026-12-02 10:00,something else\n")
        assert "two different messages" in run(project, "--add", str(batch), fails=True)
        print("ok  --add appends a batch once and rejects a reused message_id")

        assert "202 new processed, 0 skipped" in run(project, "--full")
        assert b"EDITED BY HAND" not in output.read_bytes()
        assert list((project / "output").glob("output_before_full_*.csv"))
        print("ok  --full reprocesses everything and keeps a backup")

        log = pd.read_csv(project / "output" / "run_log.csv")
        assert list(log["new_processed"]) == [200, 0, 0, 1, 1, 0, 0, 202]
        assert list(log["skipped"]) == [0, 200, 200, 200, 201, 202, 202, 0]
        print("ok  every run is in run_log.csv")

        for address in ("http://127.0.0.1:9/secret-path", "not a web address"):
            out = run(project, sheet={"SHEET_WEBHOOK_URL": address, "SHEET_TOKEN": "t0ken"})
            assert "Sheet: NOT updated" in out and "Runtime:" in out
            assert "secret-path" not in out and "t0ken" not in out
        assert "SHEET_TOKEN not set" in run(project, sheet={"SHEET_WEBHOOK_URL": "http://127.0.0.1:9"})
        print("ok  a broken sheet setup never fails the run or prints the secret")


class FakeTab:
    """Has no clear() or update(), so any attempt to overwrite the sheet fails the test."""
    title = "Sheet1"

    def __init__(self):
        self.rows = []

    def get_all_values(self):
        return [list(row) for row in self.rows]

    def append_rows(self, values, **_):
        self.rows += [list(row) for row in values]

    id = 0

    @property
    def spreadsheet(self):
        return self

    def batch_update(self, body):
        self.requests = body["requests"]


def test_colab_append() -> None:
    tab = FakeTab()
    out = pd.DataFrame([["M001", "price_question", ""]], columns=sheets.COLUMNS)
    assert sheets.append_new(tab, out) == (1, 0)
    tab.rows[1][2] = "typed in the sheet"
    assert sheets.append_new(tab, out) == (0, 1)
    out.loc[1] = ["M002", "login_issue", ""]
    assert sheets.append_new(tab, out) == (1, 1)
    assert [row[0] for row in tab.rows] == ["message_id", "M001", "M002"]
    assert tab.rows[1][2] == "typed in the sheet"
    tab.rows = [["name", "phone"]]
    try:
        sheets.append_new(tab, out)
        raise AssertionError("wrote into a tab with other data")
    except ValueError:
        assert tab.rows == [["name", "phone"]]
    print("ok  Colab sheet: appends only missing rows, leaves other data alone")


def colours(tab) -> dict:
    """Sheet row number -> colour set by the last styling (header and white reset left out)."""
    found = {}
    for request in tab.requests:
        cell = request.get("repeatCell")
        if cell and cell["range"]["startRowIndex"]:
            colour = cell["cell"]["userEnteredFormat"].get("backgroundColor")
            if colour and colour != sheets.WHITE:
                found[cell["range"]["startRowIndex"] + 1] = colour
    return found


def test_colab_colours() -> None:
    tab = FakeTab()
    out = pd.DataFrame([["M001", "price_question", ""]], columns=sheets.COLUMNS)
    before = sheets.ids_in(tab)
    sheets.append_new(tab, out)
    assert sheets.style_output(tab, before, set()) is None and colours(tab) == {}  # first fill is plain
    out.loc[1] = ["M002", "login_issue", ""]
    out.loc[2] = ["M003", "login_issue", ""]
    before = sheets.ids_in(tab)
    sheets.append_new(tab, out)
    values = [list(row) for row in tab.rows]
    assert sheets.style_output(tab, before, {"M003"}) == 3
    assert colours(tab) == {3: sheets.YELLOW, 4: sheets.ORANGE} and tab.rows == values
    assert sheets.style_output(tab, sheets.ids_in(tab), set()) is None
    assert not any("updateCells" in r or "backgroundColor" in str(r) and r["repeatCell"]["range"]["startRowIndex"]
                   for r in tab.requests)  # nothing new: the last colours and note stay
    print("ok  output sheet: only new rows are coloured, values untouched")


class FakeDrive:
    """Just enough of gspread: find a sheet by name, make one, open one."""

    def __init__(self):
        self.books = {}  # id -> (name, tab)
        self.http_client = self

    def request(self, method, endpoint, params):
        assert method == "get" and "trashed = false" in params["q"] and "'me' in owners" in params["q"]
        found = [{"id": key} for key, (name, _) in self.books.items() if f'name = "{name}"' in params["q"]]
        return type("Response", (), {"json": lambda _: {"files": found}})()

    def open_by_key(self, key):
        return type("Book", (), {"sheet1": self.books[key][1], "url": f"fake://sheet/{key}"})()

    def create(self, name):
        key = str(len(self.books))
        self.books[key] = (name, FakeTab())
        return self.open_by_key(key)


def test_colab_input() -> None:
    drive = FakeDrive()
    starter = pd.read_csv(ROOT / "data" / "support_messages_200.csv", dtype=str)
    first = [list(starter.columns)] + starter.values.tolist()
    book, made = sheets.open_or_create(drive, "Input", first)
    assert made and sheets.read_input(book.sheet1).equals(starter)
    book, made = sheets.open_or_create(drive, "Input", first)
    assert not made and len(book.sheet1.rows) == 201  # found again, not filled twice
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        shutil.copytree(ROOT, project, ignore=shutil.ignore_patterns(".env", ".git", "output", "__pycache__"))
        batch = project / "from_sheet.csv"

        def pipeline() -> str:
            sheets.read_input(book.sheet1).to_csv(batch, index=False)
            return run(project, "--add", str(batch))

        assert "200 new processed, 0 skipped" in pipeline()
        assert "0 new processed, 200 skipped" in pipeline()
        book.sheet1.rows += [["", "", ""], ["M201", "2026-12-08 10:00", "refund chahiye"], ["M202", "", ""]]
        assert "1 new processed, 200 skipped" in pipeline()
        assert "0 new processed, 201 skipped" in pipeline()
    drive.create("Input")
    for bad in (lambda: sheets.open_or_create(drive, "Input", first),
                lambda: sheets.read_input(FakeTab())):
        try:
            bad()
            raise AssertionError("accepted two sheets with one name, or a sheet with no headings")
        except ValueError:
            pass
    print("ok  Colab input sheet: made once, only new messages are processed")


class FakeInput(FakeTab):
    """An input sheet that accepts single-cell writes in column A."""

    def batch_update(self, cells, **_):
        for cell in cells:
            row = self.rows[int(cell["range"].removeprefix("A")) - 1]
            assert not row[0].strip(), "wrote over an existing ID"
            row[0] = cell["values"][0][0]


def test_auto_ids() -> None:
    tab = FakeInput()
    tab.rows = [["message_id", "received_at", "message"], ["M001", "", "stop"], ["", "", "otp nahi aaya"],
                ["", "", ""], ["M207", "", "stop"], ["", "x", "refund chahiye"], ["", "x", ""]]
    assert sheets.number_rows(tab, {"M001", "M210"}) == ["M211", "M212"]  # never reuses a processed ID
    assert [row[0] for row in tab.rows[1:]] == ["M001", "M211", "", "M207", "M212", ""]
    assert sheets.number_rows(tab, set()) == []  # the IDs stay on the next run
    assert list(sheets.read_input(tab)["message_id"]) == ["M001", "M211", "M207", "M212"]
    tab.rows = [["message_id", "received_at", "message"], ["", "", "stop"]]
    assert sheets.number_rows(tab, set()) == ["M201"]
    tab.rows = [["name", "phone", "note"], ["", "", "keep"]]
    assert sheets.number_rows(tab, set()) == [] and tab.rows[1] == ["", "", "keep"]
    print("ok  input sheet: rows without an ID get the next free one, nothing else is written")


class FakeScript(BaseHTTPRequestHandler):
    """Answers like Apps Script: a POST is redirected, and the GET returns the result."""
    received: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.received.append(body)
        self.send_response(302)
        self.send_header("Location", "/result")
        self.end_headers()

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        count = len(self.received[-1]["rows"])
        self.wfile.write(json.dumps({"ok": True, "appended": count, "skipped": 0}).encode())

    def log_message(self, *args):
        pass


def test_webhook() -> None:
    server = HTTPServer(("127.0.0.1", 0), FakeScript)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        shutil.copytree(ROOT, project, ignore=shutil.ignore_patterns(
            ".env", ".git", "output", "__pycache__"))
        sheet = {"SHEET_WEBHOOK_URL": f"http://127.0.0.1:{server.server_port}/exec", "SHEET_TOKEN": "t0ken"}
        assert "added 200 rows" in run(project, sheet=sheet)
        assert "nothing new to send" in run(project, sheet=sheet)
        batch = project / "batch.csv"
        batch.write_text("message_id,received_at,message\nM900,2026-12-02 10:00,otp nahi aaya\n")
        assert "added 1 rows" in run(project, "--add", str(batch), sheet=sheet)
    server.shutdown()
    server.server_close()
    assert [len(body["rows"]) for body in FakeScript.received] == [200, 1]
    sent = FakeScript.received[1]["rows"][0]
    assert FakeScript.received[1]["token"] == "t0ken"
    assert (sent["message_id"], sent["intent"]) == ("M900", "login_issue")
    assert sent["draft_reply"].startswith("Login mein")  # a new message gets a draft reply
    print("ok  webhook: sends only rows not sent before")


if __name__ == "__main__":
    test_append_mode()
    test_colab_append()
    test_colab_input()
    test_auto_ids()
    test_colab_colours()
    test_webhook()
