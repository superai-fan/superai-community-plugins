"""Tests for rag-eval-metrics plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rag_eval_metrics as mod

BASE_RUN = [
    {"query_id": "q1", "retrieved": ["d1", "d2", "d3"], "relevant": ["d1", "d3"]},
    {"query_id": "q2", "retrieved": ["x1", "x2", "x3"], "relevant": ["x3"]},
    {"query_id": "q3", "retrieved": ["m1", "m2", "m3"], "relevant": ["m9"]},
]

CAND_RUN = [
    {"query_id": "q1", "retrieved": ["d1", "d3", "d2"], "relevant": ["d1", "d3"]},
    {"query_id": "q2", "retrieved": ["x3", "x1", "x2"], "relevant": ["x3"]},
    {"query_id": "q3", "retrieved": ["m9", "m1", "m2"], "relevant": ["m9"]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rag-eval-metrics"
    assert manifest["slug"] == "rag-eval-metrics"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_retrieval_perfect_and_graded() -> None:
    res = mod.score_retrieval(CAND_RUN, k=3)
    assert res["num_queries"] == 3
    assert res["recall_at_k"] == 1.0
    assert res["hit_rate_at_k"] == 1.0
    assert res["mrr"] == 1.0
    assert res["ndcg_at_k"] == 1.0

    graded = mod.score_retrieval(
        [{"query_id": "g1", "retrieved": ["a", "b"], "relevant": {"a": 1, "b": 3}}],
        k=2,
    )
    assert 0.5 < graded["ndcg_at_k"] < 1.0


def test_score_faithfulness_grounded_and_unsupported() -> None:
    answer = "BM25 uses TF and IDF weights. Quantum teleportation runs faster."
    contexts = ["BM25 scores memory documents using term frequency TF and IDF weights."]
    res = mod.score_faithfulness(answer, contexts, support_threshold=0.5)
    assert res["total_claims"] == 2
    assert res["supported_claims"] == 1
    assert len(res["unsupported_claims"]) == 1
    assert 0.2 < res["faithfulness_score"] < 0.8


def test_score_faithfulness_cjk() -> None:
    res = mod.score_faithfulness("混合检索使用 BM25 和 RRF。", ["本地混合检索使用 BM25 与 RRF 融合排序。"])
    assert res["supported_claims"] == 1
    assert res["faithfulness_score"] >= 0.8


def test_compare_runs_deltas_and_wins() -> None:
    cmp_res = mod.compare_runs(BASE_RUN, CAND_RUN, k=3, primary_metric="ndcg_at_k")
    assert cmp_res["common_queries"] == 3
    assert cmp_res["wins"] == 3
    assert cmp_res["losses"] == 0
    assert cmp_res["win_rate"] == 1.0
    assert cmp_res["metric_deltas"]["mrr"] > 0
    assert cmp_res["metric_deltas"]["recall_at_k"] > 0


def test_multi_k_report_curve() -> None:
    rep = mod.multi_k_report(BASE_RUN, ks=[1, 2, 3])
    assert rep["cutoffs"] == [1, 2, 3]
    recalls = [pt["recall_at_k"] for pt in rep["curve"]]
    assert recalls == sorted(recalls)


def test_diagnose_failures() -> None:
    diag = mod.diagnose_failures(BASE_RUN, k=2, min_recall=1.0)
    assert diag["failure_count"] == 3
    assert diag["failure_rate"] == 1.0
    assert diag["failures"][0]["query_id"] in ("q2", "q3")


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("score_retrieval", {"queries": []})["ok"] is False
    assert mod.handle_tool("score_retrieval", {"queries": BASE_RUN, "k": 0})["ok"] is False
    assert mod.handle_tool("compare_runs", {"baseline": BASE_RUN, "candidate": CAND_RUN, "primary_metric": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_retrieval", "--args", json.dumps({"queries": CAND_RUN, "k": 3})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["mrr"] == 1.0
