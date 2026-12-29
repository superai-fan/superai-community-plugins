"""Unit tests for superai-tailwind-v4-theme."""

from __future__ import annotations

import json

import pytest

from src.tailwind_v4_theme import (
    DEFAULT_DTCG_TOKENS,
    PLUGIN_ID,
    build_utility_map,
    compile_theme_css,
    diff_token_sets,
    handle_tool_call,
    main,
    validate_dtcg_tokens,
)


def test_compile_theme_css_emits_at_theme_and_aliases() -> None:
    res = compile_theme_css(DEFAULT_DTCG_TOKENS, include_inline=False, resolve_aliases=False)
    assert res["errors"] == []
    assert res["css"].startswith("@theme {")
    assert "--color-brand-500: #2563eb;" in res["css"]
    assert "--color-action-primary: var(--color-brand-500);" in res["css"]
    assert "--radius-md: 0.5rem;" in res["css"]


def test_compile_theme_css_inline_reset_and_resolved_aliases() -> None:
    res = compile_theme_css(DEFAULT_DTCG_TOKENS, include_inline=True, reset_defaults=True, resolve_aliases=True)
    assert res["css"].startswith("@theme inline {")
    assert "--*: initial;" in res["css"]
    assert "--color-action-primary: #2563eb;" in res["css"]


def test_validate_dtcg_detects_missing_and_cyclic_aliases() -> None:
    good = validate_dtcg_tokens(DEFAULT_DTCG_TOKENS)
    assert good["valid"] is True

    cyclic = {
        "color": {
            "a": {"$type": "color", "$value": "{color.b}"},
            "b": {"$type": "color", "$value": "{color.a}"},
            "c": {"$type": "color", "$value": "{color.missing}"},
        }
    }
    bad = validate_dtcg_tokens(cyclic)
    assert bad["valid"] is False
    assert any("Cyclic" in e for e in bad["errors"])
    assert any("Unresolved" in e for e in bad["errors"])


def test_build_utility_map_generates_expected_classes() -> None:
    util = build_utility_map(DEFAULT_DTCG_TOKENS)
    assert "bg-brand-500" in util["utilities"]["--color-brand-500"]
    assert "p-md" in util["utilities"]["--spacing-md"]
    assert "rounded-lg" in util["utilities"]["--radius-lg"]
    assert "shadow-card" in util["utilities"]["--shadow-card"]


def test_diff_token_sets_detects_all_change_types() -> None:
    before = {
        "color": {"brand": {"$type": "color", "$value": "#2563eb"}, "old": {"$type": "color", "$value": "#999999"}},
        "size": {"unit": {"$type": "spacing", "$value": "8px"}},
    }
    after = {
        "color": {"brand": {"$type": "color", "$value": "#1d4ed8"}, "new": {"$type": "color", "$value": "#10b981"}},
        "size": {"unit": {"$type": "borderRadius", "$value": "8px"}},
    }
    diff = diff_token_sets(before, after)
    assert diff["added"] == ["color.new"]
    assert diff["removed"] == ["color.old"]
    assert diff["changed"][0]["path"] == "color.brand"
    assert diff["type_changed"][0]["path"] == "size.unit"


def test_empty_tokens_and_bad_type_errors() -> None:
    with pytest.raises(ValueError):
        compile_theme_css({})
    with pytest.raises(ValueError):
        compile_theme_css(tokens=[])  # type: ignore[arg-type]


def test_inherited_group_type() -> None:
    tree = {"palette": {"$type": "color", "ink": {"$value": "#111827"}}}
    res = compile_theme_css(tree)
    assert "--color-palette-ink: #111827;" in res["css"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("validate_dtcg_tokens", {})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("missing", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
