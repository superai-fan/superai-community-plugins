"""Tests for superai-saga-state-verify."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import saga_state_verify as mod  # noqa: E402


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
    assert manifest["id"] == "superai-saga-state-verify"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_verify_fsm_clean_and_defective() -> None:
    good = mod.handle_tool(
        "verify_fsm",
        {
            "initial": "init",
            "terminals": ["done"],
            "transitions": [{"from": "init", "to": "work"}, {"from": "work", "to": "done"}],
        },
    )
    assert good["ok"] is True
    assert good["result"]["valid"] is True

    bad = mod.handle_tool(
        "verify_fsm",
        {
            "states": ["orphan"],
            "initial": "init",
            "terminals": ["done"],
            "transitions": [
                {"from": "init", "to": "stuck"},
                {"from": "init", "to": "spin_a"},
                {"from": "spin_a", "to": "spin_b"},
                {"from": "spin_b", "to": "spin_a"},
            ],
        },
    )
    assert bad["result"]["valid"] is False
    assert bad["result"]["deadlock_states"] == ["stuck"]
    assert bad["result"]["unreachable_terminals"] == ["done"]
    assert set(bad["result"]["livelock_trap_states"]) == {"init", "spin_a", "spin_b"}


def test_find_trap_sccs() -> None:
    res = mod.handle_tool(
        "find_trap_sccs",
        {
            "initial": "start",
            "terminals": ["end"],
            "transitions": [
                {"from": "start", "to": "loop1"},
                {"from": "loop1", "to": "loop2"},
                {"from": "loop2", "to": "loop1"},
            ],
        },
    )
    assert res["result"]["trap_count"] == 1
    assert res["result"]["trap_sccs"] == [["loop1", "loop2"]]


def test_check_trace_invariant() -> None:
    tx = [
        {"from": "new", "to": "paid", "event": "pay"},
        {"from": "paid", "to": "shipped", "event": "ship"},
        {"from": "new", "to": "error", "event": "fail"},
    ]
    ok = mod.handle_tool("check_trace_invariant", {"initial": "new", "terminals": ["shipped"], "forbidden_states": ["error"], "transitions": tx, "events": ["pay", "ship"]})
    assert ok["result"]["passed"] is True

    bad = mod.handle_tool("check_trace_invariant", {"initial": "new", "terminals": ["shipped"], "forbidden_states": ["error"], "transitions": tx, "events": ["fail"]})
    assert bad["result"]["passed"] is False
    assert bad["result"]["forbidden_state_hit"] == "error"


def test_verify_petri_net() -> None:
    res = mod.handle_tool(
        "verify_petri_net",
        {
            "initial_marking": {"ready": 1},
            "transitions": [
                {"name": "start", "inputs": {"ready": 1}, "outputs": {"running": 1}},
                {"name": "finish", "inputs": {"running": 1}, "outputs": {"done": 1}},
            ],
            "target_place": "done",
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["bounded"] is True
    assert data["target_reachable"] is True
    assert data["deadlock_count"] == 1


def test_audit_fsm_readiness() -> None:
    good = mod.handle_tool("audit_fsm_readiness", {"initial": "a", "terminals": ["b"], "transitions": [{"from": "a", "to": "b"}]})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_fsm_readiness", {"initial": "a", "terminals": ["end"], "transitions": [{"from": "a", "to": "dead"}]})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("verify_fsm", {"initial": "", "terminals": [], "transitions": []})["ok"] is False
    assert mod.handle_tool("verify_petri_net", {"initial_marking": "bad", "transitions": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-saga-state-verify"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"initial": "a", "terminals": ["b"], "transitions": [{"from": "a", "to": "b"}]})
    assert mod.main(["--tool", "verify_fsm", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "verify_fsm", "--args", "{bad"]) == 2
