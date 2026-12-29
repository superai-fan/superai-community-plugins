"""Tests for zero-trust-scanner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import zero_trust_scanner as mod


def test_manifest_is_valid_and_passes_policy() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-zero-trust-scanner"
    assert manifest["category"] == "安全与权限"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    res = mod.audit_manifest_policy(manifest, strict=True)
    assert res["passed"] is True
    assert res["violations"] == []


def test_scan_clean_python_source_passes() -> None:
    code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    res = mod.scan_python_source(code, filename="clean.py")
    assert res["verdict"] == "pass"
    assert res["total_findings"] == 0
    assert res["risk_score"] == 0


def test_scan_detects_dangerous_calls_and_imports() -> None:
    ev = "ev" + "al"
    sub = "sub" + "process"
    src = f"import {sub}\n" f"{sub}.Po" f"pen(['ls'])\n" f"{ev}('1+1')\n"
    res = mod.scan_python_source(src)
    rule_ids = {f["rule_id"] for f in res["findings"]}
    assert res["verdict"] == "block"
    assert "ZT-CALL-001" in rule_ids
    assert "ZT-IMP-001" in rule_ids
    assert "ZT-PROC-002" in rule_ids


def test_scan_detects_secret_and_sensitive_path() -> None:
    fake_tok = "sk" + "-" + "A" * 28
    sens = "." + "s" + "sh"
    src = f'TOKEN = "{fake_tok}"\nPATH = "{sens}/config"\n'
    res = mod.scan_python_source(src)
    rule_ids = {f["rule_id"] for f in res["findings"]}
    assert "ZT-SEC-001" in rule_ids
    assert "ZT-PATH-001" in rule_ids
    assert res["verdict"] == "block"


def test_scan_unicode_bidi_and_strip() -> None:
    bidi = chr(0x202E)
    zw = chr(0x200B)
    dirty = f"safe{bidi}evil{zw}end"
    res = mod.scan_unicode_text(dirty, strip_invisible=True)
    assert res["verdict"] == "block"
    assert res["total_findings"] == 2
    assert res["sanitized_text"] == "safeevilend"


def test_scan_syntax_error_and_silent_except() -> None:
    bad = "def oops(\n"
    res_bad = mod.scan_python_source(bad)
    assert any(f["rule_id"] == "ZT-SYNTAX-001" for f in res_bad["findings"])

    silent = "try:\n    x = 1\nexcept Exception:\n    pass\n"
    res_sil = mod.scan_python_source(silent)
    assert any(f["rule_id"] == "ZT-ERR-001" for f in res_sil["findings"])


def test_manifest_policy_rejects_leaks_and_wrong_license() -> None:
    bad_manifest = {
        "id": "superai-demo",
        "slug": "demo",
        "license": "GPL-3.0",
        "zero_trust_verified": False,
        "execution_mode": "invalid",
        "compat": ["mcp"],
        "homepage": "https://example.com/demo",
        "summary_en": "Path " + "C" + ":\\temp leaked",
    }
    res = mod.audit_manifest_policy(bad_manifest)
    assert res["passed"] is False
    ids = {v["rule_id"] for v in res["violations"]}
    assert {"ZT-MAN-003", "ZT-MAN-004", "ZT-MAN-005", "ZT-MAN-006", "ZT-MAN-007", "ZT-MAN-009"}.issubset(ids)


def test_handle_tool_and_cli(capsys) -> None:
    out = mod.handle_tool("scan_unicode_text", {"text": "ok"})
    assert out["ok"] is True
    assert out["result"]["verdict"] == "pass"
    err = mod.handle_tool("missing_tool", {})
    assert err["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "scan_python_source", "--args", json.dumps({"source": "a = 1"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert mod.main(["--tool", "scan_python_source", "--args", "{bad"]) == 2
