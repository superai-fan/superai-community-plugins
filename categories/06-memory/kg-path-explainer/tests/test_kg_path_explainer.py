import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


TRIPLES = [
    {"s": "api_gw", "p": "depends_on", "o": "auth_svc", "confidence": 0.9, "source": "cmdb"},
    {"s": "auth_svc", "p": "located_in", "o": "zone_a", "confidence": 0.7, "source": "k8s"},
    {"s": "api_gw", "p": "depends_on", "o": "cache_svc", "confidence": 0.85, "source": "trace"},
    {"s": "cache_svc", "p": "located_in", "o": "zone_a", "confidence": 0.5, "source": "note"},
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
    assert data["id"] == PLUGIN_ID == "superai-kg-path-explainer"
    assert data["slug"] == "kg-path-explainer"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_explain_path_confidence_and_bilingual():
    path = TRIPLES[:2]
    resp = handle_tool("explain_path", {"path": path, "confidence_threshold": 0.6})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["confidence"]["weakest_link"] == 0.7
    assert res["confidence"]["product"] == 0.63
    assert res["weakest_hop_index"] == 1
    assert res["status"] == "trusted"
    assert "depends on" in res["explanation_en"]
    assert "依赖于" in res["explanation_zh"]


def test_explain_path_contradiction_flag():
    path = [
        {"s": "doc1", "p": "contradicts", "o": "doc2", "confidence": 0.9},
    ]
    resp = handle_tool("explain_path", {"path": path})
    assert resp["ok"] is True
    assert resp["result"]["status"] == "contested"
    assert resp["result"]["contradiction_hops"] == 1


def test_find_and_explain_paths_ranking():
    resp = handle_tool(
        "find_and_explain_paths",
        {"triples": TRIPLES, "source": "api_gw", "target": "zone_a", "ranking_mode": "weakest_link"},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_found"] == 2
    assert res["paths"][0]["confidence"]["weakest_link"] == 0.7
    assert res["paths"][1]["confidence"]["weakest_link"] == 0.5


def test_find_paths_undirected():
    resp = handle_tool(
        "find_and_explain_paths",
        {"triples": TRIPLES[:2], "source": "zone_a", "target": "api_gw", "undirected": True},
    )
    assert resp["ok"] is True
    assert resp["result"]["total_found"] == 1
    assert "reverse hop" in resp["result"]["paths"][0]["explanation_en"]


def test_compare_paths_delta_and_shared():
    p1 = [TRIPLES[0], TRIPLES[1]]
    p2 = [TRIPLES[0], {"s": "auth_svc", "p": "runs_in", "o": "zone_a", "confidence": 0.4}]
    resp = handle_tool("compare_paths", {"paths": [p1, p2]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["recommended_index"] == 0
    assert res["score_delta_vs_runner_up"] == 0.3
    assert len(res["shared_edges"]) == 1


def test_audit_weak_links_and_evidence_card():
    paths = [TRIPLES[:2], TRIPLES[2:], TRIPLES[2:]]
    audit = handle_tool("audit_weak_links", {"paths": paths, "threshold": 0.65})
    assert audit["ok"] is True
    assert audit["result"]["weak_path_count"] == 2
    assert audit["result"]["weak_edges"][0]["path_occurrences"] == 2

    card = handle_tool("format_evidence_card", {"claim": "api_gw relies on zone_a", "paths": paths[:2]})
    assert card["ok"] is True
    assert card["result"]["meets_threshold"] is True
    assert "### Evidence Card" in card["result"]["markdown"]


def test_error_handling_and_cli(capsys):
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("explain_path", {"path": []})["ok"] is False
    assert handle_tool("compare_paths", {"paths": [TRIPLES[:1]]})["ok"] is False
    assert handle_tool("explain_path", {"path": [{"s": "a", "p": "b", "o": "c", "confidence": 1.5}]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "explain_path", "--args", json.dumps({"path": TRIPLES[:1]})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "explain_path", "--args", "{"])
    assert rc_bad == 2
