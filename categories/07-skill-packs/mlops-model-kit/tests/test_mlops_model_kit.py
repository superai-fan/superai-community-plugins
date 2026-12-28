"""Tests for mlops-model-kit."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-mlops-model-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: mlops-model-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_feature_parity() -> None:
    good = handle_tool("audit_feature_parity", {
        "shared_transform_code": True,
        "parity_test_in_ci": True,
        "point_in_time_joins": True,
        "null_handling_matched": True,
        "max_skew_pct": 0.2,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_feature_parity", {"point_in_time_joins": False, "parity_test_in_ci": False, "max_skew_pct": 4.5})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_serving_rollout() -> None:
    good = handle_tool("audit_serving_rollout", {
        "artifact_digest_pinned": True,
        "shadow_deploy_completed": True,
        "canary_enabled": True,
        "instant_rollback_ready": True,
        "p95_latency_ms": 40,
        "latency_sla_ms": 100,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_serving_rollout", {"artifact_digest_pinned": False, "instant_rollback_ready": False, "p95_latency_ms": 150, "latency_sla_ms": 100})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_drift_and_monitoring() -> None:
    good = handle_tool("audit_drift_and_monitoring", {
        "feature_drift_monitor": True,
        "prediction_drift_monitor": True,
        "delayed_label_eval": True,
        "retrain_trigger_defined": True,
        "alert_owner": "ml-platform",
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_drift_and_monitoring", {"feature_drift_monitor": False, "prediction_drift_monitor": False, "alert_owner": ""})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_model_card() -> None:
    full = handle_tool("audit_model_card", {"sections_present": ["intended_use", "limitations", "eval_metrics", "slice_checks", "data_lineage", "owner"]})
    assert full["ok"] is True and full["result"]["status"] == "READY"
    assert full["result"]["completeness_pct"] == 100.0

    missing = handle_tool("audit_model_card", {"sections_present": ["intended_use"]})
    assert missing["ok"] is True and missing["result"]["status"] == "BLOCKED"


def test_render_mlops_review() -> None:
    rep = handle_tool("render_mlops_review", {
        "model_name": "fraud-v4",
        "parity": {"shared_transform_code": True, "parity_test_in_ci": True, "point_in_time_joins": True, "null_handling_matched": True, "max_skew_pct": 0.1},
        "rollout": {"artifact_digest_pinned": True, "shadow_deploy_completed": True, "canary_enabled": True, "instant_rollback_ready": True, "p95_latency_ms": 30, "latency_sla_ms": 80},
        "drift": {"feature_drift_monitor": True, "prediction_drift_monitor": True, "delayed_label_eval": True, "retrain_trigger_defined": True, "alert_owner": "risk-ml"},
        "card_sections": ["intended_use", "limitations", "eval_metrics", "slice_checks", "data_lineage", "owner"],
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_model_card", {"sections_present": "bad"})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"sections_present": ["intended_use", "limitations", "eval_metrics", "slice_checks", "data_lineage", "owner"]})
    assert main(["--tool", "audit_model_card", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_model_card", "--args", "{bad"]) == 2
