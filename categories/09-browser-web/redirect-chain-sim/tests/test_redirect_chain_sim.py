"""Tests for redirect-chain-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import redirect_chain_sim as mod

SAMPLE_RULES = [
    {"from": "/a", "to": "/b", "status": 301},
    {"from": "/b", "to": "/c", "status": 301},
    {"from": "/legacy/*", "to": "/v2/*", "status": 302},
    {"from": r"^/docs/(\d+)$", "to": r"/articles/\1", "status": 308, "match_type": "regex"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-redirect-chain-sim"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_trace_redirect_multihop_prefix_and_regex() -> None:
    r1 = mod.trace_redirect("https://example.com/a?utm=1", SAMPLE_RULES)
    assert r1["hop_count"] == 2
    assert r1["final_url"] == "https://example.com/c?utm=1"
    assert r1["loop_detected"] is False

    r2 = mod.trace_redirect("https://example.com/legacy/guide", SAMPLE_RULES)
    assert r2["final_url"] == "https://example.com/v2/guide"

    r3 = mod.trace_redirect("https://example.com/docs/42", SAMPLE_RULES, method="POST")
    assert r3["final_url"] == "https://example.com/articles/42"
    assert r3["method_changed"] is False
    assert r3["final_method"] == "POST"


def test_trace_redirect_detects_loop_downgrade_and_query_drop() -> None:
    loop_rules = [
        {"from": "/x", "to": "/y", "status": 302},
        {"from": "/y", "to": "/x", "status": 302},
    ]
    res = mod.trace_redirect("https://example.com/x", loop_rules)
    assert res["loop_detected"] is True

    dg_rules = [{"from": "/go", "to": "http://example.com/plain", "status": 301, "preserve_query": False}]
    dg = mod.trace_redirect("https://example.com/go?q=1", dg_rules, method="POST")
    assert dg["scheme_downgrade"] is True
    assert dg["query_dropped"] is True
    assert dg["method_changed"] is True
    assert dg["final_method"] == "GET"


def test_batch_trace_redirects_summary() -> None:
    out = mod.batch_trace_redirects(
        ["https://example.com/a", "https://example.com/legacy/x", "https://example.com/keep"],
        SAMPLE_RULES,
    )
    assert out["total_urls"] == 3
    assert out["multi_hop_count"] == 1
    assert out["single_hop_count"] == 1
    assert out["unchanged_count"] == 1


def test_audit_redirect_rules_detects_flaws() -> None:
    bad_rules = [
        {"from": "/prefix/*", "to": "/p1/*", "status": 301},
        {"from": "/prefix/sub", "to": "/p2", "status": 301},
        {"from": "/loop1", "to": "/loop2", "status": 301},
        {"from": "/loop2", "to": "/loop1", "status": 301},
        {"from": "/dup", "to": "/d1", "status": 301},
        {"from": "/dup", "to": "/d2", "status": 302},
        {"from": "[broken", "to": "/x", "match_type": "regex"},
    ]
    audit = mod.audit_redirect_rules(bad_rules)
    codes = {i["code"] for i in audit["issues"]}
    assert audit["verdict"] == "invalid"
    assert {"shadowed_rule", "redirect_loop", "duplicate_source", "invalid_regex"}.issubset(codes)


def test_flatten_redirect_rules_collapses_chains() -> None:
    flat = mod.flatten_redirect_rules([
        {"from": "/a", "to": "/b", "status": 301},
        {"from": "/b", "to": "/c", "status": 302},
        {"from": "/cyc1", "to": "/cyc2", "status": 301},
        {"from": "/cyc2", "to": "/cyc1", "status": 301},
    ])
    assert flat["hops_eliminated"] == 1
    assert len(flat["unresolved_loops"]) == 2
    rule_a = next(r for r in flat["rules"] if r["from"] == "/a")
    assert rule_a["to"] == "/c"
    assert rule_a["status"] == 302


def test_explain_status_behavior() -> None:
    p308 = mod.explain_status_behavior(308, "POST")
    assert p308["permanent"] is True
    assert p308["preserves_method"] is True
    assert p308["method_after_redirect"] == "POST"

    p303 = mod.explain_status_behavior(303, "POST")
    assert p303["method_after_redirect"] == "GET"
    assert p303["method_changed"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("trace_redirect", {"url": "", "rules": []})["ok"] is False
    assert mod.handle_tool("explain_status_behavior", {"status": 200})["ok"] is False
    assert mod.handle_tool("batch_trace_redirects", {"urls": [], "rules": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"status": 301, "method": "POST"})
    assert mod.main(["--tool", "explain_status_behavior", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["method_after_redirect"] == "GET"
