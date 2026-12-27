"""Unit tests for css-var-fallback."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_vars,
    build_var_graph,
    handle_tool_call,
    inject_safe_fallbacks,
    main,
    resolve_var_value,
)


CYCLE_CSS = """
:root {
  --a: var(--b);
  --b: var(--c);
  --c: var(--a);
  --unused: 12px;
}
.card {
  color: var(--missing-ink);
  background: var(--missing-bg, #ffffff);
}
"""

CLEAN_CSS = """
:root {
  --brand: #4f46e5;
  --btn-bg: var(--brand, #4338ca);
}
.btn {
  background: var(--btn-bg, #4f46e5);
}
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-var-fallback"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_css_vars",
        "build_var_graph",
        "resolve_var_value",
        "inject_safe_fallbacks",
    }


def test_build_var_graph_detects_cycle_and_unused() -> None:
    graph = build_var_graph(CYCLE_CSS)
    assert graph["cycle_count"] == 1
    assert "--a" in graph["cycles"][0]
    assert "--unused" in graph["unused"]


def test_audit_css_vars_flags_cycles_and_undefined() -> None:
    report = audit_css_vars(CYCLE_CSS)
    codes = {f["code"] for f in report["findings"]}
    assert report["passed"] is False
    assert "circular_reference" in codes
    assert "undefined_var" in codes
    assert "unused_var" in codes
    assert report["score"] < 50


def test_audit_clean_css_passes_with_100() -> None:
    report = audit_css_vars(CLEAN_CSS)
    assert report["passed"] is True
    assert report["score"] == 100
    assert report["summary"]["errors"] == 0


def test_audit_external_tokens_suppresses_undefined() -> None:
    report = audit_css_vars(
        ".x { color: var(--ext-fg, #111); }",
        external_tokens=["--ext-fg"],
    )
    assert report["passed"] is True
    assert not any(f["code"] == "undefined_var" for f in report["findings"])


def test_resolve_var_value_chain_fallback_and_cycle() -> None:
    resolved = resolve_var_value(CLEAN_CSS, "--btn-bg")
    assert resolved["resolved"] is True
    assert resolved["value"] == "#4f46e5"
    fb = resolve_var_value(":root { --x: var(--nope, #222); }", "--x")
    assert fb["resolved"] is True
    assert fb["value"] == "#222"
    cyc = resolve_var_value(CYCLE_CSS, "--a")
    assert cyc["resolved"] is False
    assert cyc["reason"] == "circular_reference"


def test_inject_safe_fallbacks_rewrites_bare_calls() -> None:
    res = inject_safe_fallbacks(
        ".card { color: var(--ink); background: var(--bg, #fff); }",
        {"--ink": "#111827", "--bg": "#000000"},
    )
    assert res["injected_count"] == 1
    assert "var(--ink, #111827)" in res["patched_css"]
    assert "var(--bg, #fff)" in res["patched_css"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "resolve_var_value", "--args", json.dumps({"css": CLEAN_CSS, "token": "--btn-bg"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["value"] == "#4f46e5"
    with pytest.raises(ValueError):
        build_var_graph("   ")
    with pytest.raises(ValueError):
        resolve_var_value(CLEAN_CSS, "no-dashes")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
