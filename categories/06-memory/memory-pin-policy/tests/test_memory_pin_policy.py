import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


SAMPLE_PINS = [
    {"id": "sys", "namespace": "core", "tokens": 300, "importance": 1.0, "system_locked": True, "rationale": "core rule"},
    {"id": "a1", "namespace": "proj", "topic": "auth", "version": 1, "tokens": 400, "importance": 0.5, "idle_days": 5, "rationale": "old auth"},
    {"id": "a2", "namespace": "proj", "topic": "auth", "version": 2, "tokens": 350, "importance": 0.9, "hits_30d": 12, "idle_days": 1, "rationale": "new auth"},
    {"id": "exp", "namespace": "proj", "tokens": 250, "importance": 0.4, "expires_at": 1000, "idle_days": 45},
    {"id": "low", "namespace": "notes", "tokens": 500, "importance": 0.2, "hits_30d": 0, "idle_days": 20, "rationale": "temp"},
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
    assert data["id"] == PLUGIN_ID == "superai-memory-pin-policy"
    assert data["slug"] == "memory-pin-policy"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_pin_budget_violations():
    resp = handle_tool(
        "evaluate_pin_budget",
        {
            "pins": SAMPLE_PINS,
            "context_window_tokens": 4000,
            "max_pin_count": 4,
            "max_pin_tokens": 1200,
            "max_protected_ratio": 0.35,
            "namespace_caps": {"proj": 2},
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["compliant"] is False
    rules = {v["rule"] for v in res["violations"]}
    assert {"max_pin_count", "max_pin_tokens", "max_protected_ratio", "namespace_cap"} == rules


def test_detect_stale_and_superseded():
    resp = handle_tool("detect_stale_and_superseded", {"pins": SAMPLE_PINS, "now_ts": 5000, "max_idle_days": 30})
    assert resp["ok"] is True
    types_by_id = {}
    for f in resp["result"]["findings"]:
        types_by_id.setdefault(f["pin_id"], set()).add(f["type"])
    assert "superseded_version" in types_by_id["a1"]
    assert "expired" in types_by_id["exp"]
    assert "idle_stale" in types_by_id["exp"]
    assert "missing_rationale" in types_by_id["exp"]


def test_rank_unpin_candidates_locks_system():
    resp = handle_tool("rank_unpin_candidates", {"pins": SAMPLE_PINS, "now_ts": 5000})
    assert resp["ok"] is True
    cands = resp["result"]["candidates"]
    assert cands[-1]["pin_id"] == "sys"
    assert cands[-1]["system_locked"] is True
    assert cands[0]["pin_id"] in ("exp", "a1")


def test_reconcile_pin_set_achieves_compliance():
    resp = handle_tool(
        "reconcile_pin_set",
        {
            "pins": SAMPLE_PINS,
            "context_window_tokens": 4000,
            "max_pin_count": 3,
            "max_pin_tokens": 1000,
            "max_protected_ratio": 0.3,
            "now_ts": 5000,
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert "sys" in res["kept_ids"]
    assert "a2" in res["kept_ids"]
    assert "exp" not in res["kept_ids"]
    assert "a1" not in res["kept_ids"]
    assert res["post_budget_status"]["compliant"] is True


def test_audit_pin_governance_healthy_vs_unhealthy():
    bad = handle_tool("audit_pin_governance", {"pins": SAMPLE_PINS, "context_window_tokens": 4000, "max_pin_tokens": 1000, "now_ts": 5000})
    assert bad["ok"] is True
    assert bad["result"]["governance_score"] < 80
    assert len(bad["result"]["recommended_actions"]) >= 2

    good = handle_tool("audit_pin_governance", {"pins": [SAMPLE_PINS[0], SAMPLE_PINS[2]], "context_window_tokens": 8192})
    assert good["ok"] is True
    assert good["result"]["governance_score"] == 100
    assert good["result"]["compliant"] is True


def test_explicit_superseded_flag():
    pins = [
        {"id": "old", "superseded_by": "new", "tokens": 100, "rationale": "x"},
        {"id": "new", "tokens": 100, "rationale": "y"},
    ]
    resp = handle_tool("detect_stale_and_superseded", {"pins": pins})
    assert resp["ok"] is True
    assert any(f["type"] == "superseded_explicit" and f["pin_id"] == "old" for f in resp["result"]["findings"])


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("evaluate_pin_budget", {"pins": "not-list"})["ok"] is False
    assert handle_tool("evaluate_pin_budget", {"pins": [], "context_window_tokens": 0})["ok"] is False
    assert handle_tool("evaluate_pin_budget", {"pins": [{"id": "x"}, {"id": "x"}]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "audit_pin_governance", "--args", json.dumps({"pins": [SAMPLE_PINS[0]]})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "evaluate_pin_budget", "--args", "[]"])
    assert rc_bad == 2
