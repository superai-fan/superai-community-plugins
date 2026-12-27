"""Tests for cot-step-verifier plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cot_step_verifier as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cot-step-verifier"
    assert manifest["slug"] == "cot-step-verifier"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/cot-step-verifier"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_check_equations_safe_ast() -> None:
    res = mod.check_equations("First 4 * 25 = 100. Second 100 + 15 = 120.")
    assert res["equation_count"] == 2
    assert res["mismatch_count"] == 1
    assert res["equations"][0]["valid"] is True
    assert res["equations"][1]["computed"] == 115.0


def test_verify_trace_clean() -> None:
    steps = [
        {"id": "s1", "text": "Compute subtotal: 20 * 3 = 60."},
        {"id": "s2", "text": "Therefore total is 60 + 5 = 65.", "depends_on": ["s1"], "is_conclusion": True},
    ]
    res = mod.verify_trace(steps)
    assert res["valid"] is True
    assert res["error_count"] == 0
    assert res["has_conclusion"] is True


def test_verify_trace_flags_math_units_refs_and_dups() -> None:
    steps = [
        {"id": "s1", "text": "10ms + 5gb = 15", "depends_on": ["s2"]},
        {"id": "s2", "text": "Check 2 + 2 = 5.", "depends_on": ["ghost"]},
        {"id": "s3", "text": "Check 2 + 2 = 5."},
    ]
    res = mod.verify_trace(steps)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"arithmetic_mismatch", "mixed_unit_families", "forward_reference", "missing_premise", "duplicate_step", "missing_conclusion"} <= codes


def test_detect_circular_self_ref() -> None:
    out = mod.detect_circular_steps([{"id": "a", "text": "loop", "depends_on": ["a"]}])
    assert out["bad_reference_count"] == 1
    assert out["bad_references"][0]["reason"] == "self_reference"


def test_audit_calibration_brier_and_ece() -> None:
    preds = [
        {"confidence": 0.9, "correct": False},
        {"confidence": 0.9, "correct": True},
        {"confidence": 0.8, "correct": False},
        {"confidence": 0.2, "correct": False},
    ]
    cal = mod.audit_calibration(preds, num_bins=5)
    assert cal["overconfidence_gap"] > 0.3
    assert cal["brier_score"] > 0.2
    assert cal["ece"] > 0.2


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("check_equations", {"text": "2 * 3 = 6"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("verify_trace", {"steps": []})["ok"] is False
    assert mod.handle_tool("audit_calibration", {"predictions": [{"confidence": 1.5, "correct": True}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"text": "10 / 2 = 5"})
    assert mod.main(["--tool", "check_equations", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["all_valid"] is True
