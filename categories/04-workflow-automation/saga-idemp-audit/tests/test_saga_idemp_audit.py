"""Tests for superai-saga-idemp-audit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import saga_idemp_audit as mod  # noqa: E402


def _good_steps() -> list[dict]:
    return [
        {"name": "reserve", "kind": "compensatable", "external_effect": True, "idempotency_key": True, "timeout_sec": 5, "compensation": {"name": "release", "idempotent": True}},
        {"name": "charge", "kind": "pivot", "external_effect": True, "idempotency_key": True, "timeout_sec": 10},
        {"name": "notify", "kind": "retriable", "external_effect": True, "idempotency_key": True, "timeout_sec": 3},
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
    assert manifest["id"] == "superai-saga-idemp-audit"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_check_step_ordering() -> None:
    assert mod.handle_tool("check_step_ordering", {"steps": _good_steps()})["result"]["valid_order"] is True
    bad = [{"name": "p", "kind": "pivot"}, {"name": "c", "kind": "compensatable"}]
    res = mod.handle_tool("check_step_ordering", {"steps": bad})
    assert res["result"]["valid_order"] is False
    assert res["result"]["violations"][0]["issue"] == "compensatable_after_pivot"


def test_audit_side_effects() -> None:
    res = mod.handle_tool("audit_side_effects", {"steps": [{"name": "pay", "kind": "pivot", "external_effect": True, "idempotency_key": False}]})
    assert res["ok"] is True
    assert res["result"]["idempotent_coverage"] == 0.0
    assert res["result"]["issue_count"] >= 1


def test_audit_compensations() -> None:
    steps = [
        {"name": "s1", "kind": "compensatable"},
        {"name": "s2", "kind": "compensatable", "compensation": {"name": "u2", "idempotent": False}},
    ]
    res = mod.handle_tool("audit_compensations", {"steps": steps})
    assert res["ok"] is True
    assert res["result"]["compensation_coverage"] == 0.5
    assert res["result"]["issue_count"] >= 2


def test_suggest_step_reorder() -> None:
    steps = [{"name": "r", "kind": "retriable"}, {"name": "p", "kind": "pivot"}, {"name": "c", "kind": "compensatable"}]
    res = mod.handle_tool("suggest_step_reorder", {"steps": steps})
    assert res["result"]["changed"] is True
    assert res["result"]["suggested_order"] == ["c", "p", "r"]


def test_score_saga_idempotency() -> None:
    assert mod.handle_tool("score_saga_idempotency", {"steps": _good_steps()})["result"]["grade"] == "pass"
    bad = [{"name": "p", "kind": "pivot", "external_effect": True}, {"name": "c", "kind": "compensatable", "external_effect": True}]
    assert mod.handle_tool("score_saga_idempotency", {"steps": bad})["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("check_step_ordering", {"steps": []})["ok"] is False
    assert mod.handle_tool("check_step_ordering", {"steps": [{"name": "x", "kind": "bogus"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-saga-idemp-audit"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"steps": _good_steps()})
    assert mod.main(["--tool", "score_saga_idempotency", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "score_saga_idempotency", "--args", "{bad"]) == 2
