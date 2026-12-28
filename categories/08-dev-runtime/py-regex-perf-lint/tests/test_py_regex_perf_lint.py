"""Tests for py-regex-perf-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_regex_perf_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-regex-perf-lint"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_detects_nested_quantifier_and_overlap() -> None:
    nested = mod.handle_tool("audit_pattern", {"pattern": "(a+)+$"})
    assert nested["ok"] is True
    assert nested["plugin_id"] == mod.PLUGIN_ID
    assert nested["result"]["risk_level"] == "critical"
    assert any(f["code"] == "RX001" for f in nested["result"]["findings"])

    overlap = mod.handle_tool("audit_pattern", {"pattern": "(a|ab)+$"})
    assert any(f["code"] == "RX002" for f in overlap["result"]["findings"])


def test_detects_multiple_dotstars_and_inline_flag() -> None:
    out = mod.handle_tool("audit_pattern", {"pattern": "(?i)^.*foo.*bar$"})
    assert out["ok"] is True
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"RX003", "RX006"}.issubset(codes)


def test_safe_pattern_scores_zero() -> None:
    out = mod.handle_tool("audit_pattern", {"pattern": r"^[a-z0-9_-]{3,24}$"})
    assert out["ok"] is True
    assert out["result"]["risk_score"] == 0
    assert out["result"]["risk_level"] == "safe"


def test_audit_patterns_ranks_highest_risk_first() -> None:
    out = mod.handle_tool("audit_patterns", {"patterns": {"safe": r"^\d+$", "bad": "(a+)+$"}})
    assert out["ok"] is True
    assert out["result"]["high_risk_count"] == 1
    assert out["result"]["results"][0]["label"] == "bad"


def test_scan_python_source_extracts_re_literals() -> None:
    src = (
        "import re\n"
        "SAFE = re.compile(r'^[a-z]+$')\n"
        "BAD = re.search(r'(x+)+', 'xxx')\n"
    )
    out = mod.handle_tool("scan_python_source", {"source": src})
    assert out["ok"] is True
    assert out["result"]["pattern_count"] == 2
    assert out["result"]["high_risk_count"] == 1


def test_suggest_hardening_and_explain_rule() -> None:
    h = mod.handle_tool("suggest_hardening", {"pattern": ".*foo.*bar"})
    assert h["ok"] is True
    assert ".*?" in h["result"]["lazy_preview"]
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 7
    assert mod.handle_tool("explain_rule", {"code": "rx001"})["ok"] is True


def test_errors_and_cli(capsys) -> None:
    bad = mod.handle_tool("audit_pattern", {"pattern": "(unclosed"})
    assert bad["ok"] is True and bad["result"]["valid"] is False
    assert mod.handle_tool("audit_patterns", {"patterns": 123})["ok"] is False
    assert mod.handle_tool("scan_python_source", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("explain_rule", {"code": "RX999"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5
    assert mod.main(["--tool", "audit_pattern", "--args", json.dumps({"pattern": r"^\d+$"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["result"]["risk_level"] == "safe"
