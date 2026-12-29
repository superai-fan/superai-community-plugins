"""Tests for precommit-gatekeeper plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import precommit_gatekeeper as mod  # noqa: E402


def _synthetic_api_token() -> str:
    return "sk" + "-" + ("A1b2" * 7)


def _synthetic_key_header() -> str:
    return "-----" + "BEGIN " + "DEMO PRIVATE KEY-----"


def test_scan_staged_diff_detects_secrets_conflicts_and_whitespace():
    token = _synthetic_api_token()
    header = _synthetic_key_header()
    diff = (
        "diff --git a/src/cfg.py b/src/cfg.py\n"
        "--- a/src/cfg.py\n"
        "+++ b/src/cfg.py\n"
        "@@ -1,0 +1,4 @@\n"
        f"+TOKEN = '{token}'\n"
        f"+# {header}\n"
        "+<<<<<<< HEAD\n"
        "+value = 1   \n"
    )
    res = mod.scan_staged_diff(diff, fail_on_trailing_whitespace=False)
    rules = {v["rule"] for v in res["violations"]}
    assert "secret-api-prefix" in rules
    assert "secret-private-key-header" in rules
    assert "conflict-marker" in rules
    assert "trailing-whitespace" in rules
    assert res["blockers"] >= 3
    assert res["warnings"] == 1


def test_scan_staged_diff_sensitive_filename():
    env_file = ".e" + "nv"
    diff = f"diff --git a/{env_file} b/{env_file}\nnew file mode 100644\n+++ b/{env_file}\n@@ -0,0 +1,1 @@\n+FOO=bar\n"
    res = mod.scan_staged_diff(diff)
    assert any(v["rule"] == "sensitive-dotenv" for v in res["violations"])
    assert res["blockers"] >= 1


def test_check_staged_files_oversized_and_binary():
    files = [
        {"path": "assets/blob.bin", "size_bytes": 512},
        {"path": "data/huge.json", "size_bytes": 2_000_000},
        {"path": "src/ok.py", "size_bytes": 320, "content": "x = 1\n"},
    ]
    res = mod.check_staged_files(files, max_file_bytes=1024)
    rules = {v["rule"] for v in res["violations"]}
    assert "binary-extension" in rules
    assert "oversized-file" in rules
    assert res["files_checked"] == 3


def test_evaluate_precommit_gate_pass_and_block():
    clean = mod.evaluate_precommit_gate(
        diff="diff --git a/src/a.py b/src/a.py\n+++ b/src/a.py\n@@ -1,0 +1,1 @@\n+x = 1\n",
        files=[{"path": "src/a.py", "size_bytes": 128}],
    )
    assert clean["verdict"] == "pass"
    assert clean["exit_code"] == 0

    strict_ws = mod.evaluate_precommit_gate(
        diff="diff --git a/src/a.py b/src/a.py\n+++ b/src/a.py\n@@ -1,0 +1,1 @@\n+x = 1  \n",
        strict_warnings=True,
    )
    assert strict_ws["verdict"] == "block"
    assert strict_ws["exit_code"] == 1


def test_handle_tool_validation_errors():
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("scan_staged_diff", {})["ok"] is False
    assert mod.handle_tool("check_staged_files", {"files": "bad"})["ok"] is False
    assert mod.handle_tool("check_staged_files", {"files": [], "max_file_bytes": 0})["ok"] is False
    ok = mod.handle_tool("evaluate_precommit_gate", {"files": [{"path": "README.md", "size_bytes": 100}]})
    assert ok["ok"] is True
    assert ok["result"]["verdict"] == "pass"


def test_cli_main_and_manifest(capsys):
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-precommit-gatekeeper"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "evaluate_precommit_gate",
        "--args",
        json.dumps({"files": [{"path": "src/ok.py", "size_bytes": 42}]}),
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["verdict"] == "pass"

    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-precommit-gatekeeper"
    assert manifest["category"] == "Git 与代码评审"
    assert manifest["execution_mode"] == "local_bridge"
    assert len(manifest) == 14
