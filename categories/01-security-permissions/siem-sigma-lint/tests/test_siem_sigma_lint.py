"""Tests for siem-sigma-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import siem_sigma_lint as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_rule() -> dict:
    return {
        "title": "Suspicious Admin Role Grant",
        "id": "11111111-2222-3333-4444-555555555555",
        "status": "stable",
        "level": "high",
        "logsource": {"category": "audit", "service": "iam"},
        "detection": {
            "selection": {"action": "grant_role", "role|contains": "admin"},
            "filter": {"actor": "automation-bot"},
            "condition": "selection and not filter",
        },
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-siem-sigma-lint"
    assert manifest["slug"] == "siem-sigma-lint"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_lint_valid_sigma_rule_passes() -> None:
    res = mod.lint_sigma_rule(_sample_rule())
    assert res["verdict"] == "pass"
    assert res["score"] == 100


def test_lint_flags_bad_condition_and_modifiers() -> None:
    bad = {
        "title": "Broken",
        "id": "not-a-uuid",
        "status": "mystery",
        "level": "severe",
        "logsource": {"service": "app"},
        "detection": {
            "sel": {"msg|bogus": "x"},
            "condition": "sel and missing_sel",
        },
    }
    res = mod.lint_sigma_rule(bad)
    assert res["verdict"] == "fail"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"SIG-INVALID-UUID", "SIG-BAD-STATUS", "SIG-BAD-LEVEL", "SIG-UNKNOWN-SELECTION", "SIG-UNKNOWN-MODIFIER"} <= ids


def test_compile_condition_quantifiers() -> None:
    cc = mod.compile_condition("1 of sel_* and not filter", selections=["sel_a", "sel_b", "filter"])
    assert cc["valid"] is True
    assert set(cc["referenced"]) == {"sel_a", "sel_b", "filter"}


def test_match_events() -> None:
    events = [
        {"action": "grant_role", "role": "org_admin", "actor": "alice"},
        {"action": "grant_role", "role": "org_admin", "actor": "automation-bot"},
        {"action": "login", "role": "viewer", "actor": "bob"},
    ]
    res = mod.match_events(_sample_rule(), events)
    assert res["total_events"] == 3
    assert res["match_count"] == 1
    assert res["matches"][0]["index"] == 0


def test_evaluate_rule_fp_risk() -> None:
    noisy = {
        "title": "Noisy",
        "logsource": {},
        "detection": {
            "s1": {"msg|contains": "ab"},
            "s2": {"user": "*"},
            "condition": "s1 or s2",
        },
    }
    res = mod.evaluate_rule_fp_risk(noisy)
    assert res["fp_risk_tier"] == "high"
    assert len(res["drivers"]) >= 3

    clean = mod.evaluate_rule_fp_risk(_sample_rule())
    assert clean["fp_risk_tier"] == "low"


def test_batch_lint_rules() -> None:
    out = mod.handle_tool("batch_lint_rules", {"rules": [_sample_rule(), {"title": "Incomplete"}]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict_counts"]["pass"] == 1
    assert out["result"]["verdict_counts"]["fail"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compile_condition", {"condition": "(sel"})["ok"] is False
    assert mod.handle_tool("batch_lint_rules", {"rules": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    c_args = json.dumps({"condition": "a and not b", "selections": ["a", "b"]})
    assert mod.main(["--tool", "compile_condition", "--args", c_args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["valid"] is True
    assert mod.main(["--tool", "compile_condition", "--args", "{bad"]) == 2
