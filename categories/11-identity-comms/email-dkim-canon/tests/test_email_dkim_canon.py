"""Tests for email-dkim-canon plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_dkim_canon as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-dkim-canon"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_canonicalize_headers_relaxed_vs_simple() -> None:
    raw = "From :   Alice <alice@example.com> \r\nSubject: Hello\r\n   World  \t!\r\n"
    rel = mod.canonicalize_headers(raw, mode="relaxed")
    assert rel["canonical_text"] == "from:Alice <alice@example.com>\r\nsubject:Hello World !\r\n"

    simp = mod.canonicalize_headers(raw, mode="simple")
    assert simp["canonical_text"].startswith("From :   Alice")


def test_canonicalize_body_modes_and_empty() -> None:
    assert mod.canonicalize_body("", mode="simple")["canonical_text"] == "\r\n"
    assert mod.canonicalize_body("", mode="relaxed")["canonical_text"] == ""
    body = "Hello   world \t\nSecond\t\tline  \n\n\n"
    rel = mod.canonicalize_body(body, mode="relaxed")
    assert rel["canonical_text"] == "Hello world\r\nSecond line\r\n"


def test_compute_body_hash_and_match() -> None:
    h1 = mod.compute_body_hash("Hello   world \r\n\r\n", mode="relaxed")
    h2 = mod.compute_body_hash("Hello world\n", mode="relaxed", expected_bh=h1["bh"])
    assert h2["matches_expected"] is True


def test_compare_body_drift_whitespace_and_footer() -> None:
    ws = mod.compare_body_drift("Hello world\r\n", "Hello   world \r\n", mode="relaxed")
    assert ws["bh_match"] is True
    assert ws["simple_bh_match"] is False

    ft = mod.compare_body_drift("Hello world\r\n", "Hello world\r\n-- \r\nUnsubscribe\r\n", mode="relaxed")
    assert ft["bh_match"] is False
    assert ft["diagnosis"] == "footer_or_lines_appended"


def test_render_canon_markdown() -> None:
    md = mod.render_canon_markdown("Hello\n", raw_headers="From: a@example.com\n", title="DKIM Debug")
    assert "# DKIM Debug" in md["content"]
    assert "bh=" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("canonicalize_body", {"body": "hi", "mode": "bad"})["ok"] is False
    assert mod.handle_tool("compute_body_hash", {"body": "hi", "algorithm": "md5"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_body_hash", "--args", json.dumps({"body": "Hello\r\n", "mode": "relaxed"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["bh"]) > 20
