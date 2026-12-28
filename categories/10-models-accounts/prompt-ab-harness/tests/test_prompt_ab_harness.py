"""Tests for prompt-ab-harness plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import prompt_ab_harness as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-prompt-ab-harness"
    assert manifest["slug"] == "prompt-ab-harness"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-ab-harness"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_render_variants_strict_and_non_strict() -> None:
    variants = {
        "concise": "Summarize {{topic}} in {n} bullets.",
        "detailed": "Provide an executive summary of {{topic}} ({n} bullets).",
    }
    cases = [{"id": "c1", "vars": {"topic": "caching", "n": 3}}]
    out = mod.render_variants(variants, cases, strict=True)
    assert out["variant_count"] == 2
    assert out["case_count"] == 1
    assert out["rendered"]["concise"][0]["prompt"] == "Summarize caching in 3 bullets."
    assert out["avg_tokens_by_variant"]["detailed"] >= out["avg_tokens_by_variant"]["concise"]

    non_strict = mod.render_variants({"x": "Hello {{who}}"}, [{"id": "c1", "vars": {}}], strict=False)
    assert non_strict["rendered"]["x"][0]["missing_vars"] == ["who"]


def test_score_output_rubric_rules() -> None:
    rubric = [
        {"type": "contains_all", "terms": ["latency", "throughput"], "weight": 1.0},
        {"type": "forbidden_terms", "terms": ["deprecated"], "weight": 1.0},
        {"type": "regex", "pattern": r"\d+ms", "weight": 1.0},
        {"type": "length_range", "min_chars": 10, "max_chars": 200, "weight": 1.0},
        {"type": "token_efficiency", "max_tokens": 50, "weight": 1.0},
    ]
    res = mod.score_output("Target latency is 25ms with strong throughput.", rubric)
    assert res["all_passed"] is True
    assert res["score"] == 1.0

    bad = mod.score_output("deprecated note", rubric)
    assert bad["all_passed"] is False
    assert bad["score"] < 0.6


def test_score_output_json_schema_and_exact() -> None:
    schema_rule = [
        {
            "type": "json_schema",
            "schema": {"type": "object", "required": ["answer"], "properties": {"answer": {"type": "integer"}}},
        }
    ]
    ok = mod.score_output('```json\n{"answer": 42}\n```', schema_rule)
    assert ok["all_passed"] is True
    bad = mod.score_output('{"answer": "42"}', schema_rule)
    assert bad["all_passed"] is False

    exact_ok = mod.score_output("  YES ", [{"type": "exact", "expected": "yes"}])
    assert exact_ok["score"] == 1.0


def test_compare_variants_matrix_and_leaderboard() -> None:
    cases = [
        {"id": f"c{i}", "rubric": [{"type": "contains_all", "terms": ["ok", "done"]}]}
        for i in range(6)
    ]
    outputs = {
        "A": {f"c{i}": "ok" for i in range(6)},
        "B": {f"c{i}": "ok done" for i in range(6)},
    }
    res = mod.compare_variants(cases, outputs, bootstrap_samples=200, seed=7)
    assert res["case_count"] == 6
    assert res["leaderboard"][0]["variant"] == "B"
    assert res["leaderboard"][0]["mean_score"] == 1.0
    assert res["pairwise_matrix"]["B"]["A"] == {"win": 6, "tie": 0, "loss": 0}
    assert res["pairwise_stats"][0]["significant_0_05"] is True


def test_compute_stats_reproducible_and_ties() -> None:
    s1 = mod.compute_stats([0.2, 0.3, 0.4, 0.5], [0.8, 0.9, 0.4, 0.7], seed=123, bootstrap_samples=150)
    s2 = mod.compute_stats([0.2, 0.3, 0.4, 0.5], [0.8, 0.9, 0.4, 0.7], seed=123, bootstrap_samples=150)
    assert s1 == s2
    assert s1["wins_b"] == 3
    assert s1["ties"] == 1
    assert s1["wins_a"] == 0
    assert s1["bootstrap_ci"][0] <= s1["mean_diff_b_minus_a"] <= s1["bootstrap_ci"][1]


def test_export_report_markdown() -> None:
    cases = [{"id": "c1", "rubric": [{"type": "contains_any", "terms": ["ok"]}]}]
    comp = mod.compare_variants(cases, {"A": {"c1": "ok"}, "B": {"c1": "nope"}})
    rep = mod.export_report(comp, title="Demo Eval")
    assert "# Demo Eval" in rep["markdown"]
    assert "## Pairwise Stats" in rep["markdown"]
    assert "| 1 | A |" in rep["markdown"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("score_output", {"output": "hello", "rubric": [{"type": "exact", "expected": "hello"}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "score_output"

    assert mod.handle_tool("render_variants", {"variants": {"a": "{{missing}}"}, "cases": [{"vars": {}}]})["ok"] is False
    assert mod.handle_tool("score_output", {"output": "x", "rubric": [{"type": "bogus"}]})["ok"] is False
    assert mod.handle_tool("compute_stats", {"scores_a": [1], "scores_b": [1, 2]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"output": "result 42", "rubric": [{"type": "regex", "pattern": r"42"}]})
    assert mod.main(["--tool", "score_output", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["all_passed"] is True
