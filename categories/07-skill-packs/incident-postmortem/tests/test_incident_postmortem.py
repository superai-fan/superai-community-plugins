"""Tests for incident-postmortem skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import incident_postmortem as mod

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


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-incident-postmortem"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: incident-postmortem" in skill
    assert "MTTD" in skill and "5-Whys" in skill


def test_parse_timeline_sorts_and_infers_milestones() -> None:
    raw = (
        "2026-12-01T10:15:00Z [mitigated] Rolled back config bundle\n"
        "2026-12-01T10:00:00Z Deploy started with faulty rate-limit flag\n"
        "2026-12-01T10:05:00Z Alert fired for 5xx spike\n"
        "2026-12-01T10:08:00Z On-call acknowledged page\n"
        "2026-12-01T10:30:00Z Error rate returned to baseline\n"
        "unstructured note line\n"
    )
    res = mod.parse_timeline(raw)
    assert res["event_count"] == 5
    assert res["events"][0]["timestamp"] == "2026-12-01T10:00:00Z"
    assert res["milestones"]["started"] == "2026-12-01T10:00:00Z"
    assert res["milestones"]["detected"] == "2026-12-01T10:05:00Z"
    assert res["milestones"]["acknowledged"] == "2026-12-01T10:08:00Z"
    assert res["milestones"]["mitigated"] == "2026-12-01T10:15:00Z"
    assert res["milestones"]["resolved"] == "2026-12-01T10:30:00Z"
    assert res["unparsed_lines"] == ["unstructured note line"]


def test_parse_timeline_hhmm_with_reference_date() -> None:
    res = mod.parse_timeline("09:00 [started] Outage began\n09:12 [resolved] Recovered\n", reference_date="2026-12-02")
    assert res["events"][0]["timestamp"] == "2026-12-02T09:00:00Z"
    assert res["events"][1]["timestamp"] == "2026-12-02T09:12:00Z"


def test_compute_metrics_and_sla_breach() -> None:
    res = mod.compute_metrics(
        milestones={
            "started": "2026-12-01T10:00:00Z",
            "detected": "2026-12-01T10:12:00Z",
            "acknowledged": "2026-12-01T10:18:00Z",
            "mitigated": "2026-12-01T10:45:00Z",
            "resolved": "2026-12-01T11:15:00Z",
        },
        severity="SEV1",
    )
    assert res["mttd_minutes"] == 12.0
    assert res["mtta_minutes"] == 6.0
    assert res["ttm_minutes"] == 45.0
    assert res["mttr_minutes"] == 63.0
    assert res["total_duration_minutes"] == 75.0
    assert res["target_checks"]["mttd_within_target"] is False
    assert res["sla_breached"] is True


def test_scaffold_five_whys_detects_category_and_blame() -> None:
    res = mod.scaffold_five_whys(
        summary="Bad rate-limit config caused checkout timeouts due to human error",
        whys=[
            "The new rate-limit setting was set to zero.",
            "Config validation did not reject zero values.",
            "Canary check did not exercise checkout bursts.",
        ],
    )
    assert res["root_cause_category"] == "configuration"
    assert res["completed_steps"] == 3
    assert res["blameless"] is False
    assert any(h["phrase"].lower() == "human error" for h in res["blame_findings"])


def test_validate_action_items_structured_and_markdown() -> None:
    items = [
        {
            "title": "Add schema guard for rate-limit configs",
            "owner": "@platform-sre",
            "priority": "P1",
            "due_date": "2026-12-20",
            "type": "prevent",
        },
        "- [ ] [detect] Add checkout 5xx burn-rate alert @obs-team P1 2026-12-01",
        {"title": "fix", "owner": "", "priority": "urgent", "due_date": "soon", "type": "other"},
    ]
    res = mod.validate_action_items(items, severity="SEV1", reference_date="2026-12-10")
    assert res["total"] == 3
    assert res["valid_count"] == 1
    assert res["overdue_count"] == 1
    assert "overdue" in res["items"][1]["issues"]
    assert "missing_owner" in res["items"][2]["issues"]


def test_render_postmortem_high_score_and_sections() -> None:
    out = mod.handle_tool(
        "render_postmortem",
        {
            "incident": {
                "id": "INC-2026-042",
                "title": "Checkout API latency spike",
                "severity": "SEV1",
                "date": "2026-12-01",
                "author": "@sre-lead",
                "services": ["checkout-api", "edge-proxy"],
                "impact": "12% of checkout calls returned 503 for 25 minutes.",
                "summary": "A misconfigured timeout rollout saturated worker pools.",
            },
            "timeline_text": (
                "2026-12-01T10:00:00Z [started] Timeout config rolled out\n"
                "2026-12-01T10:04:00Z [detected] Burn-rate alert paged on-call\n"
                "2026-12-01T10:07:00Z [acknowledged] Incident channel opened\n"
                "2026-12-01T10:25:00Z [mitigated] Config rolled back\n"
                "2026-12-01T10:32:00Z [resolved] Metrics returned to baseline\n"
            ),
            "whys": [
                "Worker threads blocked on an aggressive retry timeout.",
                "Schema checks lacked an upper bound for retry budget.",
                "Canary traffic did not simulate slow downstream responses.",
            ],
            "action_items": [
                {
                    "title": "Enforce retry budget schema bounds in CI",
                    "owner": "@platform-sre",
                    "priority": "P1",
                    "due_date": "2026-12-22",
                    "type": "prevent",
                }
            ],
            "went_well": ["Automated burn-rate alert fired within 4 minutes."],
            "lessons_learned": ["Always bound retry amplification relative to pool size."],
            "reference_date": "2026-12-10",
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_postmortem"
    res = out["result"]
    assert res["completeness_score"] == 100
    assert res["grade"] == "A"
    assert "# Postmortem: INC-2026-042" in res["markdown"]
    assert "## Root Cause Analysis (5-Whys)" in res["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("compute_metrics", {"severity": "SEV9"})["ok"] is False
    assert mod.handle_tool("scaffold_five_whys", {"summary": ""})["ok"] is False
    assert mod.handle_tool("validate_action_items", {"items": [], "reference_date": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "scaffold_five_whys", "--args", json.dumps({"summary": "OOM kill under traffic spike"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["root_cause_category"] == "capacity"
