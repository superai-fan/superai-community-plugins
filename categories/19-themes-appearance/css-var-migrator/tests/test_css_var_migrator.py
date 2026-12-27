"""Unit tests for superai-css-var-migrator."""

from __future__ import annotations

import json

import pytest

from src.css_var_migrator import (
    PLUGIN_ID,
    audit_custom_props,
    extract_literals,
    handle_tool_call,
    main,
    migrate_css_tokens,
    prune_unused_vars,
)

SAMPLE_CSS = """
:root {
  --brand: #2563eb;
  --brand: #2563eb;
  --unused-old: #cccccc;
}
.btn {
  color: #fff;
  background: #2563eb;
  border-color: var(--missing-border);
  padding: 12px 16px;
  border-radius: 8px;
}
.card {
  color: var(--brand);
  box-shadow: 0px 4px 12px rgba(0, 0, 0, 0.12);
}
"""


def test_extract_literals_counts_colors_and_px() -> None:
    res = extract_literals(SAMPLE_CSS, prefix="ui")
    hex_map = {item["value"]: item["count"] for item in res["colors_hex"]}
    assert hex_map["#ffffff"] == 1
    assert hex_map["#2563eb"] == 1
    assert any(item["value"] == "rgba(0,0,0,0.12)" for item in res["colors_rgb"])
    assert any(item["value"] == "12px" for item in res["dimensions_px"])
    assert res["proposed_tokens"]


def test_migrate_css_tokens_exact_and_fuzzy() -> None:
    res = migrate_css_tokens(
        ".btn { background: #2664ea; color: #fff; padding: 12px; }",
        tokens={"--color-primary": "#2563eb", "--color-white": "#ffffff", "--space-3": "12px"},
        color_tolerance=5.0,
        emit_root_block=True,
    )
    assert res["replacements"] == 3
    assert res["fuzzy_replacements"] == 1
    assert "var(--color-primary)" in res["css"]
    assert "var(--color-white)" in res["css"]
    assert "var(--space-3)" in res["css"]
    assert ":root {" in res["css"]


def test_migrate_auto_generates_root_tokens() -> None:
    res = migrate_css_tokens(".box { color: #112233; margin: 16px; }", prefix="app")
    assert res["token_count"] >= 2
    assert ":root {" in res["css"]
    assert "var(--app-" in res["css"]


def test_audit_custom_props_detects_unused_undefined_shadowed() -> None:
    audit = audit_custom_props(SAMPLE_CSS)
    assert "--unused-old" in audit["unused_vars"]
    assert "--missing-border" in audit["undefined_vars"]
    assert len(audit["shadowed_declarations"]) == 1
    assert 0.0 < audit["adoption_pct"] < 100.0


def test_prune_unused_vars_respects_keep_prefixes() -> None:
    css = ":root { --a: #fff; --old: #000; --ext-theme: #333; } .x { color: var(--a); }"
    pruned = prune_unused_vars(css, keep_prefixes=["--ext-"])
    assert pruned["removed_vars"] == ["--old"]
    assert "--ext-theme" in pruned["kept_unused_vars"]
    assert "--old" not in pruned["css"]
    assert "--ext-theme" in pruned["css"]


def test_empty_css_and_invalid_tolerance_errors() -> None:
    with pytest.raises(ValueError):
        extract_literals("   ")
    with pytest.raises(ValueError):
        migrate_css_tokens(".a { color: #000; }", color_tolerance=500.0)
    with pytest.raises(ValueError):
        audit_custom_props("")


def test_zero_comments_ignored_in_audit() -> None:
    css = "/* --ghost: #fff; */ :root { --real: #111; } .a { color: var(--real); }"
    audit = audit_custom_props(css)
    assert audit["declared_count"] == 1
    assert audit["unused_vars"] == []


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("audit_custom_props", {"css": SAMPLE_CSS})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
