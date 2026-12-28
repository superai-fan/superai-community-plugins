"""Tests for priority-q-sched plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import priority_q_sched as mod


def _sample_jobs() -> list[dict]:
    return [
        {"id": "g1", "tenant": "gold", "size": 10, "priority": 10},
        {"id": "g2", "tenant": "gold", "size": 10, "priority": 10},
        {"id": "g3", "tenant": "gold", "size": 10, "priority": 10},
        {"id": "f1", "tenant": "free", "size": 10, "priority": 1},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-priority-q-sched"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_simulate_drr_interleaves_tenants() -> None:
    res = mod.simulate_drr(_sample_jobs(), weights={"gold": 2, "free": 1}, base_quantum=10)
    assert res["job_count"] == 4
    assert res["dispatch"][0]["tenant"] == "free"


def test_simulate_wfq_virtual_finish_order() -> None:
    res = mod.simulate_wfq(_sample_jobs(), weights={"gold": 3, "free": 1})
    assert res["job_count"] == 4
    assert res["dispatch"][0]["tenant"] == "gold"
    assert res["jains_index"] == 1.0


def test_compute_jains_index() -> None:
    fair = mod.compute_jains_index({"a": 10, "b": 10, "c": 10})
    assert fair["jains_index"] == 1.0
    assert fair["status"] == "fair"

    skew = mod.compute_jains_index({"a": 100, "b": 1, "c": 1})
    assert skew["status"] == "skewed"


def test_detect_starvation_and_hoarding() -> None:
    dispatch = [
        {"tenant": "big", "size": 90, "wait": 0},
        {"tenant": "tiny", "size": 10, "wait": 90},
    ]
    st = mod.detect_starvation(dispatch, max_wait_threshold=50, hoard_share_pct=70)
    assert st["has_starvation"] is True
    assert st["has_hoarding"] is True


def test_compare_schedulers() -> None:
    cmp_res = mod.compare_schedulers(_sample_jobs(), weights={"gold": 2, "free": 1}, base_quantum=10)
    assert len(cmp_res["results"]) == 3


def test_invalid_quantum_rejected() -> None:
    assert mod.handle_tool("simulate_drr", {"jobs": _sample_jobs(), "base_quantum": 0})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"allocations": {"a": 5, "b": 5}})
    assert mod.main(["--tool", "compute_jains_index", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "simulate_wfq", "--args", "{bad"]) == 2
