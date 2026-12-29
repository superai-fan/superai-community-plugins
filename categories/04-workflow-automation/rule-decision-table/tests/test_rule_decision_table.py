"""Tests for rule-decision-table plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rule_decision_table as mod


def _sample_tier_table(policy: str = "first") -> dict:
    return {
        "hit_policy": policy,
        "inputs": ["score", "country", "tag", "email"],
        "default_output": {"tier": "none"},
        "rules": [
            {
                "id": "r_vip",
                "priority": 10,
                "when": {"score": {"gte": 90}, "country": {"in": ["US", "JP"]}},
                "output": {"tier": "vip"},
            },
            {
                "id": "r_mid",
                "priority": 5,
                "when": {"score": {"between": [60, 89]}, "email": {"regex": r"@example\.com$"}},
                "output": {"tier": "partner"},
            },
            {
                "id": "r_std",
                "priority": 1,
                "when": {"tag": {"neq": "blocked"}, "score": {"gt": 40}},
                "output": {"tier": "standard"},
            },
        ],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rule-decision-table"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_table_valid_and_invalid() -> None:
    ok = mod.validate_table(_sample_tier_table())
    assert ok["valid"] is True
    assert ok["rule_count"] == 3

    bad = mod.validate_table({
        "hit_policy": "invalid",
        "rules": [
            {"id": "dup", "when": {"x": {"between": [10, 2]}}, "output": 1},
            {"id": "dup", "when": {"y": {"regex": "[unclosed"}}, "output": 2},
        ],
    })
    assert bad["valid"] is False
    assert len(bad["errors"]) >= 4


def test_all_condition_operators_and_nested_fields() -> None:
    table = {
        "hit_policy": "first",
        "rules": [
            {
                "id": "r_all",
                "when": {
                    "user.age": {"between": [18, 65]},
                    "user.level": {"lte": 5},
                    "user.score": {"lt": 100},
                    "user.role": {"eq": "editor"},
                    "user.flag": {"neq": "banned"},
                    "user.region": {"in": ["apac", "emea"]},
                    "user.email": {"regex": r"\.test$"},
                    "user.note": {"any": True},
                },
                "output": {"allow": True},
            },
        ],
    }
    rec = {
        "user": {
            "age": 30,
            "level": 5,
            "score": 80,
            "role": "editor",
            "flag": "ok",
            "region": "apac",
            "email": "ops@service.test",
            "note": "checked",
        }
    }
    res = mod.evaluate_record(table, rec)
    assert res["matched"] is True
    assert res["output"] == {"allow": True}


def test_hit_policies_first_collect_priority_unique() -> None:
    record = {"score": 95, "country": "US", "tag": "ok", "email": "a@example.com"}

    first = mod.evaluate_record(_sample_tier_table("first"), record)
    assert first["selected_rule_ids"] == ["r_vip"]
    assert first["output"] == {"tier": "vip"}

    collect = mod.evaluate_record(_sample_tier_table("collect"), record)
    assert collect["selected_rule_ids"] == ["r_vip", "r_std"]
    assert len(collect["output"]) == 2

    prio_tbl = _sample_tier_table("priority")
    prio_tbl["rules"][0]["priority"] = 2
    prio_tbl["rules"][2]["priority"] = 99
    prio = mod.evaluate_record(prio_tbl, record)
    assert prio["selected_rule_ids"] == ["r_std"]

    uniq = mod.evaluate_record(_sample_tier_table("unique"), record)
    assert uniq["policy_violation"] is not None


def test_default_output_when_unmatched() -> None:
    res = mod.evaluate_record(_sample_tier_table(), {"score": 10, "tag": "blocked"})
    assert res["matched"] is False
    assert res["used_default"] is True
    assert res["output"] == {"tier": "none"}


def test_evaluate_batch_distribution() -> None:
    records = [
        {"score": 95, "country": "JP", "tag": "ok"},
        {"score": 70, "email": "team@example.com", "tag": "ok"},
        {"score": 10, "tag": "blocked"},
    ]
    res = mod.evaluate_batch(_sample_tier_table(), records)
    assert res["total_records"] == 3
    assert res["matched_records"] == 2
    assert res["unmatched_indices"] == [2]
    assert res["rule_hit_counts"] == {"r_vip": 1, "r_mid": 1}


def test_analyze_conflicts_detects_shadow_duplicate_conflict() -> None:
    table = {
        "hit_policy": "first",
        "rules": [
            {"id": "broad", "when": {"amount": {"gte": 100}}, "output": {"route": "manual"}},
            {"id": "narrow", "when": {"amount": {"between": [200, 500]}}, "output": {"route": "auto"}},
            {"id": "narrow_dup", "when": {"amount": {"between": [200, 500]}}, "output": {"route": "auto"}},
        ],
    }
    report = mod.analyze_conflicts(table)
    assert report["clean"] is False
    assert any(s["shadowed_rule"] == "narrow" and s["by_rule"] == "broad" for s in report["shadowed_rules"])
    assert any(d["rule_a"] == "narrow" and d["rule_b"] == "narrow_dup" for d in report["duplicates"])
    assert any(c["rule_a"] == "broad" and c["rule_b"] == "narrow" for c in report["conflicting_rules"])


def test_analyze_conflicts_unique_overlaps() -> None:
    table = {
        "hit_policy": "unique",
        "rules": [
            {"id": "r1", "when": {"x": {"lt": 10}}, "output": "a"},
            {"id": "r2", "when": {"x": {"between": [5, 15]}}, "output": "a"},
        ],
    }
    report = mod.analyze_conflicts(table)
    assert len(report["unique_overlaps"]) == 1


def test_explain_trace_and_short_circuit() -> None:
    tr = mod.explain_trace(_sample_tier_table("first"), {"score": 95, "country": "US", "tag": "ok"})
    assert tr["short_circuited_at"] == "r_vip"
    assert tr["trace"][0]["status"] == "matched"
    assert tr["trace"][1]["status"] == "skipped"
    assert tr["trace"][2]["status"] == "skipped"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_record", {"table": {"rules": []}, "record": {}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"table": _sample_tier_table(), "record": {"score": 92, "country": "US"}})
    assert mod.main(["--tool", "evaluate_record", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["output"] == {"tier": "vip"}

    assert mod.main(["--tool", "evaluate_record", "--args", "{broken"]) == 2
