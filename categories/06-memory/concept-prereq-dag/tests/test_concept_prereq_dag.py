import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


CONCEPTS = [
    {"id": "arrays", "hours": 2},
    {"id": "hashing", "hours": 2, "prereqs": ["arrays"]},
    {"id": "trees", "hours": 3, "prereqs": ["arrays"]},
    {"id": "graphs", "hours": 4, "prereqs": ["trees", "hashing"]},
    {"id": "dp", "hours": 5, "prereqs": ["arrays"]},
]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-concept-prereq-dag"
    assert data["slug"] == "concept-prereq-dag"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_plan_study_path_minimal_subset():
    resp = handle_tool(
        "plan_study_path",
        {"concepts": CONCEPTS, "mastered_ids": ["arrays"], "target_ids": ["graphs"]},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_hours"] == 9.0
    assert set(res["ordered_ids"]) == {"hashing", "trees", "graphs"}
    assert res["ordered_ids"][-1] == "graphs"
    assert "dp" not in res["ordered_ids"]


def test_find_blocked_concepts():
    resp = handle_tool("find_blocked_concepts", {"concepts": CONCEPTS, "mastered_ids": ["arrays"]})
    assert resp["ok"] is True
    res = resp["result"]
    assert set(res["ready_now"]) == {"dp", "hashing", "trees"}
    assert [b["id"] for b in res["blocked"]] == ["graphs"]


def test_diagnose_knowledge_gaps_root_cause():
    scores = {"arrays": 0.9, "hashing": 0.85, "trees": 0.4, "graphs": 0.3, "dp": 0.8}
    resp = handle_tool("diagnose_knowledge_gaps", {"concepts": CONCEPTS, "scores": scores, "weak_threshold": 0.65})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["root_cause_ids"] == ["trees"]
    assert res["gaps"][0]["downstream_impact_count"] == 1


def test_schedule_study_plan_packs_sessions():
    resp = handle_tool(
        "schedule_study_plan",
        {"concepts": CONCEPTS, "mastered_ids": ["arrays"], "target_ids": ["graphs"], "hours_per_session": 5.0},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_hours"] == 9.0
    assert res["session_count"] == 2
    assert all(s["hours"] <= 5.0 for s in res["sessions"])


def test_audit_curriculum_dag_clean_and_broken():
    clean = handle_tool("audit_curriculum_dag", {"concepts": CONCEPTS})
    assert clean["ok"] is True
    assert clean["result"]["is_dag"] is True
    assert clean["result"]["health_score"] == 100
    assert clean["result"]["bottlenecks"][0]["id"] == "arrays"

    cyclic = [
        {"id": "x", "hours": 1, "prereqs": ["y"]},
        {"id": "y", "hours": 1, "prereqs": ["x", "ghost"]},
    ]
    bad = handle_tool("audit_curriculum_dag", {"concepts": cyclic})
    assert bad["ok"] is True
    assert bad["result"]["is_dag"] is False
    assert len(bad["result"]["missing_prereq_refs"]) == 1
    assert bad["result"]["health_score"] < 50


def test_plan_study_path_rejects_cycle():
    cyclic = [{"id": "x", "prereqs": ["y"]}, {"id": "y", "prereqs": ["x"]}]
    assert handle_tool("plan_study_path", {"concepts": cyclic})["ok"] is False


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("plan_study_path", {"concepts": []})["ok"] is False
    assert handle_tool("schedule_study_plan", {"concepts": CONCEPTS, "hours_per_session": 0})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "audit_curriculum_dag", "--args", json.dumps({"concepts": CONCEPTS})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "audit_curriculum_dag", "--args", "{bad"])
    assert rc_bad == 2
