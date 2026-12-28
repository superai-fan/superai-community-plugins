"""Tests for line-ending-doctor."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import line_ending_doctor as doc  # noqa: E402


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == doc.PLUGIN_ID
    assert data["slug"] == "line-ending-doctor"
    assert data["category"] == "WSL 与 Windows 互操作"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    assert len(data) == 14


def test_audit_detects_bom_mixed_and_binary() -> None:
    bom_b64 = base64.b64encode(b"\xef\xbb\xbfline1\r\nline2\n").decode("ascii")
    bin_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00").decode("ascii")
    files = [
        {"path": "scripts/run.sh", "content": "#!/bin/sh\r\necho hi\r\n"},
        {"path": "docs/mixed.txt", "content_base64": bom_b64},
        {"path": "assets/icon.png", "content_base64": bin_b64},
    ]
    res = doc.handle_tool("audit_files", {"files": files})
    assert res["ok"] is True
    data = res["result"]
    assert data["file_count"] == 3
    assert data["bom_files"] == ["docs/mixed.txt"]
    assert data["mixed_eol_files"] == ["docs/mixed.txt"]
    assert data["style_counts"]["binary"] == 1
    assert data["style_counts"]["crlf"] == 1


def test_generate_editorconfig_and_gitattributes() -> None:
    res = doc.handle_tool("generate_config", {"target": "both", "default_eol": "lf", "indent_size": 2})
    assert res["ok"] is True
    cfgs = res["result"]["configs"]
    assert "end_of_line = lf" in cfgs["editorconfig"]
    assert "indent_size = 2" in cfgs["editorconfig"]
    assert "*.sh text eol=lf" in cfgs["gitattributes"]
    assert "*.bat text eol=crlf" in cfgs["gitattributes"]


def test_plan_normalization_extension_rules() -> None:
    bom_sh = base64.b64encode(b"\xef\xbb\xbfecho a\r\necho b").decode("ascii")
    files = [
        {"path": "tools/build.sh", "content_base64": bom_sh},
        {"path": "tools/setup.bat", "content": "@echo off\necho ok\n"},
        {"path": "clean.py", "content": "x = 1\n"},
        {"path": "img.bin", "content_base64": base64.b64encode(b"\x00\x01\x02").decode("ascii")},
    ]
    res = doc.handle_tool("plan_normalization", {"files": files, "include_normalized": True})
    assert res["ok"] is True
    plan = res["result"]
    assert plan["change_count"] == 2
    assert plan["unchanged_count"] == 1
    assert plan["skipped_count"] == 1

    sh_action = next(a for a in plan["actions"] if a["path"] == "tools/build.sh")
    assert "strip_utf8_bom" in sh_action["operations"]
    assert "add_final_newline" in sh_action["operations"]
    assert sh_action["normalized_content"] == "echo a\necho b\n"

    bat_action = next(a for a in plan["actions"] if a["path"] == "tools/setup.bat")
    assert bat_action["target_eol"] == "crlf"
    assert bat_action["normalized_content"] == "@echo off\r\necho ok\r\n"


def test_non_utf8_file_skipped_safely() -> None:
    raw = base64.b64encode(b"caf\xe9\r\n").decode("ascii")
    res = doc.handle_tool("plan_normalization", {"files": [{"path": "legacy.txt", "content_base64": raw}]})
    assert res["ok"] is True
    assert res["result"]["skipped_count"] == 1
    assert "non-utf8" in res["result"]["skipped"][0]["reason"]


def test_errors_and_unknown_tool() -> None:
    assert doc.handle_tool("unknown", {})["ok"] is False
    assert doc.handle_tool("audit_files", {"files": [{"path": "a.txt", "content_base64": "!!!"}]})["ok"] is False
    assert doc.handle_tool("generate_config", {"target": "xml"})["ok"] is False
    assert doc.handle_tool("plan_normalization", {"files": [{"path": "no-content"}]})["ok"] is False


def test_main_cli(capsys) -> None:
    assert doc.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == doc.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = doc.main(["--tool", "generate_config", "--args", json.dumps({"target": "editorconfig"})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert "root = true" in out["result"]["configs"]["editorconfig"]
