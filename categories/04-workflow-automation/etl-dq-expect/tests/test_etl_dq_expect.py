"""Tests for superai-etl-dq-expect."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import etl_dq_expect as mod  # noqa: E402


def _rows() -> list[dict]:
    return [
        {"id": 1, "status": "ok", "amount": 10.0, "code": "ORD-100", "ts": 1000},
        {"id": 2, "status": "ok", "amount": 25.5, "code": "ORD-101", "ts": 1010},
        {"id": 3, "status": "pending", "amount": 50.0, "code": "ORD-102", "ts": 1020},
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
    assert manifest["id"] == "superai-etl-dq-expect"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_evaluate_suite_pass_and_fail() -> None:
    suite = [
        {"type": "min_row_count", "value": 2},
        {"type": "unique", "column": "id"},
        {"type": "not_null", "column": "status"},
        {"type": "in_set", "column": "status", "values": ["ok", "pending"]},
        {"type": "between", "column": "amount", "min": 0, "max": 100},
        {"type": "regex_match", "column": "code", "pattern": r"ORD-\d{3}"},
    ]
    res = mod.handle_tool("evaluate_suite", {"rows": _rows(), "expectations": suite})
    assert res["ok"] is True
    assert res["result"]["passed"] is True

    bad_rows = _rows() + [{"id": 2, "status": "bad", "amount": 250.0, "code": "NOPE", "ts": 1025}]
    bad = mod.handle_tool("evaluate_suite", {"rows": bad_rows, "expectations": suite})
    assert bad["ok"] is True
    assert bad["result"]["failed_count"] >= 3


def test_profile_dataset_stats() -> None:
    rows = [{"id": 1, "val": 10}, {"id": 2, "val": None}, {"id": 3, "val": 30}]
    res = mod.handle_tool("profile_dataset", {"rows": rows})
    assert res["ok"] is True
    cols = res["result"]["columns"]
    assert cols["val"]["null_count"] == 1
    assert cols["val"]["mean"] == 20.0
    assert cols["id"]["unique_ratio"] == 1.0


def test_check_freshness() -> None:
    ok_res = mod.handle_tool("check_freshness", {"rows": _rows(), "timestamp_column": "ts", "now_ts": 1050, "max_age_sec": 60})
    assert ok_res["ok"] is True
    assert ok_res["result"]["fresh"] is True

    stale = mod.handle_tool("check_freshness", {"rows": _rows(), "timestamp_column": "ts", "now_ts": 2000, "max_age_sec": 60})
    assert stale["ok"] is True
    assert stale["result"]["fresh"] is False
    assert stale["result"]["breach_sec"] == 920.0


def test_score_quality_gate_critical_override() -> None:
    suite = [
        {"type": "not_null", "column": "id", "weight": 5.0},
        {"type": "between", "column": "amount", "min": 0, "max": 20, "severity": "critical", "weight": 1.0},
    ]
    res = mod.handle_tool("score_quality_gate", {"rows": _rows(), "expectations": suite, "pass_threshold": 80})
    assert res["ok"] is True
    assert res["result"]["critical_failure"] is True
    assert res["result"]["verdict"] == "fail"


def test_lint_expectation_suite() -> None:
    suite = [
        {"type": "unique", "column": "id"},
        {"type": "unique", "column": "id"},
        {"type": "max_null_rate", "column": "note", "max_rate": 0.8},
    ]
    res = mod.handle_tool("lint_expectation_suite", {"expectations": suite, "required_columns": ["id", "ts"]})
    assert res["ok"] is True
    assert res["result"]["finding_count"] >= 3


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("evaluate_suite", {"rows": [], "expectations": []})["ok"] is False
    assert mod.handle_tool("evaluate_suite", {"rows": _rows(), "expectations": [{"type": "bogus"}]})["ok"] is False
    assert mod.handle_tool("check_freshness", {"rows": _rows(), "timestamp_column": "ts", "now_ts": 100, "max_age_sec": -5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-etl-dq-expect"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"rows": _rows()})
    assert mod.main(["--tool", "profile_dataset", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "profile_dataset", "--args", "{bad"]) == 2
