"""Unit tests for superai-color-token-lint."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_theme_readiness,
    handle_tool_call,
    map_colors_to_tokens,
    rewrite_colors_to_tokens,
    scan_hardcoded_colors,
)
from src.color_token_lint import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-color-token-lint"
    assert [t["name"] for t in TOOL_SPEC] == [
        "scan_hardcoded_colors",
        "map_colors_to_tokens",
        "audit_theme_readiness",
        "rewrite_colors_to_tokens",
    ]


def test_scan_hardcoded_colors_skips_root_and_counts_vars() -> None:
    css = (
        ":root { --bg: #ffffff; --ink: #0f172a; }\n"
        ".card { background: #fff; color: var(--ink); border-color: rgb(226, 232, 240); }\n"
        ".badge { color: white; background: hsl(220, 90%, 56%); }\n"
    )
    res = scan_hardcoded_colors(css)
    assert res["hardcoded_count"] == 4
    assert res["var_usage_count"] == 1
    assert "#ffffff" in res["unique_colors"]


def test_map_colors_to_tokens_perceptual() -> None:
    tokens = {"--surface": "#ffffff", "--primary": "#2563eb"}
    res = map_colors_to_tokens(["#fefefe", "#2560e8", "#000000"], tokens, max_distance=30.0)
    by_in = {m["input"]: m for m in res["mappings"]}
    assert by_in["#fefefe"]["matched_token"] == "--surface"
    assert by_in["#fefefe"]["within_threshold"] is True
    assert by_in["#2560e8"]["matched_token"] == "--primary"
    assert by_in["#000000"]["within_threshold"] is False


def test_audit_theme_readiness_clean_and_dirty() -> None:
    clean = audit_theme_readiness(".card { background: var(--surface); color: var(--ink); }")
    assert clean["ready"] is True
    assert clean["score"] == 100.0

    dirty = audit_theme_readiness(".card { background: #ffffff; color: #000; }", tokens={"--surface": "#ffffff"})
    assert dirty["ready"] is False
    assert dirty["neutral_leak_count"] == 2
    assert dirty["score"] < 50.0


def test_rewrite_colors_to_tokens_preserves_root() -> None:
    css = ":root { --surface: #ffffff; } .card { background: #fefefe; color: rgb(15, 23, 42); }"
    res = rewrite_colors_to_tokens(css, {"--surface": "#ffffff", "--ink": "#0f172a"}, max_distance=15.0)
    assert res["replacement_count"] == 2
    assert ":root { --surface: #ffffff; }" in res["rewritten_source"]
    assert "background: var(--surface);" in res["rewritten_source"]
    assert "color: var(--ink);" in res["rewritten_source"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        map_colors_to_tokens(["#fff"], {})
    with pytest.raises(ValueError, match="No valid"):
        map_colors_to_tokens(["#fff"], {"--bad": "not-a-color"})


def test_scan_zero_colors() -> None:
    res = scan_hardcoded_colors(".box { padding: 12px; display: flex; }")
    assert res["hardcoded_count"] == 0
    assert res["unique_colors"] == []


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("scan_hardcoded_colors", {"source": ".a { color: #ff0000; }"})
    assert res["hardcoded_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
