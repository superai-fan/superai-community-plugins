"""Tests for superai-batch-retry-budget."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import batch_retry_budget as mod  # noqa: E402


def _jobs() -> list[dict]:
    return [
        {"id": "slow_loose", "release": 0, "duration": 4, "deadline": 15},
        {"id": "fast_urgent", "release": 0, "duration": 2, "deadline": 3},
        {"id": "mid", "release": 1, "duration": 3, "deadline": 7},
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
    assert manifest["id"] == "superai-batch-retry-budget"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_schedule_edf_meets_deadlines() -> None:
    res = mod.handle_tool("schedule_edf", {"jobs": _jobs(), "workers": 1})
    assert res["ok"] is True
    assert res["result"]["missed_count"] == 0
    assert res["result"]["schedule"][0]["id"] == "fast_urgent"


def test_schedule_llf_runs() -> None:
    res = mod.handle_tool("schedule_llf", {"jobs": _jobs(), "workers": 1})
    assert res["ok"] is True
    assert res["result"]["missed_count"] == 0
    assert res["result"]["policy"] == "llf"


def test_compare_schedulers_beats_fifo() -> None:
    res = mod.handle_tool("compare_schedulers", {"jobs": _jobs(), "workers": 1})
    assert res["ok"] is True
    data = res["result"]
    assert data["recommended"] in {"edf", "llf"}
    by_pol = {c["policy"]: c for c in data["comparison"]}
    assert by_pol["edf"]["missed_count"] < by_pol["fifo"]["missed_count"]


def test_check_schedulability() -> None:
    ok_res = mod.handle_tool("check_schedulability", {"jobs": _jobs(), "workers": 1})
    assert ok_res["ok"] is True
    assert ok_res["result"]["schedulable_bound"] is True

    bad_res = mod.handle_tool("check_schedulability", {"jobs": [{"id": "imp", "release": 0, "duration": 10, "deadline": 5}], "workers": 1})
    assert bad_res["result"]["schedulable_bound"] is False
    assert bad_res["result"]["infeasible_jobs"] == ["imp"]


def test_audit_batch_jobs() -> None:
    good = mod.handle_tool("audit_batch_jobs", {"jobs": _jobs(), "workers": 1})
    assert good["result"]["grade"] == "pass"

    bad = mod.handle_tool(
        "audit_batch_jobs",
        {"jobs": [{"id": "x", "release": 0, "duration": 10, "deadline": 4}, {"id": "y", "release": 0, "duration": 8, "deadline": 5}], "workers": 1},
    )
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("schedule_edf", {"jobs": []})["ok"] is False
    assert mod.handle_tool("schedule_edf", {"jobs": _jobs(), "workers": 0})["ok"] is False
    assert mod.handle_tool("schedule_llf", {"jobs": [{"id": "x", "duration": -2}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-batch-retry-budget"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"jobs": _jobs(), "workers": 1})
    assert mod.main(["--tool", "schedule_edf", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "schedule_edf", "--args", "{bad"]) == 2
