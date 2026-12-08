"""The optional --llm-fallback, tested with a stand-in. No real call is ever made.

    python tests/test_llm_fallback.py
"""
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Runs run.py with Claude replaced by a stand-in that answers from the message text.
STAND_IN = '''
import runpy, sys
from types import SimpleNamespace as NS
sys.path.insert(0, "src")
import llm_fallback

def create(messages, **settings):
    text = messages[0]["content"]
    assert settings["model"] == llm_fallback.MODEL and "stop_messages" in settings["system"]
    if "boom" in text:
        raise RuntimeError("secret-detail")
    answer = "nonsense" if "kite" in text else "login_issue"
    stop = "refusal" if "river" in text else "end_turn"
    return NS(stop_reason=stop, content=[NS(type="text", text=answer)])

def missing():
    raise ImportError("anthropic")

llm_fallback.make_client = missing if sys.argv[1] == "missing" else lambda: NS(messages=NS(create=create))
sys.argv = ["run.py", "--llm-fallback", "--add", sys.argv[2]]
runpy.run_path("run.py", run_name="__main__")
'''


def run(mode: str, rows: list[str]) -> tuple[str, dict, dict, str]:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        shutil.copytree(ROOT, project, ignore=shutil.ignore_patterns(".env", ".git", "output", "__pycache__"))
        (project / "batch.csv").write_text("message_id,received_at,message\n" + "".join(
            f"M9{i:02},2026-12-08 10:00,{text}\n" for i, text in enumerate(rows)))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SHEET_", "PK_", "ANTHROPIC_"))}
        result = subprocess.run([sys.executable, "-c", STAND_IN, mode, "batch.csv"],
                                cwd=project, capture_output=True, text=True, env=env)
        assert result.returncode == 0, result.stdout + result.stderr
        out = project / "output"
        read = lambda name: dict(row[:2] for row in list(csv.reader((out / name).open(encoding="utf-8")))[-len(rows):])
        cache = (out / "labels_cache.json").read_text(encoding="utf-8")
        return result.stdout, read("output.csv"), read("confidence.csv"), cache


def main() -> None:
    # "zzz" words match no rule and no example, so each of these is flagged "review"
    out, intent, how, cache = run("ok", ["zzz qqq", "zzz kite qqq", "zzz river qqq"])
    assert "1 of 3 review messages labelled by Claude" in out
    assert (intent["M900"], how["M900"]) == ("login_issue", "llm")
    assert how["M901"] == how["M902"] == "review"  # a bad answer or a refusal keeps the best guess
    assert json.loads(cache)["labels"]["zzz qqq"][1] == "review"  # Claude's answer is not cached
    print("ok  only valid answers are used, and they are not cached")

    out, intent, how, _ = run("missing", ["zzz qqq"])
    assert "pip install anthropic" in out and how["M900"] == "review"
    out, intent, how, _ = run("ok", ["zzz boom qqq"])
    assert "stopped (RuntimeError)" in out and "secret-detail" not in out and how["M900"] == "review"
    print("ok  a missing package or a failed call never fails the run")


if __name__ == "__main__":
    main()
