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
        edited = first.replace(b"Noted, we will", b"EDITED BY HAND, we will")
        assert edited != first
        output.write_bytes(edited)
        with open(project / "data" / "support_messages_200.csv", "a", encoding="utf-8") as f:
            f.write("\nM201,2026-12-01 10:00,refund chahiye\n")
        assert "1 new processed, 200 skipped" in run(project)
        after = output.read_bytes()
        assert after.startswith(edited)
        assert after[len(edited):].split() == [b"M201,refund_request,"]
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
    assert FakeScript.received[1] == {"token": "t0ken", "rows": [
        {"message_id": "M900", "intent": "login_issue", "draft_reply": ""}]}
    print("ok  webhook: sends only rows not sent before")


if __name__ == "__main__":
    test_append_mode()
    test_colab_append()
    test_webhook()
