"""Tests for summary-bullet-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import summary_bullet_qa as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-summary-bullet-qa"
    assert manifest["slug"] == "summary-bullet-qa"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_summary_bullets_high_fidelity_passes() -> None:
    src = (
        "Alice: Decided to adopt the v2 webhook schema with 35% smaller payloads.\n"
        "Bob: Will update migration docs by 2026-05-12.\n"
    )
    bullets = [
        "Decided to adopt the v2 webhook schema with 35% smaller payloads.",
        "Bob will update migration docs by 2026-05-12.",
    ]
    res = mod.audit_summary_bullets(src, bullets)
    assert res["passed"] is True
    assert res["precision_score"] == 100.0
    assert res["coverage_score"] == 100.0
    assert res["grade"] == "A"


def test_verify_numbers_and_dates_flags_mismatch() -> None:
    src = "Latency fell by 30% before 2026-06-01 with 12 active nodes."
    bullets = ["Latency fell by 55% before 2026-07-15 with 12 active nodes."]
    chk = mod.verify_numbers_and_dates(src, bullets)
    assert chk["all_verified"] is False
    assert chk["mismatch_count"] == 2
    bad_vals = {m["value"] for m in chk["mismatches"]}
    assert bad_vals == {"55%", "2026-07-15"}


def test_detect_omitted_items_finds_dropped_blocker_and_action() -> None:
    src = (
        "Alice: Decided to keep feature flag enabled.\n"
        "Carol: Blocked by pending security approval for billing service.\n"
        "Dave: Will run regression benchmarks tomorrow.\n"
    )
    bullets = ["Team decided to keep feature flag enabled."]
    om = mod.detect_omitted_items(src, bullets, coverage_threshold=0.4)
    assert om["key_item_count"] == 3
    assert om["omitted_count"] == 2
    kinds = {item["kind"] for item in om["omitted_items"]}
    assert kinds == {"blocker", "action"}


def test_check_bullet_redundancy() -> None:
    bullets = [
        "Team adopted the v2 API schema for billing.",
        "The team adopted v2 API schema for billing!",
        "Migration checklist is due on Friday.",
    ]
    red = mod.check_bullet_redundancy(bullets, similarity_threshold=0.65)
    assert red["redundant_pair_count"] == 1
    assert red["pairs"][0]["bullet_a"] == 1
    assert red["pairs"][0]["bullet_b"] == 2


def test_audit_flags_unsupported_bullet() -> None:
    src = "Alice: Discussed caching improvements for checkout."
    bullets = [
        "Discussed caching improvements for checkout.",
        "Quantum rockets launched toward Neptune in December.",
    ]
    res = mod.audit_summary_bullets(src, bullets)
    assert res["precision_score"] == 50.0
    assert res["bullet_results"][1]["status"] == "unsupported"
    assert res["passed"] is False


def test_render_summary_qa_report_markdown_and_json() -> None:
    audit = mod.audit_summary_bullets(
        "Alice: Decided to pause rollout by 2026-05-10.\nBob: Blocked by DNS propagation.",
        ["Rollout paused by 2026-05-19."],
    )
    md = mod.render_summary_qa_report(audit, fmt="markdown", title="Exec Summary QA")
    assert "# Exec Summary QA" in md["rendered"]
    assert "## Number / Date Mismatches" in md["rendered"]
    assert "## Omitted Key Items" in md["rendered"]

    js = mod.render_summary_qa_report(audit, fmt="json")
    assert json.loads(js["rendered"])["passed"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("audit_summary_bullets", {"source": " ", "summary_bullets": ["a"]})["ok"] is False
    assert mod.handle_tool("verify_numbers_and_dates", {"source": "x", "summary_bullets": []})["ok"] is False
    assert mod.handle_tool("render_summary_qa_report", {"audit": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "verify_numbers_and_dates",
        "--args", json.dumps({"source": "Saved 20% cost.", "summary_bullets": ["Saved 20% cost."]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["all_verified"] is True
