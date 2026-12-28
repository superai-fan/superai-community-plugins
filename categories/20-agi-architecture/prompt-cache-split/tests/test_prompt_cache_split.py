"""Unit tests for prompt-cache-split plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_cache_breakers,
    estimate_cache_savings,
    handle_tool_call,
    measure_common_prefix,
    optimize_layout,
)
from src.prompt_cache_split import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-cache-split"
    assert {t["name"] for t in TOOL_SPEC} == {
        "optimize_layout",
        "detect_cache_breakers",
        "measure_common_prefix",
        "estimate_cache_savings",
    }


def test_optimize_layout_reorders_static_before_dynamic():
    sections = [
        {"id": "ts", "kind": "timestamp", "text": "Current date: 2026-12-26"},
        {"id": "q", "kind": "query", "text": "User asks {{question}}"},
        {"id": "sys", "kind": "system", "text": "Follow strict zero trust policy rules. " * 10},
        {"id": "schema", "kind": "schema", "text": "Output valid JSON object keys. " * 8},
    ]
    res = optimize_layout(sections, min_cache_tokens=50)
    assert res["prefix_order"] == ["sys", "schema"]
    assert res["suffix_order"] == ["q", "ts"]
    assert res["cache_breakpoint_after"] == "schema"
    assert res["meets_min_cache_threshold"] is True
    assert res["moved_section_ids"]


def test_detect_cache_breakers():
    prompt = "Date 2026-12-26T10:00:00Z run_abcdef123 {{user_name}} Static policy follows."
    res = detect_cache_breakers(prompt)
    codes = {b["code"] for b in res["breakers"]}
    assert "ISO_TIMESTAMP" in codes
    assert "REQUEST_ID" in codes
    assert "TEMPLATE_SLOT" in codes
    assert res["earliest_breaker_pos"] < 10


def test_measure_common_prefix():
    prompts = [
        "System rule one two three four five alpha",
        "System rule one two three four five beta",
        "System rule one two three four five gamma",
    ]
    res = measure_common_prefix(prompts)
    assert res["lcp_unit_count"] == 7
    assert res["cacheable_prefix_ratio"] > 0.8


def test_estimate_cache_savings_profitable_and_unprofitable():
    good = estimate_cache_savings(prefix_tokens=4000, suffix_tokens=500, calls=1000, hit_rate=0.9)
    assert good["worth_caching"] is True
    assert good["savings_percent"] > 50

    bad = estimate_cache_savings(prefix_tokens=4000, suffix_tokens=500, calls=1000, hit_rate=0.05)
    assert bad["worth_caching"] is False


def test_optimize_layout_explicit_volatility_and_all_dynamic():
    sections = [
        {"id": "s1", "kind": "docs", "text": "Static doc text", "volatility": "high"},
        {"id": "s2", "kind": "query", "text": "Query {{x}}", "volatility": "low"},
    ]
    res = optimize_layout(sections, min_cache_tokens=1)
    assert res["prefix_order"] == ["s2"]
    assert res["suffix_order"] == ["s1"]

    dyn = optimize_layout([{"id": "only", "kind": "timestamp", "text": "2026-12-26"}], min_cache_tokens=10)
    assert dyn["cache_breakpoint_after"] is None
    assert dyn["cacheable_ratio"] == 0.0


def test_validation_errors():
    with pytest.raises(ValueError, match="at least 2"):
        measure_common_prefix(["only one"])
    with pytest.raises(ValueError, match="hit_rate"):
        estimate_cache_savings(100, 50, hit_rate=1.5)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli(capsys):
    res = handle_tool_call("detect_cache_breakers", {"prompt": "Static system rules only."})
    assert res["breaker_count"] == 0
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"prefix_tokens": 2000, "suffix_tokens": 300, "hit_rate": 0.9})
    assert main(["--tool", "estimate_cache_savings", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["worth_caching"] is True
