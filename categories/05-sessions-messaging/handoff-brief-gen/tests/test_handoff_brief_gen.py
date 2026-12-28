"""Tests for handoff-brief-gen plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import handoff_brief_gen as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_transcript() -> str:
    return (
        "[09:00] Alice: Goal is to restore checkout p95 latency below 400ms.\n"
        "[09:05] Bob: Currently draining the retry queue and monitoring shard 2.\n"
        "[09:10] Alice: Decided to pause the canary rollout until latency stabilizes.\n"
        "[09:12] Carol: Constraint: must not drop any pending payment webhooks.\n"
        "[09:15] Bob: Risk of timeout spike if traffic surges at noon.\n"
        "[09:18] Dave: Should we increase worker replicas before peak hours?\n"
        "[09:20] Alice: Next step Bob will verify queue depth by 2026-05-05.\n"
    )


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-handoff-brief-gen"
    assert manifest["slug"] == "handoff-brief-gen"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_build_handoff_brief_extracts_all_seven_sections() -> None:
    brief = mod.build_handoff_brief(transcript=_sample_transcript(), audience="incident", reference_date="2026-05-04")
    assert brief["goal"]
    assert brief["current_state"]
    assert brief["completed_decisions"]
    assert brief["constraints"]
    assert brief["open_questions"]
    assert brief["next_actions"]
    assert brief["risks"]
    assert brief["completeness"]["score"] >= 90
    assert brief["completeness"]["ready_for_handoff"] is True
    assert any(a["owner"] == "Bob" and a["due_hint"] == "2026-05-05" for a in brief["next_actions"])


def test_build_handoff_brief_from_messages_zh() -> None:
    msgs = [
        {"role": "lead", "content": "目标是今晚完成网关切换。"},
        {"role": "ops", "content": "目前灰度集群处于进行中状态。"},
        {"role": "dev", "content": "已定回滚预案，限制是不能影响账单服务。"},
        {"role": "lead", "content": "请李四明天完成压测验证。"},
    ]
    brief = mod.build_handoff_brief(messages=msgs, title="夜间交接")
    assert brief["goal"]
    assert brief["current_state"]
    assert brief["completed_decisions"]
    assert brief["constraints"]
    assert any(a["owner"] == "李四" for a in brief["next_actions"])


def test_score_brief_completeness_flags_gaps() -> None:
    sparse = {"goal": [{"text": "Ship v1"}], "next_actions": [{"text": "Do check", "owner": None, "due_hint": None}]}
    scored = mod.score_brief_completeness(sparse)
    assert scored["score"] < 50
    assert scored["ready_for_handoff"] is False
    assert "current_state" in scored["missing_sections"]
    assert "1_unassigned_next_action(s)" in scored["quality_gaps"]


def test_diff_handoff_briefs_tracks_deltas() -> None:
    prev = mod.build_handoff_brief(transcript=_sample_transcript())
    updated_text = _sample_transcript() + "\n[10:00] Alice: Decided to scale workers to 12 replicas.\n"
    curr = mod.build_handoff_brief(transcript=updated_text)
    delta = mod.diff_handoff_briefs(prev, curr)
    assert len(delta["deltas"]["completed_decisions"]["added"]) == 1
    assert delta["completeness_delta"] == 0


def test_render_handoff_brief_markdown_and_json() -> None:
    brief = mod.build_handoff_brief(transcript=_sample_transcript(), title="Night Shift")
    md = mod.render_handoff_brief(brief, fmt="markdown")
    assert "# Night Shift" in md["rendered"]
    assert "## Next Actions" in md["rendered"]
    assert "@Bob" in md["rendered"]

    js = mod.render_handoff_brief(brief, fmt="json")
    parsed = json.loads(js["rendered"])
    assert parsed["title"] == "Night Shift"


def test_generate_escalation_summary() -> None:
    esc = mod.generate_escalation_summary(transcript=_sample_transcript(), severity="high")
    assert esc["severity"] == "high"
    assert esc["risks"]
    assert esc["open_questions"]
    assert esc["immediate_actions"]
    assert len(esc["timeline"]) >= 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("build_handoff_brief", {})["ok"] is False
    assert mod.handle_tool("build_handoff_brief", {"transcript": "hi", "audience": "invalid"})["ok"] is False
    assert mod.handle_tool("render_handoff_brief", {"brief": {}, "fmt": "pdf"})["ok"] is False
    assert mod.handle_tool("generate_escalation_summary", {"transcript": "hi", "severity": "sev0"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "build_handoff_brief",
        "--args", json.dumps({"transcript": "Alice: Goal is uptime. Bob: Decided to freeze deploys."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["completed_decisions"]
