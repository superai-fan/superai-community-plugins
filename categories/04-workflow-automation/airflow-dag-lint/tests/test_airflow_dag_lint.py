"""Tests for superai-airflow-dag-lint."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import airflow_dag_lint as mod  # noqa: E402


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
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
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-airflow-dag-lint"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_lint_python_dag_good_and_bad() -> None:
    good_src = """
with DAG("ok_dag", catchup=False, default_args={"owner": "data", "retries": 2, "sla": 30}) as dag:
    pass
"""
    good = mod.handle_tool("lint_python_dag", {"source": good_src})
    assert good["ok"] is True
    assert good["result"]["grade"] == "pass"

    bad_src = """
with DAG("bad_dag", start_date=datetime.now()) as dag:
    pass
"""
    bad = mod.handle_tool("lint_python_dag", {"source": bad_src})
    assert bad["ok"] is True
    assert bad["result"]["grade"] == "fail"
    rules = {f["rule"] for f in bad["result"]["findings"]}
    assert "missing_catchup_false" in rules
    assert "dynamic_start_date" in rules


def test_lint_python_dag_syntax_error() -> None:
    res = mod.handle_tool("lint_python_dag", {"source": "def broken(:"})
    assert res["ok"] is True
    assert res["result"]["valid_syntax"] is False
    assert res["result"]["grade"] == "fail"


def test_lint_json_dag_and_fan_shape() -> None:
    dag = {
        "dag_id": "etl_core",
        "owner": "platform",
        "catchup": False,
        "retries": 2,
        "sla_minutes": 45,
        "tasks": [
            {"id": "a"},
            {"id": "b"},
            {"id": "c"},
            {"id": "join", "deps": ["a", "b", "c"]},
            {"id": "orphan"},
        ],
    }
    res = mod.handle_tool("lint_json_dag", {"dag": dag, "max_fan_in": 2})
    assert res["ok"] is True
    data = res["result"]
    assert data["topology"]["wide_fan_in_tasks"] == ["join"]
    assert data["topology"]["orphan_tasks"] == ["orphan"]


def test_estimate_backfill_burst() -> None:
    res = mod.handle_tool("estimate_backfill_burst", {"schedule_interval_min": 60, "lookback_hours": 120, "catchup": True, "max_active_runs": 10})
    assert res["ok"] is True
    assert res["result"]["estimated_runs"] == 120
    assert res["result"]["waves_required"] == 12
    assert res["result"]["risk"] == "high"

    safe = mod.handle_tool("estimate_backfill_burst", {"schedule_interval_min": 60, "lookback_hours": 120, "catchup": False})
    assert safe["result"]["estimated_runs"] == 1


def test_score_dag_batch() -> None:
    dags = [
        {"dag_id": "good", "owner": "data", "catchup": False, "retries": 2, "sla_minutes": 30},
        {"dag_id": "", "catchup": True, "retries": 0, "start_date": "now"},
    ]
    res = mod.handle_tool("score_dag_batch", {"dags": dags})
    assert res["ok"] is True
    assert res["result"]["pass_count"] == 1
    assert res["result"]["fail_count"] == 1


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("lint_python_dag", {"source": ""})["ok"] is False
    assert mod.handle_tool("check_fan_shape", {"tasks": []})["ok"] is False
    assert mod.handle_tool("estimate_backfill_burst", {"schedule_interval_min": 0, "lookback_hours": 5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-airflow-dag-lint"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"schedule_interval_min": 30, "lookback_hours": 5, "catchup": True})
    assert mod.main(["--tool", "estimate_backfill_burst", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "estimate_backfill_burst", "--args", "{bad"]) == 2
