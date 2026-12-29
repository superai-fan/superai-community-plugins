"""Tests for test-flake-triage plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import test_flake_triage as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-test-flake-triage"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_junit_xml_basic_and_rejects_doctype() -> None:
    xml = (
        '<testsuites><testsuite name="unit">'
        '<testcase classname="tests.test_api" name="test_ok" time="0.12"/>'
        '<testcase classname="tests.test_api" name="test_flaky" time="1.5">'
        '<failure message="Timeout waiting for worker">TimeoutError at line 42</failure>'
        '</testcase>'
        '<testcase classname="tests.test_api" name="test_skip" time="0.0"><skipped message="n/a"/></testcase>'
        '</testsuite></testsuites>'
    )
    out = mod.handle_tool("parse_junit_xml", {"xml_content": xml, "run_id": "ci-1"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "parse_junit_xml"
    summary = out["result"]["summary"]
    assert summary["total"] == 3
    assert summary["passed"] == 1
    assert summary["failed"] == 1
    assert summary["skipped"] == 1

    unsafe = '<!DOCTYPE foo [<!ENTITY xxe "bad">]><testsuite/>'
    assert mod.handle_tool("parse_junit_xml", {"xml_content": unsafe})["ok"] is False


def test_parse_pytest_report_json_and_text() -> None:
    payload = json.dumps({
        "tests": [
            {"nodeid": "tests/test_db.py::test_insert", "outcome": "passed", "call": {"duration": 0.2}},
            {
                "nodeid": "tests/test_db.py::test_lock",
                "outcome": "failed",
                "call": {"duration": 0.9, "crash": {"message": "database lock busy"}, "longrepr": "OperationalError: database lock busy"},
            },
        ]
    })
    json_out = mod.handle_tool("parse_pytest_report", {"report_content": payload, "run_id": "j1"})
    assert json_out["ok"] is True
    assert json_out["result"]["format"] == "pytest_json"
    assert json_out["result"]["summary"]["failed"] == 1

    text = (
        "tests/test_cache.py::test_hit PASSED (0.05s)\n"
        "tests/test_cache.py::test_stale FAILED (0.40s)\n"
        "___ tests/test_cache.py::test_stale ___\n"
        "AssertionError: stale cache entry leaked from previous test\n"
    )
    text_out = mod.handle_tool("parse_pytest_report", {"report_content": text, "format_hint": "text"})
    assert text_out["ok"] is True
    assert text_out["result"]["summary"]["passed"] == 1
    assert text_out["result"]["summary"]["failed"] == 1


def test_analyze_flakiness_detects_flip_entropy_and_quarantine() -> None:
    runs = [
        {"run_id": "r1", "cases": [
            {"test_id": "t_stable", "outcome": "passed", "duration": 0.1},
            {"test_id": "t_dead", "outcome": "failed", "duration": 0.2, "message": "bug"},
            {"test_id": "t_flake", "outcome": "passed", "duration": 0.1},
        ]},
        {"run_id": "r2", "cases": [
            {"test_id": "t_stable", "outcome": "passed", "duration": 0.1},
            {"test_id": "t_dead", "outcome": "failed", "duration": 0.2, "message": "bug"},
            {"test_id": "t_flake", "outcome": "failed", "duration": 0.5, "message": "Timeout waiting for event"},
        ]},
        {"run_id": "r3", "cases": [
            {"test_id": "t_stable", "outcome": "passed", "duration": 0.11},
            {"test_id": "t_dead", "outcome": "failed", "duration": 0.2, "message": "bug"},
            {"test_id": "t_flake", "outcome": "passed", "duration": 0.1},
        ]},
        {"run_id": "r4", "cases": [
            {"test_id": "t_stable", "outcome": "passed", "duration": 0.09},
            {"test_id": "t_dead", "outcome": "failed", "duration": 0.2, "message": "bug"},
            {"test_id": "t_flake", "outcome": "failed", "duration": 0.6, "message": "Timeout waiting for event"},
        ]},
    ]
    out = mod.handle_tool("analyze_flakiness", {"runs": runs})
    assert out["ok"] is True
    by_id = {t["test_id"]: t for t in out["result"]["tests"]}
    assert by_id["t_stable"]["classification"] == "stable_pass"
    assert by_id["t_dead"]["classification"] == "deterministic_fail"
    assert by_id["t_flake"]["classification"] == "intermittent_flake"
    assert by_id["t_flake"]["flip_rate"] == 1.0
    assert by_id["t_flake"]["failure_entropy"] == 1.0
    assert by_id["t_flake"]["remediation_category"] == "timing"
    assert by_id["t_flake"]["quarantine_candidate"] is True
    assert out["result"]["quarantine_candidates"][0]["test_id"] == "t_flake"


def test_duration_outlier_mad_zscore() -> None:
    runs = [
        {"run_id": f"r{i}", "cases": [{"test_id": "t_slow", "outcome": "passed", "duration": d}]}
        for i, d in enumerate([0.10, 0.11, 0.10, 0.09, 0.10, 2.50])
    ]
    res = mod.analyze_flakiness(runs)
    entry = res["tests"][0]
    assert entry["classification"] == "duration_unstable"
    assert entry["duration_stats"]["outliers"][0]["run_id"] == "r5"


def test_cluster_failures_normalizes_dynamic_tokens() -> None:
    failures = [
        {"test_id": "t1", "message": "TimeoutError after 5.2s at 0x7f1a2b at 2026-12-26T10:00:00Z"},
        {"test_id": "t2", "message": "TimeoutError after 8.9s at 0x9c3d4e at 2026-12-26T11:22:33Z"},
        {"test_id": "t3", "message": "AssertionError: unsorted response list order mismatch"},
    ]
    out = mod.handle_tool("cluster_failures", {"failures": failures, "similarity_threshold": 0.45})
    assert out["ok"] is True
    assert out["result"]["cluster_count"] == 2
    top = out["result"]["clusters"][0]
    assert top["count"] == 2
    assert top["remediation_category"] == "timing"


def test_recommend_remediation_returns_playbooks_and_clusters() -> None:
    runs = [
        {"run_id": "r1", "cases": [{"test_id": "t_state", "outcome": "passed", "duration": 0.1}]},
        {"run_id": "r2", "cases": [{"test_id": "t_state", "outcome": "failed", "duration": 0.2, "message": "duplicate key in global cache"}]},
        {"run_id": "r3", "cases": [{"test_id": "t_state", "outcome": "passed", "duration": 0.1}]},
    ]
    out = mod.handle_tool("recommend_remediation", {"runs": runs})
    assert out["ok"] is True
    data = out["result"]
    assert data["quarantine_count"] == 1
    assert data["recommendations"][0]["category"] == "state"
    assert len(data["recommendations"][0]["playbook"]) >= 2
    assert len(data["failure_clusters"]) == 1


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("parse_junit_xml", {"xml_content": "<bad"})["ok"] is False
    assert mod.handle_tool("parse_pytest_report", {"report_content": "{bad", "format_hint": "json"})["ok"] is False
    assert mod.handle_tool("analyze_flakiness", {"runs": []})["ok"] is False
    assert mod.handle_tool("cluster_failures", {"failures": "bad"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"report_content": "tests/test_a.py::test_ok PASSED (0.01s)\n"})
    assert mod.main(["--tool", "parse_pytest_report", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["summary"]["passed"] == 1
