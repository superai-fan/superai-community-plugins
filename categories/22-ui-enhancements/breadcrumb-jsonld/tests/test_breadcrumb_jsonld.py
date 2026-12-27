"""Unit tests for superai-breadcrumb-jsonld."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_breadcrumb_bundle,
    build_breadcrumb_jsonld,
    derive_items_from_path,
    handle_tool_call,
    validate_breadcrumb_jsonld,
)
from src.breadcrumb_jsonld import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-breadcrumb-jsonld"
    assert [t["name"] for t in TOOL_SPEC] == [
        "derive_items_from_path",
        "build_breadcrumb_jsonld",
        "build_breadcrumb_bundle",
        "validate_breadcrumb_jsonld",
    ]


def test_derive_items_from_path() -> None:
    res = derive_items_from_path("/docs/guides/quick-start?ref=1", home_label="Home", label_overrides={"docs": "Documentation"})
    assert res["item_count"] == 4
    assert res["items"][0] == {"name": "Home", "path": "/"}
    assert res["items"][1]["name"] == "Documentation"
    assert res["items"][3]["name"] == "Quick Start"


def test_build_breadcrumb_jsonld() -> None:
    items = [{"name": "Home", "path": "/"}, {"name": "Docs", "path": "/docs"}]
    res = build_breadcrumb_jsonld(items, base_url="https://example.com", include_current_url=False)
    elems = res["jsonld"]["itemListElement"]
    assert elems[0]["item"] == "https://example.com/"
    assert "item" not in elems[1]


def test_build_breadcrumb_bundle_xss_safe() -> None:
    items = [{"name": "Home", "path": "/"}, {"name": "</script><b>X</b>", "path": "/x"}]
    res = build_breadcrumb_bundle(items, base_url="https://example.com")
    assert 'aria-current="page"' in res["nav_html"]
    assert "&lt;/script&gt;&lt;b&gt;X&lt;/b&gt;" in res["nav_html"]
    assert "<\\/script>" in res["script_html"]


def test_validate_breadcrumb_jsonld_valid() -> None:
    built = build_breadcrumb_jsonld([{"name": "Home", "path": "/"}, {"name": "API", "path": "/api"}])
    res = validate_breadcrumb_jsonld(built["jsonld"])
    assert res["valid"] is True
    assert res["score"] == 100


def test_validate_breadcrumb_jsonld_catches_errors() -> None:
    bad = {
        "@context": "https://example.org",
        "@type": "List",
        "itemListElement": [
            {"@type": "Thing", "position": 2, "name": "", "item": "/relative"},
            {"@type": "ListItem", "position": 2, "name": "Two"},
        ],
    }
    res = validate_breadcrumb_jsonld(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert res["valid"] is False
    assert {"invalid-context", "invalid-type", "non-sequential-position", "duplicate-position", "missing-name", "invalid-url"} <= rules


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Invalid base_url"):
        build_breadcrumb_jsonld([{"name": "Home", "path": "/"}], base_url="not-a-url")
    with pytest.raises(ValueError, match="non-empty"):
        derive_items_from_path("   ")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("derive_items_from_path", {"path": "/a/b"})
    assert res["item_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
