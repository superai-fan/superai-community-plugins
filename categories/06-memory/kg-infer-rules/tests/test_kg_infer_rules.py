import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


FACTS = [
    ["cat", "is_a", "feline"],
    ["feline", "is_a", "mammal"],
    ["mammal", "is_a", "animal"],
    ["alice", "manages", "bob"],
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
    assert data["id"] == PLUGIN_ID == "superai-kg-infer-rules"
    assert data["slug"] == "kg-infer-rules"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_materialize_transitive_and_inverse():
    axioms = [
        {"type": "transitive", "predicate": "is_a"},
        {"type": "inverse", "predicate": "manages", "inverse": "reports_to"},
    ]
    resp = handle_tool("materialize_rules", {"facts": FACTS, "axioms": axioms})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["converged"] is True
    derived = [tuple(t) for t in res["derived_triples"]]
    assert ("cat", "is_a", "animal") in derived
    assert ("bob", "reports_to", "alice") in derived


def test_custom_horn_rule_and_symmetric():
    facts = [["a", "knows", "b"], ["b", "works_at", "acme"]]
    axioms = [{"type": "symmetric", "predicate": "knows"}]
    rules = [
        {"id": "colleague_hint", "head": ["?x", "connected_org", "?org"], "body": [["?x", "knows", "?y"], ["?y", "works_at", "?org"]]}
    ]
    resp = handle_tool("materialize_rules", {"facts": facts, "axioms": axioms, "rules": rules})
    assert resp["ok"] is True
    assert ["a", "connected_org", "acme"] in resp["result"]["derived_triples"]
    assert ["b", "knows", "a"] in resp["result"]["derived_triples"]


def test_explain_derivation_proof_tree():
    axioms = [{"type": "transitive", "predicate": "is_a"}]
    resp = handle_tool("explain_derivation", {"facts": FACTS, "axioms": axioms, "target": ["cat", "is_a", "animal"]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["entailed"] is True
    assert res["proof"]["kind"] == "derived"
    assert res["proof"]["rule"] == "ax_trans_is_a"
    assert len(res["proof"]["support"]) == 2


def test_check_entailment():
    axioms = [{"type": "transitive", "predicate": "is_a"}]
    resp = handle_tool(
        "check_entailment",
        {
            "facts": FACTS,
            "axioms": axioms,
            "queries": [["cat", "is_a", "feline"], ["cat", "is_a", "animal"], ["animal", "is_a", "cat"]],
        },
    )
    assert resp["ok"] is True
    statuses = [r["status"] for r in resp["result"]["results"]]
    assert statuses == ["base", "derived", "not_entailed"]


def test_audit_rules_detects_issues():
    bad_rules = [
        {"id": "r1", "head": ["?x", "p", "?unbound"], "body": [["?x", "q", "?y"]]},
        {"id": "r2", "head": ["?x", "q", "?y"], "body": [["?x", "q", "?y"]]},
        {"id": "r3", "head": ["?x", "q", "?y"], "body": [["?x", "q", "?y"]]},
    ]
    resp = handle_tool("audit_rules", {"rules": bad_rules})
    assert resp["ok"] is True
    types = {i["type"] for i in resp["result"]["issues"]}
    assert {"range_restriction_violation", "tautology", "duplicate_rule"} == types
    assert resp["result"]["safe"] is False


def test_diff_closure_expansion_ratio():
    axioms = [{"type": "transitive", "predicate": "is_a"}]
    resp = handle_tool("diff_closure", {"facts": FACTS, "axioms": axioms})
    assert resp["ok"] is True
    assert resp["result"]["derived_count"] == 3
    assert resp["result"]["expansion_ratio"] > 1.5


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("materialize_rules", {"facts": "bad"})["ok"] is False
    assert handle_tool("materialize_rules", {"facts": FACTS, "axioms": [{"type": "bogus"}]})["ok"] is False
    assert handle_tool("check_entailment", {"facts": FACTS, "queries": []})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "diff_closure", "--args", json.dumps({"facts": FACTS, "axioms": [{"type": "transitive", "predicate": "is_a"}]})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "diff_closure", "--args", "{bad"])
    assert rc_bad == 2
