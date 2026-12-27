"""Tests for email-arc-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_arc_auditor as mod

VALID_CHAIN = "\n".join([
    "ARC-Seal: i=1; a=rsa-sha256; t=1700000001; cv=none; d=relay1.example.test; s=arc1; b=YWJj",
    "ARC-Message-Signature: i=1; a=rsa-sha256; d=relay1.example.test; s=arc1; h=from:to:subject; bh=ZGVm; b=Z2hp",
    "ARC-Authentication-Results: i=1; relay1.example.test; spf=pass; dkim=pass; dmarc=pass",
    "ARC-Seal: i=2; a=rsa-sha256; t=1700000002; cv=pass; d=list.example.test; s=arc2; b=amts",
    "ARC-Message-Signature: i=2; a=rsa-sha256; d=list.example.test; s=arc2; h=from:to:subject; bh=bW5v; b=cHFy",
    "ARC-Authentication-Results: i=2; list.example.test; spf=softfail; dkim=pass; dmarc=pass",
])

BROKEN_CHAIN = "\n".join([
    "ARC-Seal: i=1; a=rsa-sha256; cv=pass; d=relay1.example.test; s=arc1; b=YWJj",
    "ARC-Message-Signature: i=1; a=rsa-sha256; d=relay1.example.test; s=arc1; h=from:to; bh=ZGVm; b=Z2hp",
    "ARC-Authentication-Results: i=1; relay1.example.test; spf=pass; dkim=pass; dmarc=pass",
    "ARC-Seal: i=3; a=rsa-sha256; cv=fail; d=relay3.example.test; s=arc3; b=amts",
])


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-arc-auditor"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_parse_arc_chain_and_validate() -> None:
    parsed = mod.parse_arc_chain(VALID_CHAIN)
    assert parsed["instance_count"] == 2
    assert parsed["unassigned_headers"] == 0

    val = mod.validate_arc_chain(VALID_CHAIN)
    assert val["valid"] is True
    assert val["chain_status"] == "pass"


def test_validate_broken_arc_chain() -> None:
    val = mod.validate_arc_chain(BROKEN_CHAIN)
    assert val["valid"] is False
    codes = {i["code"] for i in val["issues"]}
    assert "non_contiguous_instances" in codes
    assert "invalid_initial_cv" in codes
    assert "missing_message_signature" in codes


def test_diagnose_forwarding_break() -> None:
    diag = mod.diagnose_forwarding_break(VALID_CHAIN)
    assert diag["break_detected"] is True
    assert diag["first_break_hop"] == 2
    assert diag["earliest_dmarc_pass_salvageable"] is True


def test_score_arc_trust() -> None:
    good = mod.score_arc_trust(VALID_CHAIN)
    assert good["score"] == 100
    assert good["band"] == "high"

    bad = mod.score_arc_trust(BROKEN_CHAIN)
    assert bad["score"] < good["score"]


def test_render_arc_markdown() -> None:
    md = mod.render_arc_markdown(VALID_CHAIN, title="ARC Report")
    assert "# ARC Report" in md["content"]
    assert "relay1.example.test" in md["content"]
    assert "softfail" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("parse_arc_chain", {"raw_headers": "   "})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "validate_arc_chain", "--args", json.dumps({"raw_headers": VALID_CHAIN})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
