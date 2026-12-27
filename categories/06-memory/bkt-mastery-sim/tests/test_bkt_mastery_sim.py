import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-bkt-mastery-sim"
    assert data["slug"] == "bkt-mastery-sim"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_update_mastery_monotonic_on_correct_streak():
    resp = handle_tool(
        "update_mastery",
        {"responses": [1, 1, 1, 1, 1], "p_init": 0.2, "p_learn": 0.2, "p_guess": 0.2, "p_slip": 0.1, "mastery_threshold": 0.9},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["is_mastered"] is True
    assert res["first_mastery_step"] is not None
    vals = [t["p_mastery_after"] for t in res["trace"]]
    assert vals == sorted(vals)


def test_update_mastery_drops_after_error():
    resp = handle_tool(
        "update_mastery",
        {"responses": [1, 1, 0], "p_init": 0.5, "p_learn": 0.05, "p_guess": 0.2, "p_slip": 0.05},
    )
    assert resp["ok"] is True
    trace = resp["result"]["trace"]
    assert trace[2]["p_mastery_after"] < trace[1]["p_mastery_after"]


def test_forecast_mastery_already_and_pending():
    already = handle_tool("forecast_mastery", {"p_known": 0.95, "mastery_threshold": 0.9})
    assert already["ok"] is True and already["result"]["already_mastered"] is True

    fc = handle_tool("forecast_mastery", {"p_known": 0.2, "p_learn": 0.25, "horizon": 25, "simulations": 200, "seed": 7})
    assert fc["ok"] is True
    assert fc["result"]["reach_probability"] > 0.5
    assert fc["result"]["median_attempts"] is not None


def test_fit_parameters_and_evaluate():
    seqs = [[0, 0, 1, 1, 1], [0, 1, 1, 1, 1], [1, 1, 1, 1]]
    fit = handle_tool("fit_parameters", {"sequences": seqs, "grid_steps": 3})
    assert fit["ok"] is True
    bp = fit["result"]["best_params"]
    assert bp["p_guess"] + bp["p_slip"] < 1.0

    ev = handle_tool("evaluate_fit", {"sequences": seqs, **bp})
    assert ev["ok"] is True
    assert ev["result"]["log_loss"] > 0.0
    assert 0.5 <= ev["result"]["accuracy"] <= 1.0


def test_batch_skill_dashboard():
    skills = [
        {"id": "arrays", "responses": [1, 1, 1, 1, 1]},
        {"id": "graphs", "responses": [0, 0, 1, 0]},
    ]
    resp = handle_tool("batch_skill_dashboard", {"skills": skills, "mastery_threshold": 0.85})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["skill_count"] == 2
    assert res["priority_order"][0] == "graphs"
    assert res["mastered_count"] == 1


def test_empty_response_keeps_prior():
    resp = handle_tool("update_mastery", {"responses": [], "p_init": 0.35})
    assert resp["ok"] is True
    assert resp["result"]["final_mastery"] == 0.35


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("update_mastery", {"responses": [2]})["ok"] is False
    assert handle_tool("update_mastery", {"responses": [1], "p_guess": 0.6, "p_slip": 0.5})["ok"] is False
    assert handle_tool("fit_parameters", {"sequences": []})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "update_mastery", "--args", json.dumps({"responses": [1, 1, 1]})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "update_mastery", "--args", "{bad"])
    assert rc_bad == 2
