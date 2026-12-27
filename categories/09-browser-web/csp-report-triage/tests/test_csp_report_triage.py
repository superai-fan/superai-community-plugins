"""Tests for csp-report-triage plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import csp_report_triage as mod

EXT_URI = "chrome-" + "extension://abcdef/inject.js"
SAMPLE_REPORTS = [
    {
        "csp-report": {
            "document-uri": "https://example.com/pricing",
            "effective-directive": "img-src",
            "violated-directive": "img-src 'self'",
            "blocked-uri": "https://cdn.example.com/hero.png",
            "disposition": "enforce",
        }
    },
    {
        "type": "csp-violation",
        "body": {
            "documentURL": "https://example.com/docs",
            "effectiveDirective": "img-src",
            "violatedDirective": "img-src",
            "blockedURL": "https://cdn.example.com/icon.png",
            "disposition": "report",
        },
    },
    {
        "type": "csp-violation",
        "body": {
            "documentURL": "https://example.com/docs",
            "effectiveDirective": "connect-src",
            "blockedURL": "https://api.example.com/events",
            "sourceFile": EXT_URI,
            "disposition": "enforce",
        },
    },
    {
        "csp-report": {
            "document-uri": "https://example.com/blog",
            "effective-directive": "style-src",
            "blocked-uri": "inline",
            "disposition": "enforce",
        }
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-csp-report-triage"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_csp_reports_dual_format_and_noise() -> None:
    res = mod.parse_csp_reports(SAMPLE_REPORTS)
    assert res["total_reports"] == 4
    assert res["noise_count"] == 1
    assert res["actionable_count"] == 3
    fmts = {r["format"] for r in res["reports"]}
    assert fmts == {"legacy", "reporting_api"}


def test_cluster_csp_violations_groups_by_origin() -> None:
    res = mod.cluster_csp_violations(SAMPLE_REPORTS, include_noise=True)
    assert res["cluster_count"] == 3
    assert res["actionable_cluster_count"] == 2
    assert res["noise_cluster_count"] == 1
    top = res["clusters"][0]
    assert top["directive"] == "img-src"
    assert top["blocked_origin"] == "https://cdn.example.com"
    assert top["count"] == 2
    assert top["affected_pages"] == 2


def test_triage_against_policy_covered_and_gaps() -> None:
    policy = "default-src 'self'; img-src 'self' https://cdn.example.com; style-src 'self' 'unsafe-inline'"
    tri = mod.triage_against_policy(policy, SAMPLE_REPORTS)
    assert tri["stale_covered_count"] == 2
    assert tri["missing_gap_count"] == 0
    assert tri["noise_cluster_count"] == 1
    assert len(tri["unsafe_policy_flags"]) == 1


def test_recommend_csp_diff_adds_https_and_flags_inline() -> None:
    policy = "default-src 'self'; img-src 'self'"
    rec = mod.recommend_csp_diff(policy, SAMPLE_REPORTS, ignore_extensions=True)
    assert rec["has_changes"] is True
    assert "https://cdn.example.com" in rec["recommended_policy"]
    assert "https://api.example.com" not in rec["recommended_policy"]
    assert any(m["blocked_origin"] == "inline" for m in rec["manual_review"])


def test_summarize_csp_health_metrics() -> None:
    summary = mod.summarize_csp_health(SAMPLE_REPORTS, policy="default-src 'self'")
    assert summary["total_reports"] == 4
    assert summary["noise_ratio_pct"] == 25.0
    assert summary["top_directives"][0]["directive"] == "img-src"
    assert summary["top_directives"][0]["count"] == 2
    assert summary["actions"]


def test_empty_reports_edge_case() -> None:
    res = mod.summarize_csp_health([])
    assert res["total_reports"] == 0
    assert res["noise_ratio_pct"] == 0.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_csp_reports", {"reports": "{bad"})["ok"] is False
    assert mod.handle_tool("triage_against_policy", {"policy": 123, "reports": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"reports": SAMPLE_REPORTS, "include_noise": False})
    assert mod.main(["--tool", "cluster_csp_violations", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["cluster_count"] == 2
