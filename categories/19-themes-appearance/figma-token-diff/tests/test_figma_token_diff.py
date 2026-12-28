"""Unit tests for superai-figma-token-diff."""

from __future__ import annotations

import json

import pytest

from src.figma_token_diff import (
    PLUGIN_ID,
    build_css_codemod,
    diff_tokens,
    handle_tool_call,
    main,
    render_migration_md,
    summarize_token_tree,
)

V1 = {
    "color": {
        "blue": {"$type": "color", "$value": "#2563eb"},
        "legacy": {"$type": "color", "$value": "#888888"},
        "surface": {"$type": "color", "$value": "#ffffff"},
    },
    "space": {"md": {"$type": "dimension", "$value": "16px"}},
}

V2 = {
    "color": {
        "primary": {"$type": "color", "$value": "#2563eb"},
        "surface": {"$type": "color", "$value": "#f8fafc"},
        "success": {"$type": "color", "$value": "#10b981"},
    },
    "space": {"md": {"$type": "spacing", "$value": "16px"}},
}


def test_diff_tokens_detects_rename_and_major_impact() -> None:
    diff = diff_tokens(V1, V2, detect_renames=True)
    assert diff["semver_impact"] == "major"
    assert len(diff["renamed"]) == 1
    assert diff["renamed"][0]["old_path"] == "color.blue"
    assert diff["renamed"][0]["new_path"] == "color.primary"
    assert [x["path"] for x in diff["removed"]] == ["color.legacy"]
    assert [x["path"] for x in diff["added"]] == ["color.success"]
    assert diff["changed"][0]["path"] == "color.surface"
    assert diff["type_changed"][0]["path"] == "space.md"


def test_diff_tokens_semver_minor_and_patch_and_none() -> None:
    base = {"color": {"a": {"$type": "color", "$value": "#111111"}}}
    same = {"color": {"a": {"$type": "color", "$value": "#111111"}}}
    patch = {"color": {"a": {"$type": "color", "$value": "#222222"}}}
    minor = {"color": {"b": {"$type": "color", "$value": "#111111"}}}
    assert diff_tokens(base, same)["semver_impact"] == "none"
    assert diff_tokens(base, patch)["semver_impact"] == "patch"
    assert diff_tokens(base, minor)["semver_impact"] == "minor"


def test_diff_tokens_without_rename_detection() -> None:
    diff = diff_tokens(V1, V2, detect_renames=False)
    assert diff["renamed"] == []
    assert len(diff["removed"]) == 2
    assert len(diff["added"]) == 2


def test_build_css_codemod_rewrites_variables() -> None:
    css = ".btn { background: var(--color-blue); color: var(--color-legacy); }"
    out = build_css_codemod(V1, V2, css=css, extra_renames={"color.legacy": "color.muted"})
    assert out["rename_count"] == 2
    assert out["replacements"] == 2
    assert "var(--color-primary)" in out["css"]
    assert "var(--color-muted)" in out["css"]


def test_render_migration_md_sections() -> None:
    out = render_migration_md(V1, V2, title="Tokens v2")
    md = out["markdown"]
    assert "# Tokens v2" in md
    assert "## Renamed Tokens" in md
    assert "## Removed Tokens (Breaking)" in md
    assert "## Value Changes" in md
    assert "## Added Tokens" in md


def test_summarize_token_tree_counts_groups_and_aliases() -> None:
    tree = {
        "color": {
            "brand": {"$type": "color", "$value": "#2563eb"},
            "link": {"$type": "color", "$value": "{color.brand}"},
        },
        "space": {"sm": {"$type": "spacing", "$value": "8px"}},
    }
    summary = summarize_token_tree(tree)
    assert summary["token_count"] == 3
    assert summary["alias_count"] == 1
    assert summary["groups"] == {"color": 2, "space": 1}


def test_invalid_tree_raises_value_error() -> None:
    with pytest.raises(ValueError):
        diff_tokens([], {})  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("diff_tokens", {"v1": V1, "v2": V2})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
