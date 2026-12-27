"""Tests for cot-trace-verifier plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import cot_trace_verifier as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-cot-trace-verifier"
    assert manifest["slug"] == "cot-trace-verifier"
    assert manifest["category"] == "AGI 架构探索"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_verify_valid_trace() -> None:
    res = mod.handle_tool("verify_trace", {
        "steps": [
            {"step": 1, "kind": "premise", "text": "Batch size is 8 and samples per batch is 5."},
            {"step": 2, "kind": "calculation", "text": "Total samples: 8 * 5 = 40", "cites": [1]},
            {"step": 3, "kind": "conclusion", "text": "Therefore total processed samples equals 40.", "cites": [2]},
        ],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["valid"] is True
    assert out["error_count"] == 0
    assert out["confidence_score"] == 1.0


def test_detects_arithmetic_error() -> None:
    res = mod.handle_tool("check_arithmetic_claims", {
        "equations": ["12 * 3 + 4 = 40", "10 / 2 + 1 = 9"],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["passed"] == 1
    assert out["failed"] == 1
    assert out["all_valid"] is False


def test_safe_ast_rejects_large_exponent_and_div_zero() -> None:
    res = mod.handle_tool("check_arithmetic_claims", {
        "equations": ["2 ^ 999 = 1", "5 / 0 = 0"],
    })
    assert res["ok"] is True
    assert res["result"]["failed"] == 2


def test_detects_contradiction_and_citations() -> None:
    res = mod.handle_tool("verify_trace", {
        "steps": [
            {"step": 1, "kind": "premise", "text": "The plugin sandbox is safe and valid."},
            {"step": 3, "kind": "inference", "text": "The plugin sandbox is not safe.", "cites": [2, 9]},
            {"step": 4, "kind": "conclusion", "text": "Obviously deployment passes."},
        ],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["valid"] is False
    assert len(out["numbering_issues"]) >= 1
    assert len(out["contradictions"]) == 1
    assert len(out["citation_audit"]["dangling_refs"]) == 2
    assert out["unsupported_steps"] == [4]


def test_error_handling_and_unknown_tool() -> None:
    assert mod.handle_tool("bad_tool", {})["ok"] is False
    assert mod.handle_tool("verify_trace", {"steps": []})["ok"] is False
    assert mod.handle_tool("check_arithmetic_claims", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool", "check_arithmetic_claims",
        "--args", json.dumps({"equations": ["6 * 7 = 42"]}),
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["all_valid"] is True
