"""Tests for sbom-vuln-triage plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_MANIFEST_KEYS = {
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


def test_manifest_contract():
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == PLUGIN_ID == "superai-sbom-vuln-triage"
    assert manifest["slug"] == "sbom-vuln-triage"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["version"] == "1.0.0"
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://superai.fan/plugins/sbom-vuln-triage"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_evaluate_vex_statements_resolution_and_conflicts():
    res = handle_tool(
        "evaluate_vex_statements",
        {
            "statements": [
                {
                    "vuln_id": "cve-2026-0001",
                    "purl": "pkg:pypi/demo@1.0.0",
                    "status": "affected",
                    "action_statement": "Upgrade to 1.0.1",
                    "timestamp": "2026-01-01T00:00:00Z",
                },
                {
                    "vuln_id": "CVE-2026-0001",
                    "purl": "pkg:pypi/demo@1.0.0",
                    "status": "fixed",
                    "timestamp": "2026-01-10T00:00:00Z",
                },
                {
                    "vuln_id": "CVE-2026-0002",
                    "purl": "pkg:npm/lib@2.0.0",
                    "status": "not_affected",
                    "timestamp": "2026-01-05T00:00:00Z",
                },
            ]
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["valid"] is True
    assert data["resolved_count"] == 2
    assert data["conflict_count"] == 1
    assert data["warning_count"] >= 1
    assert data["status_counts"]["fixed"] == 1
    assert data["status_counts"]["not_affected"] == 1


def test_evaluate_vex_statements_rejects_invalid_entries():
    res = handle_tool(
        "evaluate_vex_statements",
        {
            "statements": [
                {"vuln_id": "", "purl": "pkg:pypi/a@1.0", "status": "bogus"},
                "not-a-dict",
            ]
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["valid"] is False
    assert data["rejected_count"] == 2
    assert data["error_count"] >= 3


def test_triage_sbom_advisories_merges_vex_and_reachability():
    res = handle_tool(
        "triage_sbom_advisories",
        {
            "components": [
                {"purl": "pkg:pypi/alpha@1.0.0"},
                {"purl": "pkg:pypi/beta@2.0.0"},
                {"purl": "pkg:pypi/gamma@3.0.0"},
            ],
            "advisories": [
                {"vuln_id": "CVE-2026-1001", "purl": "pkg:pypi/alpha@1.0.0", "severity": "critical"},
                {"vuln_id": "CVE-2026-1002", "purl": "pkg:pypi/beta@2.0.0", "severity": "high"},
                {"vuln_id": "CVE-2026-1003", "purl": "pkg:pypi/gamma@3.0.0", "severity": "medium"},
                {"vuln_id": "CVE-2026-1004", "purl": "pkg:pypi/absent@0.1.0", "severity": "low"},
            ],
            "vex_statements": [
                {
                    "vuln_id": "CVE-2026-1002",
                    "purl": "pkg:pypi/beta@2.0.0",
                    "status": "not_affected",
                    "justification": "vulnerable_code_not_in_execute_path",
                    "timestamp": "2026-01-12T00:00:00Z",
                }
            ],
            "reachability": [
                {"vuln_id": "CVE-2026-1003", "purl": "pkg:pypi/gamma@3.0.0", "status": "unreachable"}
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["bucket_counts"] == {"actionable": 1, "monitor": 0, "suppressed": 3}
    assert data["actionable"][0]["vuln_id"] == "CVE-2026-1001"
    assert data["risk_reduction_pct"] > 50.0


def test_check_reachability_suppression_ratio():
    res = handle_tool(
        "check_reachability_suppression",
        {
            "advisories": [
                {"vuln_id": "CVE-2026-2001", "purl": "pkg:pypi/web@1.0", "affected_symbols": ["parse_header"]},
                {"vuln_id": "CVE-2026-2002", "purl": "pkg:pypi/web@1.0", "affected_symbols": ["legacy_dump"]},
                {"vuln_id": "CVE-2026-2003", "purl": "pkg:pypi/other@1.0", "affected_symbols": ["fn"]},
            ],
            "reachable_symbols": [
                {"purl": "pkg:pypi/web@1.0", "symbols": ["parse_header", "route_request"]}
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["counts"] == {"reachable": 1, "unreachable": 1, "unknown": 1}
    assert data["noise_reduction_ratio"] == round(1 / 3, 4)


def test_compute_sla_exposure_breach_and_compliance():
    res = handle_tool(
        "compute_sla_exposure",
        {
            "as_of": "2026-01-20",
            "findings": [
                {
                    "vuln_id": "CVE-2026-3001",
                    "purl": "pkg:pypi/a@1.0",
                    "severity": "critical",
                    "published_at": "2026-01-01",
                    "triage_status": "actionable",
                },
                {
                    "vuln_id": "CVE-2026-3002",
                    "purl": "pkg:pypi/b@1.0",
                    "severity": "high",
                    "published_at": "2026-01-07",
                    "triage_status": "actionable",
                },
                {
                    "vuln_id": "CVE-2026-3003",
                    "purl": "pkg:pypi/c@1.0",
                    "severity": "low",
                    "published_at": "2025-01-01",
                    "triage_status": "suppressed",
                },
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["active_count"] == 2
    assert data["skipped_suppressed"] == 1
    assert data["breached_count"] == 1
    assert data["due_soon_count"] == 1
    assert data["max_overdue_days"] == 12
    assert data["sla_compliance_pct"] == 50.0


def test_generate_vex_template_output():
    res = handle_tool(
        "generate_vex_template",
        {
            "author": "appsec@example.org",
            "timestamp": "2026-02-01T12:00:00Z",
            "findings": [
                {"vuln_id": "CVE-2026-4001", "purl": "pkg:pypi/x@1.0", "status": "not_affected"},
                {"vuln_id": "CVE-2026-4002", "purl": "pkg:pypi/y@2.0", "status": "affected"},
            ],
        },
    )
    assert res["ok"] is True
    doc = res["result"]
    assert doc["statement_count"] == 2
    assert doc["author"] == "appsec@example.org"
    assert doc["@context"].startswith("https://example.org/")
    assert doc["statements"][0]["justification"] == "vulnerable_code_not_in_execute_path"
    assert "action_statement" in doc["statements"][1]


def test_error_handling_and_cli(capsys):
    assert handle_tool("nonexistent_tool", {})["ok"] is False
    assert handle_tool("compute_sla_exposure", {"findings": "bad"})["ok"] is False
    assert handle_tool("compute_sla_exposure", {"findings": [], "as_of": "not-a-date"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "evaluate_vex_statements", "--args", "{invalid"])
    assert rc == 1
    err = json.loads(capsys.readouterr().out)
    assert err["ok"] is False

    rc2 = main(["--tool", "generate_vex_template", "--args", '{"findings":[{"vuln_id":"CVE-2026-9999","purl":"pkg:pypi/z@1.0"}]}'])
    assert rc2 == 0
    ok_out = json.loads(capsys.readouterr().out)
    assert ok_out["ok"] is True
    assert ok_out["result"]["statement_count"] == 1
