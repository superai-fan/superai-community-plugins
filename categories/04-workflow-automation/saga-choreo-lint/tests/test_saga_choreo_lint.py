"""Tests for superai-saga-choreo-lint."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import saga_choreo_lint as mod  # noqa: E402


def _clean_services() -> list[dict]:
    return [
        {"name": "orders", "emits": ["OrderCreated"], "listens": [], "mutates_state": True, "compensates_on": "OrderCancelled"},
        {"name": "billing", "emits": ["OrderPaid"], "listens": ["OrderCreated"], "mutates_state": True, "compensates_on": "RefundOrder"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-saga-choreo-lint"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_analyze_event_graph_orphans_and_cycles() -> None:
    services = [
        {"name": "a", "emits": ["E1", "Orphan"], "listens": ["E2"]},
        {"name": "b", "emits": ["E2"], "listens": ["E1", "Ghost"]},
    ]
    res = mod.handle_tool("analyze_event_graph", {"services": services})
    assert res["ok"] is True
    data = res["result"]
    assert data["orphan_events"] == ["Orphan"]
    assert data["unproduced_events"] == ["Ghost"]
    assert data["cycle_count"] >= 1


def test_check_compensation_gaps() -> None:
    services = [
        {"name": "s1", "mutates_state": True, "compensates_on": "Undo1"},
        {"name": "s2", "mutates_state": True},
    ]
    res = mod.handle_tool("check_compensation_gaps", {"services": services})
    assert res["ok"] is True
    assert res["result"]["missing_compensation_services"] == ["s2"]
    assert res["result"]["compensation_coverage"] == 0.5


def test_detect_subscriber_races() -> None:
    services = [
        {"name": "writer_a", "listens": ["OrderCreated"], "mutates_state": True, "shared_resource": "inventory"},
        {"name": "writer_b", "listens": ["OrderCreated"], "mutates_state": True, "shared_resource": "inventory"},
    ]
    res = mod.handle_tool("detect_subscriber_races", {"services": services})
    assert res["ok"] is True
    assert res["result"]["race_count"] == 1


def test_recommend_saga_style() -> None:
    small = mod.handle_tool("recommend_saga_style", {"services": _clean_services()})
    assert small["result"]["recommended_style"] == "choreography"

    cyclic = [
        {"name": "a", "emits": ["x"], "listens": ["y"]},
        {"name": "b", "emits": ["y"], "listens": ["x"]},
    ]
    big = mod.handle_tool("recommend_saga_style", {"services": cyclic})
    assert big["result"]["recommended_style"] == "orchestration"


def test_audit_saga_architecture() -> None:
    good = mod.handle_tool("audit_saga_architecture", {"services": _clean_services(), "terminal_events": ["OrderPaid"]})
    assert good["result"]["grade"] == "pass"

    bad = [
        {"name": "a", "emits": ["e1"], "listens": ["e2"], "mutates_state": True},
        {"name": "b", "emits": ["e2"], "listens": ["e1"], "mutates_state": True},
    ]
    res = mod.handle_tool("audit_saga_architecture", {"services": bad})
    assert res["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("analyze_event_graph", {"services": []})["ok"] is False
    assert mod.handle_tool("analyze_event_graph", {"services": [{"name": "x"}, {"name": "x"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-saga-choreo-lint"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"services": _clean_services()})
    assert mod.main(["--tool", "check_compensation_gaps", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "check_compensation_gaps", "--args", "{bad"]) == 2
