"""Tests for deadletter-triage plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import deadletter_triage as mod


def _sample_messages() -> list[dict]:
    return [
        {"id": "m1", "queue": "orders", "error": "timeout after 30s for order 1001", "status_code": 504, "age_min": 10},
        {"id": "m2", "queue": "orders", "error": "timeout after 30s for order 2002", "status_code": 504, "age_min": 45},
        {"id": "m3", "queue": "billing", "error": "JSONDecodeError: invalid payload", "status_code": 400, "age_min": 120},
        {"id": "m4", "queue": "notify", "error": "mystery downstream fault", "attempts": 2, "age_min": 2000},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-deadletter-triage"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_cluster_failures_normalizes_dynamic_tokens() -> None:
    res = mod.cluster_failures(_sample_messages())
    assert res["cluster_count"] == 3
    assert res["clusters"][0]["count"] == 2
    assert "<n>" in res["clusters"][0]["pattern"]


def test_classify_messages_separates_transient_and_poison() -> None:
    res = mod.classify_messages(_sample_messages())
    assert res["counts"] == {"transient": 2, "poison_pill": 1, "unknown": 1}


def test_compute_age_distribution() -> None:
    dist = mod.compute_age_distribution(_sample_messages())
    assert dist["age_buckets"] == {"lt_15m": 1, "15m_to_1h": 1, "1h_to_24h": 1, "gt_24h": 1}
    assert dist["by_queue"]["orders"] == 2
    assert dist["max_age_min"] == 2000.0


def test_plan_replay_batches_oldest_first() -> None:
    plan = mod.plan_replay_batches(_sample_messages(), batch_size=1, order="oldest_first")
    assert plan["replayable_count"] == 2
    assert plan["quarantined_count"] == 1
    assert plan["needs_review_count"] == 1
    assert plan["batch_count"] == 2
    assert plan["batches"][0]["message_ids"] == ["m2"]


def test_emit_triage_report_notes() -> None:
    rep = mod.emit_triage_report(_sample_messages(), batch_size=10)
    assert rep["total_messages"] == 4
    assert len(rep["recommendations"]) == 4


def test_repeated_exhaustion_marked_poison() -> None:
    cls = mod.classify_messages([{"id": "x", "error": "opaque error", "attempts": 10}])
    assert cls["counts"]["poison_pill"] == 1


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("plan_replay_batches", {"messages": [], "batch_size": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"messages": _sample_messages()})
    assert mod.main(["--tool", "cluster_failures", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "cluster_failures", "--args", "{bad"]) == 2
