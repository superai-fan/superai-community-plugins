import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


SAMPLE_RULES = [
    {
        "id": "allow-t1-read",
        "effect": "allow",
        "priority": 10,
        "principal": "agent-a",
        "tenant": "t1",
        "namespace": "t1/notes/*",
        "actions": ["read"],
        "max_classification": "confidential",
    },
    {
        "id": "deny-pii",
        "effect": "deny",
        "priority": 50,
        "principal": "*",
        "tenant": "t1",
        "namespace": "t1/*",
        "actions": ["read"],
        "required_tags": ["pii"],
    },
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
    assert data["id"] == PLUGIN_ID == "superai-memory-privacy-acl"
    assert data["slug"] == "memory-privacy-acl"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_access_deny_overrides():
    reqs = [
        {"id": "q1", "principal": "agent-a", "tenant_id": "t1", "namespace": "t1/notes/work", "action": "read", "tags": ["project"]},
        {"id": "q2", "principal": "agent-a", "tenant_id": "t1", "namespace": "t1/notes/hr", "action": "read", "tags": ["pii"]},
        {"id": "q3", "principal": "agent-a", "tenant_id": "t1", "namespace": "t1/notes/work", "action": "delete"},
    ]
    resp = handle_tool("evaluate_access", {"rules": SAMPLE_RULES, "requests": reqs})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["allowed"] == 1
    assert res["denied"] == 2
    assert res["decisions"][0]["decision"] == "allow"
    assert res["decisions"][1]["reason"] == "explicit_deny"
    assert res["decisions"][2]["reason"] == "no_matching_rule_default_deny"


def test_evaluate_access_priority_mode():
    rules = [
        {"id": "deny-low", "effect": "deny", "priority": 1, "principal": "agent-a", "tenant": "t1", "namespace": "t1/*", "actions": ["read"]},
        {"id": "allow-high", "effect": "allow", "priority": 99, "principal": "agent-a", "tenant": "t1", "namespace": "t1/safe/*", "actions": ["read"]},
    ]
    resp = handle_tool(
        "evaluate_access",
        {"rules": rules, "requests": [{"principal": "agent-a", "tenant_id": "t1", "namespace": "t1/safe/a", "action": "read"}], "mode": "priority"},
    )
    assert resp["ok"] is True
    assert resp["result"]["decisions"][0]["decision"] == "allow"
    assert resp["result"]["decisions"][0]["matched_rule"] == "allow-high"


def test_filter_memories_drop_and_redact():
    records = [
        {"id": "m1", "tenant_id": "t1", "namespace": "t1/notes/1", "tags": ["ok"], "text": "visible"},
        {"id": "m2", "tenant_id": "t1", "namespace": "t1/notes/2", "tags": ["pii"], "text": "hidden"},
        {"id": "m3", "tenant_id": "t2", "namespace": "t2/notes/3", "tags": ["ok"], "text": "foreign"},
    ]
    principal = {"id": "agent-a", "tenant_id": "t1", "roles": []}
    resp_drop = handle_tool("filter_memories", {"principal": principal, "rules": SAMPLE_RULES, "records": records, "on_deny": "drop"})
    assert resp_drop["ok"] is True
    assert resp_drop["result"]["allowed_count"] == 1
    assert resp_drop["result"]["denied_count"] == 2

    resp_redact = handle_tool("filter_memories", {"principal": principal, "rules": SAMPLE_RULES, "records": records, "on_deny": "redact"})
    assert resp_redact["ok"] is True
    assert len(resp_redact["result"]["records"]) == 3
    assert resp_redact["result"]["records"][1]["text"] == "[REDACTED]"


def test_detect_tenant_leaks_all_vectors():
    records = [
        {"id": "r1", "tenant_id": "t1", "namespace": "t2/wrong", "tags": ["pii"], "classification": "public", "shared_with": ["t2"]},
        {"id": "r2", "tenant_id": "t1", "namespace": "t1/ok", "derived_from": ["r3"]},
        {"id": "r3", "tenant_id": "t2", "namespace": "t2/ok"},
    ]
    broad_rules = [{"id": "bad", "effect": "allow", "tenant": "*", "namespace": "*", "actions": ["read"]}]
    resp = handle_tool("detect_tenant_leaks", {"records": records, "rules": broad_rules})
    assert resp["ok"] is True
    types = {f["type"] for f in resp["result"]["findings"]}
    assert {"namespace_tenant_mismatch", "cross_tenant_share", "sensitive_public_exposure", "cross_tenant_reference", "wildcard_cross_tenant_rule"}.issubset(types)


def test_plan_erasure_cascade_and_legal_hold():
    records = [
        {"id": "u1", "tenant_id": "t1", "subject_id": "sub-1", "tags": ["profile"]},
        {"id": "u2", "tenant_id": "t1", "derived_from": ["u1"], "tags": ["summary"]},
        {"id": "u3", "tenant_id": "t1", "parent_id": "u2", "tags": ["legal_hold"]},
        {"id": "u4", "tenant_id": "t1", "derived_from": ["u1"], "shared_aggregate": True},
        {"id": "other", "tenant_id": "t1", "subject_id": "sub-2"},
    ]
    resp1 = handle_tool("plan_erasure", {"records": records, "subject_id": "sub-1", "tenant_id": "t1"})
    resp2 = handle_tool("plan_erasure", {"records": records, "subject_id": "sub-1", "tenant_id": "t1"})
    assert resp1["ok"] is True
    res = resp1["result"]
    assert res["impacted_count"] == 4
    assert res["action_counts"] == {"delete": 2, "redact_pii": 1, "retain_legal_hold": 1}
    assert res["manifest_digest"] == resp2["result"]["manifest_digest"]


def test_audit_policy_coverage():
    rules = [
        {"id": "a1", "effect": "allow", "principal": "p1", "tenant": "t1", "namespace": "t1/a", "actions": ["read"]},
        {"id": "d1", "effect": "deny", "principal": "p1", "tenant": "t1", "namespace": "t1/a", "actions": ["read"]},
        {"id": "w1", "effect": "allow", "principal": "*", "tenant": "*", "namespace": "t1/*", "actions": ["read"]},
    ]
    resp = handle_tool(
        "audit_policy_coverage",
        {"rules": rules, "expected_principals": ["p1", "p2"], "expected_namespaces": ["t1/a", "t2/b"]},
    )
    assert resp["ok"] is True
    res = resp["result"]
    issue_types = {i["type"] for i in res["issues"]}
    assert "conflicting_effect" in issue_types
    assert "overly_broad_allow" in issue_types
    assert "t2/b" in res["uncovered_namespaces"]
    assert res["hygiene_score"] < 100


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("plan_erasure", {"records": []})["ok"] is False
    assert handle_tool("evaluate_access", {"rules": [{"effect": "maybe"}], "requests": []})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "audit_policy_coverage", "--args", json.dumps({"rules": SAMPLE_RULES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "evaluate_access", "--args", "[]"])
    assert rc_bad == 2
