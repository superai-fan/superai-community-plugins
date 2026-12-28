"""Tests for roster-fairness-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import roster_fairness_qa as mod


def _skewed() -> list[dict]:
    return [
        {"id": "s1", "date": "2026-12-01", "assignee": "alice"},
        {"id": "s2", "date": "2026-12-02", "assignee": "alice"},
        {"id": "s3", "date": "2026-12-03", "assignee": "alice"},
        {"id": "s4", "date": "2026-12-04", "assignee": "alice"},
        {"id": "s5", "date": "2026-12-05", "assignee": "alice"},  # sat
        {"id": "s6", "date": "2026-12-06", "assignee": "bob"},    # sun
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-roster-fairness-qa"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_gini_fairness_equal_and_skewed() -> None:
    eq = mod.compute_gini_fairness([
        {"assignee": "alice"}, {"assignee": "bob"}, {"assignee": "carol"},
    ])
    assert eq["gini"] == 0.0
    assert eq["jain_index"] == 1.0

    sk = mod.compute_gini_fairness(_skewed(), members=["alice", "bob", "carol"])
    assert sk["gini"] > 0.4
    assert sk["counts"]["carol"] == 0


def test_detect_consecutive_streaks() -> None:
    res = mod.detect_consecutive_streaks(_skewed(), max_streak_days=3)
    assert res["alert_count"] == 1
    assert res["streaks"][0]["assignee"] == "alice"
    assert res["streaks"][0]["days"] == 5


def test_audit_roster_equity_grade_and_holidays() -> None:
    res = mod.audit_roster_equity(_skewed(), members=["alice", "bob", "carol"], holidays=["2026-12-01"])
    assert res["grade"] in ("D", "F")
    assert res["holiday_counts"]["alice"] == 1
    assert res["idle_members"] == ["carol"]


def test_suggest_minimal_swaps_improves_gini() -> None:
    sug = mod.suggest_minimal_swaps(_skewed(), members=["alice", "bob", "carol"], max_swaps=5)
    assert sug["swap_count"] >= 2
    assert sug["after_gini"] < sug["before_gini"]


def test_render_fairness_markdown() -> None:
    md = mod.render_fairness_markdown(_skewed(), members=["alice", "bob", "carol"], title="Dec Roster")
    assert "# Dec Roster" in md["content"]
    assert "## Suggested Swaps" in md["content"]


def test_perfect_equity_grade_a() -> None:
    rows = [
        {"date": "2026-12-01", "assignee": "alice"},
        {"date": "2026-12-03", "assignee": "bob"},
    ]
    assert mod.audit_roster_equity(rows)["grade"] == "A"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("suggest_minimal_swaps", {"assignments": [], "max_swaps": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_gini_fairness", "--args", json.dumps({"assignments": _skewed()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["assignment_count"] == 6
