"""Tests for junit-trend-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import junit_trend_diff as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def _junit(items: list[tuple[str, str, float]]) -> str:
    body = []
    for name, out, dur in items:
        if out == "failed":
            body.append(f'<testcase classname="t" name="{name}" time="{dur}"><failure/></testcase>')
        elif out == "skipped":
            body.append(f'<testcase classname="t" name="{name}" time="{dur}"><skipped/></testcase>')
        else:
            body.append(f'<testcase classname="t" name="{name}" time="{dur}"/>')
    return f'<testsuite name="s">{"".join(body)}</testsuite>'


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-junit-trend-diff"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_run_xml_and_pytest_json() -> None:
    xml_out = mod.handle_tool("parse_run", {"content": _junit([("a", "passed", 0.1), ("b", "failed", 0.2)]), "run_id": "r1"})
    assert xml_out["ok"] is True
    assert xml_out["plugin_id"] == mod.PLUGIN_ID
    assert xml_out["result"]["summary"]["pass_rate_pct"] == 50.0

    js = json.dumps({"tests": [{"nodeid": "t::a", "outcome": "passed", "call": {"duration": 0.15}}]})
    js_out = mod.handle_tool("parse_run", {"content": js})
    assert js_out["ok"] is True
    assert js_out["result"]["format"] == "pytest_json"


def test_diff_runs_detects_broken_fixed_and_duration() -> None:
    base = _junit([("ok", "passed", 0.1), ("was_bad", "failed", 0.1), ("slow", "passed", 0.2), ("keep", "passed", 0.1)])
    cand = _junit([("ok", "failed", 0.1), ("was_bad", "passed", 0.1), ("slow", "passed", 0.8), ("added", "passed", 0.1)])
    out = mod.handle_tool("diff_runs", {"baseline": base, "candidate": cand})
    assert out["ok"] is True
    res = out["result"]
    assert res["newly_broken"] == ["t::ok"]
    assert res["newly_fixed"] == ["t::was_bad"]
    assert res["added_tests"] == ["t::added"]
    assert res["removed_tests"] == ["t::keep"]
    assert res["duration_regressions"][0]["test_id"] == "t::slow"


def test_compute_trend_slope_and_flapping() -> None:
    r1 = _junit([("a", "passed", 0.1), ("b", "failed", 0.1)])
    r2 = _junit([("a", "failed", 0.1), ("b", "passed", 0.1)])
    r3 = _junit([("a", "passed", 0.1), ("b", "passed", 0.1)])
    out = mod.handle_tool("compute_trend", {"runs": [r1, r2, r3]})
    assert out["ok"] is True
    res = out["result"]
    assert res["direction"] == "improving"
    assert res["flapping_tests"] == ["t::a", "t::b"]


def test_evaluate_release_gate_pass_warn_block() -> None:
    base = _junit([("a", "passed", 0.1), ("b", "passed", 0.1)])
    good = _junit([("a", "passed", 0.1), ("b", "passed", 0.1)])
    slow = _junit([("a", "passed", 0.5), ("b", "passed", 0.6)])
    bad = _junit([("a", "failed", 0.1), ("b", "passed", 0.1)])
    assert mod.evaluate_release_gate(base, good)["verdict"] == "pass"
    assert mod.evaluate_release_gate(base, slow, max_duration_regression_count=1)["verdict"] == "warn"
    assert mod.evaluate_release_gate(base, bad)["verdict"] == "block"


def test_rejects_doctype_xml_and_bad_inputs() -> None:
    unsafe = '<!DOCTYPE foo [<!ENTITY xxe "bad">]><testsuite/>'
    assert mod.handle_tool("parse_run", {"content": unsafe})["ok"] is False
    assert mod.handle_tool("compute_trend", {"runs": [unsafe]})["ok"] is False
    assert mod.handle_tool("parse_run", {"content": "plain text"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_find_duration_regressions_respects_thresholds() -> None:
    base = _junit([("fast", "passed", 0.01), ("real_slow", "passed", 1.0)])
    cand = _junit([("fast", "passed", 0.03), ("real_slow", "passed", 1.5)])
    out = mod.handle_tool("find_duration_regressions", {"baseline": base, "candidate": cand, "min_pct_increase": 25, "min_delta_s": 0.1})
    assert out["ok"] is True
    assert out["result"]["regression_count"] == 1
    assert out["result"]["regressions"][0]["test_id"] == "t::real_slow"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": _junit([("t1", "passed", 0.05)])})
    assert mod.main(["--tool", "parse_run", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["summary"]["passed"] == 1
