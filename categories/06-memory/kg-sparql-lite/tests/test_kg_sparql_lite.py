import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


TRIPLES = [
    {"s": "alice", "p": "type", "o": "person"},
    {"s": "alice", "p": "age", "o": 34},
    {"s": "alice", "p": "knows", "o": "bob"},
    {"s": "bob", "p": "type", "o": "person"},
    {"s": "bob", "p": "age", "o": 27},
    {"s": "carol", "p": "type", "o": "person"},
    {"s": "carol", "p": "team", "o": "memory"},
    {"s": "alice", "p": "team", "o": "memory"},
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
    assert data["id"] == PLUGIN_ID == "superai-kg-sparql-lite"
    assert data["slug"] == "kg-sparql-lite"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_execute_query_select_filter_order_limit():
    q = "SELECT ?person ?age WHERE { ?person type person . ?person age ?age . FILTER (?age >= 27) } ORDER BY DESC(?age) LIMIT 2"
    resp = handle_tool("execute_query", {"triples": TRIPLES, "query": q})
    assert resp["ok"] is True
    rows = resp["result"]["rows"]
    assert rows == [{"person": "alice", "age": 34}, {"person": "bob", "age": 27}]


def test_execute_query_optional_and_bound():
    q = "SELECT ?person ?age WHERE { ?person type person . OPTIONAL { ?person age ?age . } } ORDER BY ?person"
    resp = handle_tool("execute_query", {"triples": TRIPLES, "query": q})
    assert resp["ok"] is True
    rows = resp["result"]["rows"]
    assert len(rows) == 3
    assert rows[2] == {"person": "carol", "age": None}


def test_execute_query_distinct_and_contains():
    q = 'SELECT DISTINCT ?person WHERE { ?person type person . FILTER (CONTAINS(?person, "a")) } ORDER BY ?person'
    resp = handle_tool("execute_query", {"triples": TRIPLES, "query": q})
    assert resp["ok"] is True
    assert [r["person"] for r in resp["result"]["rows"]] == ["alice", "carol"]


def test_ask_query_true_and_false():
    r_true = handle_tool("ask_query", {"triples": TRIPLES, "query": "ASK WHERE { alice knows bob . }"})
    assert r_true["ok"] is True and r_true["result"]["result"] is True

    r_false = handle_tool("ask_query", {"triples": TRIPLES, "query": "ASK WHERE { bob knows carol . }"})
    assert r_false["ok"] is True and r_false["result"]["result"] is False


def test_describe_entity():
    resp = handle_tool("describe_entity", {"triples": TRIPLES, "entity": "bob"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["out_degree"] == 2
    assert res["in_degree"] == 1


def test_explain_plan_orders_by_selectivity():
    q = "SELECT ?p WHERE { ?p type person . ?p knows bob . }"
    resp = handle_tool("explain_plan", {"triples": TRIPLES, "query": q})
    assert resp["ok"] is True
    plan = resp["result"]["join_plan"]
    # "knows bob" has 2 constants so it executes before "?p type person"
    assert plan[0]["pattern"] == ["?p", "knows", "bob"]


def test_graph_stats_error_handling_and_cli(capsys):
    stats = handle_tool("graph_stats", {"triples": TRIPLES})
    assert stats["ok"] is True
    assert stats["result"]["triple_count"] == 8
    assert stats["result"]["unique_predicates"] == 4

    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("execute_query", {"triples": TRIPLES, "query": "INVALID"})["ok"] is False
    assert handle_tool("ask_query", {"triples": TRIPLES, "query": "SELECT *"})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "graph_stats", "--args", json.dumps({"triples": TRIPLES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "graph_stats", "--args", "{bad"])
    assert rc_bad == 2
