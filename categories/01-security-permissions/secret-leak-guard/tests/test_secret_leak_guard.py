"""Tests for secret-leak-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import secret_leak_guard as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-secret-leak-guard"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["category"] == "安全与权限"
    assert manifest["zero_trust_verified"] is True


def test_scan_detects_synthetic_prefixes_in_diff() -> None:
    ai_tok = "sk" + "-" + "AbCdEfGhIjKlMnOpQrStUvWx"
    gh_tok = "ghp" + "_" + "1234567890abcdefghij123456"
    aws_tok = "AK" + "IA" + "0123456789ABCDEF"
    diff = f" context\n+api_key = {ai_tok}\n+token = {gh_tok}\n-old = {aws_tok}\n"
    res = mod.scan_secrets(diff)
    kinds = {f["kind"] for f in res["findings"]}
    assert {"ai_api_key", "github_token", "aws_access_key"}.issubset(kinds)
    assert res["risk_level"] == "critical"
    assert any(f["in_diff_addition"] for f in res["findings"])
    for f in res["findings"]:
        assert ai_tok not in f["preview"]
        assert gh_tok not in f["preview"]


def test_scan_detects_pem_and_high_entropy() -> None:
    pem = "-----BEGIN " + "DEMO PRIVATE KEY-----"
    rand = "q9Z2xK7mP4wL8vN3bT6yR1fH"
    res = mod.scan_secrets(f"{pem}\nX={rand}\n")
    kinds = {f["kind"] for f in res["findings"]}
    assert "private_key_header" in kinds
    assert "high_entropy_token" in kinds


def test_benign_text_and_uuid_are_ignored() -> None:
    text = "id = 123e4567-e89b-12d3-a456-426614174000\nname = some_normal_python_identifier_here\n"
    res = mod.scan_secrets(text)
    assert res["total_findings"] == 0
    assert res["risk_level"] == "none"


def test_redact_placeholder_and_mask_modes() -> None:
    tok = "sk" + "-" + "ZxCvBnMaSdFgHjKlQwErTyUi"
    src = f"use {tok} carefully"
    r1 = mod.redact_secrets(src, mode="placeholder")
    assert tok not in r1["redacted_text"]
    assert "[REDACTED:AI_API_KEY:" in r1["redacted_text"]
    assert r1["replacement_count"] == 1

    r2 = mod.redact_secrets(src, mode="mask")
    assert tok not in r2["redacted_text"]
    assert "sk-...yUi" in r2["redacted_text"]


def test_calculate_entropy_and_errors() -> None:
    low = mod.calculate_entropy("aaaaaaaaaaaa")
    assert low["entropy"] == 0.0
    assert low["classification"] == "low"
    high = mod.calculate_entropy("aB3$xK9!pQ2@mL7#zR4%")
    assert high["entropy"] > 4.0
    assert high["classification"] == "high"

    err_mode = mod.handle_tool("redact_secrets", {"text": "abc", "mode": "bad"})
    assert err_mode["ok"] is False
    err_ent = mod.handle_tool("scan_secrets", {"text": "abc", "entropy_threshold": -1})
    assert err_ent["ok"] is False


def test_handle_tool_and_cli(capsys) -> None:
    ok = mod.handle_tool("calculate_entropy", {"value": "hello"})
    assert ok["ok"] is True
    assert mod.main(["--list-tools"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["tools"]) == 3
    assert mod.main(["--tool", "redact_secrets", "--args", json.dumps({"text": "clean"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["result"]["replacement_count"] == 0
    assert mod.main(["--tool", "unknown"]) == 1
