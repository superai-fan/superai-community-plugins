"""Unit tests for quest-graph-lint."""

import pytest

from src.quest_graph_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_pacing,
    audit_quest_dag,
    check_item_softlocks,
    export_mermaid,
    handle_tool_call,
)


def _sample_quests() -> list[dict]:
    return [
        {"id": "q_intro", "title": "Arrival", "prereqs": [], "rewards_items": ["map"], "xp": 100, "minutes": 10},
        {"id": "q_smith", "title": "Forge Blade", "prereqs": ["q_intro"], "requires_items": ["map"], "rewards_items": ["sword"], "xp": 200, "minutes": 20},
        {"id": "q_side", "title": "Lost Cat", "prereqs": ["q_intro"], "type": "side", "rewards_items": ["trinket"], "xp": 50, "minutes": 8},
        {"id": "q_boss", "title": "Dragon Gate", "prereqs": ["q_smith"], "requires_items": ["sword"], "xp": 400, "minutes": 30},
        {"id": "q_end_a", "title": "Peace Ending", "prereqs": ["q_boss"], "is_ending": True, "xp": 500, "minutes": 15},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-quest-graph-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_quest_dag",
        "check_item_softlocks",
        "analyze_pacing",
        "export_mermaid",
    }


def test_audit_valid_quest_dag() -> None:
    res = audit_quest_dag(_sample_quests())
    assert res["valid"] is True
    assert res["roots"] == ["q_intro"]
    assert res["endings"] == ["q_end_a"]
    assert res["unreachable_endings"] == []
    assert res["cycles"] == []
    assert res["topological_order"][0] == "q_intro"
    assert res["topological_order"][-1] == "q_end_a"


def test_audit_detects_cycles_and_missing_prereqs() -> None:
    quests = [
        {"id": "a", "prereqs": ["b"]},
        {"id": "b", "prereqs": ["a"], "is_ending": True},
        {"id": "c", "prereqs": ["ghost"]},
    ]
    res = audit_quest_dag(quests)
    assert res["valid"] is False
    assert len(res["cycles"]) == 1
    assert res["missing_prereqs"] == [{"quest": "c", "missing_prereq": "ghost"}]
    assert res["unreachable_endings"] == ["b"]


def test_check_item_softlocks_clean_and_locked() -> None:
    clean = check_item_softlocks(_sample_quests())
    assert clean["softlock_free"] is True
    assert clean["unused_reward_items"] == ["trinket"]

    locked_quests = [
        {"id": "q1", "prereqs": [], "requires_items": ["gold_key"], "rewards_items": ["silver_key"]},
        {"id": "q2", "prereqs": [], "requires_items": ["silver_key"], "rewards_items": ["gold_key"]},
    ]
    locked = check_item_softlocks(locked_quests)
    assert locked["softlock_free"] is False
    assert set(locked["unobtainable_items"]) == {"gold_key", "silver_key"}


def test_analyze_pacing_critical_path_and_ratio() -> None:
    res = analyze_pacing(_sample_quests())
    assert res["critical_path"] == ["q_intro", "q_smith", "q_boss", "q_end_a"]
    assert res["critical_path_minutes"] == 75.0
    assert res["side_quest_ratio"] == 0.2
    assert res["max_depth"] == 3


def test_export_mermaid_syntax() -> None:
    res = export_mermaid(_sample_quests(), direction="TD", show_items=True)
    text = res["mermaid"]
    assert text.startswith("flowchart TD")
    assert "q_intro -->" in text
    assert '(["q_end_a: Peace Ending"])' in text
    assert '"sword"' in text


def test_any_prereqs_branching_reachability() -> None:
    quests = [
        {"id": "start", "prereqs": []},
        {"id": "path_a", "prereqs": ["start"]},
        {"id": "path_b", "prereqs": ["missing_node"]},
        {"id": "finale", "any_prereqs": ["path_a", "path_b"], "is_ending": True},
    ]
    res = audit_quest_dag(quests)
    assert "finale" not in res["unreachable_endings"]


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("audit_quest_dag", {"quests": _sample_quests()})
    assert out["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="non-empty"):
        audit_quest_dag([])
    with pytest.raises(ValueError, match="direction"):
        export_mermaid(_sample_quests(), direction="RL")
