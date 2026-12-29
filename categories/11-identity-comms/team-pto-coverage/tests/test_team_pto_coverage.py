"""Tests for team-pto-coverage plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import team_pto_coverage as mod


def _roster() -> list[dict]:
    return [
        {"name": "alice", "skills": ["db", "api"]},
        {"name": "bob", "skills": ["db", "api"]},
        {"name": "carol", "skills": ["api", "ui"]},
    ]


def _mins() -> dict[str, int]:
    return {"db": 1, "api": 2, "ui": 1}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-team-pto-coverage"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_analyze_daily_coverage() -> None:
    pto = [{"name": "alice", "start_date": "2026-12-28", "end_date": "2026-12-29"}]
    cov = mod.analyze_daily_coverage(_roster(), pto, _mins(), "2026-12-28", "2026-12-30")
    assert cov["days_checked"] == 3
    assert cov["all_covered"] is True
    assert cov["daily"][0]["coverage"]["db"] == 1
    assert cov["daily"][2]["coverage"]["db"] == 2


def test_detect_spof_dates_and_uncovered() -> None:
    pto = [
        {"name": "alice", "start_date": "2026-12-28", "end_date": "2026-12-28"},
        {"name": "bob", "start_date": "2026-12-28", "end_date": "2026-12-28"},
    ]
    res = mod.detect_spof_dates(_roster(), pto, _mins(), "2026-12-28", "2026-12-29")
    assert res["uncovered_count"] == 1
    assert res["uncovered_dates"][0]["skill"] == "db"
    assert res["spof_count"] >= 1


def test_plan_pto_approvals() -> None:
    pending = [
        {"id": "R1", "name": "alice", "start_date": "2026-12-28", "end_date": "2026-12-29", "priority": 2},
        {"id": "R2", "name": "bob", "start_date": "2026-12-28", "end_date": "2026-12-28", "priority": 1},
    ]
    plan = mod.plan_pto_approvals(_roster(), pending, _mins())
    assert plan["approved_count"] == 1
    assert plan["deferred_count"] == 1
    assert plan["approved"][0]["id"] == "R1"
    assert plan["deferred"][0]["id"] == "R2"


def test_compute_skill_buffer() -> None:
    buf = mod.compute_skill_buffer(_roster(), _mins())
    assert buf["skills"]["ui"]["tier"] == "fragile"
    assert buf["skills"]["db"]["tier"] == "thin"
    assert buf["skills"]["api"]["tier"] == "thin"


def test_render_coverage_markdown() -> None:
    pto = [{"name": "alice", "start_date": "2026-12-28", "end_date": "2026-12-28"}]
    md = mod.render_coverage_markdown(_roster(), pto, _mins(), "2026-12-28", "2026-12-29", title="Holiday Coverage")
    assert "# Holiday Coverage" in md["content"]
    assert "| 2026-12-28 |" in md["content"]
    assert "alice" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("analyze_daily_coverage", {"roster": _roster(), "approved_pto": [], "min_coverage": _mins(), "start_date": "2026-12-30", "end_date": "2026-12-28"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_skill_buffer", "--args", json.dumps({"roster": _roster(), "min_coverage": _mins()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["fragile_count"] == 1
