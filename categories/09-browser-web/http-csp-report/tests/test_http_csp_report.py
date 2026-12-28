"""Tests for superai-http-csp-report."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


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
    assert manifest["id"] == PLUGIN_ID == "superai-http-csp-report"
    assert manifest["slug"] == "http-csp-report"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_reporting_endpoints_valid_and_insecure() -> None:
    ok = handle_tool(
        "parse_reporting_endpoints",
        {"header": 'default="https://reports.example.com/ingest", csp="https://csp.example.com/v1"'},
    )
    assert ok["ok"] is True
    assert ok["result"]["valid"] is True
    assert ok["result"]["endpoint_count"] == 2

    bad = handle_tool("parse_reporting_endpoints", {"header": 'bad="http://reports.example.com/insecure"'})
    assert bad["ok"] is True
    assert bad["result"]["valid"] is False


def test_parse_legacy_report_to() -> None:
    hdr = json.dumps({"group": "nel-group", "max_age": 86400, "endpoints": [{"url": "https://reports.example.com/nel"}]})
    resp = handle_tool("parse_report_to", {"header": hdr})
    assert resp["ok"] is True
    assert resp["result"]["valid"] is True
    assert resp["result"]["group_count"] == 1
    assert len(resp["result"]["warnings"]) == 1


def test_audit_nel_policy_valid_and_dangling() -> None:
    ep = 'default="https://reports.example.com/v1"'
    good_nel = json.dumps({"report_to": "default", "max_age": 86400, "success_fraction": 0.01, "failure_fraction": 1.0})
    good = handle_tool("audit_nel_policy", {"nel": good_nel, "reporting_endpoints": ep})
    assert good["ok"] is True
    assert good["result"]["valid"] is True
    assert good["result"]["score"] == 100

    bad_nel = json.dumps({"report_to": "missing-grp", "max_age": -1, "success_fraction": 0.5, "failure_fraction": 2.0})
    bad = handle_tool("audit_nel_policy", {"nel": bad_nel, "reporting_endpoints": ep})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "dangling_report_to_ref" in codes
    assert "missing_or_invalid_max_age" in codes
    assert "high_success_fraction" in codes
    assert "invalid_fraction" in codes


def test_simulate_report_sampling() -> None:
    resp = handle_tool(
        "simulate_report_sampling",
        {
            "requests_per_day": 100_000,
            "error_rate": 0.02,
            "success_fraction": 0.01,
            "failure_fraction": 1.0,
            "avg_report_bytes": 512,
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["expected_failure_reports"] == 2000.0
    assert res["expected_success_reports"] == 980.0
    assert res["estimated_daily_kb"] == 1490.0


def test_reporting_audit_summary() -> None:
    resp = handle_tool(
        "reporting_audit_summary",
        {
            "reporting_endpoints": 'default="https://reports.example.com/v1"',
            "nel": json.dumps({"report_to": "default", "max_age": 86400, "failure_fraction": 1.0}),
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_invalid_nel_json_edge_case() -> None:
    resp = handle_tool("audit_nel_policy", {"nel": "{not-json"})
    assert resp["ok"] is True
    assert resp["result"]["valid"] is False
    assert resp["result"]["score"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("parse_reporting_endpoints", {"header": 42})["ok"] is False
    assert handle_tool("simulate_report_sampling", {"requests_per_day": 10, "error_rate": 1.5})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "parse_reporting_endpoints", "--args", json.dumps({"header": 'a="https://reports.example.com/a"'})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "parse_reporting_endpoints", "--args", "{bad"]) == 1
