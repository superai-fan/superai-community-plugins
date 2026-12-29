"""Tests for secret-entropy-lab plugin."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-secret-entropy-lab"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/secret-entropy-lab"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_analyze_entropy_distinguishes_low_and_high():
    low = handle_tool("analyze_entropy", {"value": "aaaaaaaaaaaaaaaa"})["result"]
    high = handle_tool("analyze_entropy", {"value": "9fA2kL7mQ4xR8vP1zW6c"})["result"]
    assert low["shannon_entropy"] == 0.0
    assert high["shannon_entropy"] > 4.0
    assert high["active_char_classes"] == 3


def test_score_candidate_flags_real_like_and_suppresses_dummy():
    synth_token = ("s" + "k-") + "9fA2kL7mQ4xR8vP1zW6c3B"
    real_like = handle_tool("score_candidate", {"value": synth_token, "file_path": "app/config.py"})
    assert real_like["ok"] is True
    assert real_like["result"]["verdict"] == "likely_credential"
    assert real_like["result"]["matched_prefix_shape"] == "llm-api-key-shape"

    dummy = handle_tool("score_candidate", {"value": "example_placeholder_token_1234", "file_path": "app/tests/fixture.py"})
    assert dummy["result"]["verdict"] == "likely_false_positive"


def test_score_candidate_sequential_penalty():
    res = handle_tool("score_candidate", {"value": "abcdefghijklmnop"})
    assert res["ok"] is True
    assert res["result"]["verdict"] == "likely_false_positive"


def test_calibrate_threshold_finds_separator():
    samples = [
        {"value": "aaaaaaaaaaaa", "is_credential": False},
        {"value": "111122223333", "is_credential": False},
        {"value": "9fA2kL7mQ4xR8vP1zW6c", "is_credential": True},
        {"value": "xB8pQ3nM6wK9rT2yV5dH", "is_credential": True},
    ]
    res = handle_tool("calibrate_threshold", {"samples": samples})
    assert res["ok"] is True
    d = res["result"]
    assert d["best_metrics"]["f1"] == 1.0
    assert 2.5 <= d["recommended_threshold"] <= 4.3


def test_evaluate_allowlist_rules():
    val_hash = "synthetic-allow-val-1"
    digest = hashlib.sha256(val_hash.encode("utf-8")).hexdigest()
    res = handle_tool(
        "evaluate_allowlist",
        {
            "findings": [
                {"value": "abc", "file_path": "docs/guide.md"},
                {"value": val_hash, "file_path": "src/app.py"},
                {"value": "MY_FAKE_TOKEN_99", "file_path": "src/app.py"},
                {"value": "Z9x8C7v6B5n4M3l2", "file_path": "src/app.py"},
            ],
            "allow_paths": ["docs/"],
            "allow_sha256": [digest],
            "allow_regexes": ["^MY_FAKE_"],
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["suppressed_count"] == 3
    assert d["retained_count"] == 1
    assert d["suppression_rate"] == 0.75


def test_explain_prefix_shapes():
    res = handle_tool("explain_prefix_shapes", {})
    assert res["ok"] is True
    assert res["result"]["shape_count"] == 4


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("score_candidate", {"value": ""})["ok"] is False
    assert handle_tool("calibrate_threshold", {"samples": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "analyze_entropy", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "explain_prefix_shapes", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["shape_count"] == 4
