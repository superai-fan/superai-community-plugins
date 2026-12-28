"""Unit tests for md-link-ref-norm plugin."""

from __future__ import annotations

import json

import pytest

from src.md_link_ref_norm import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_reference_links,
    handle_tool_call,
    inline_to_reference,
    list_link_inventory,
    main,
    reference_to_inline,
)

INLINE_DOC = """# Guide

See [Docs](https://docs.example.com) and [More Docs](https://docs.example.com).
Also check [API](https://api.example.com "API Spec") and `skip [Code](https://skip.example.com)`.
Keep ![Alt](assets/img.png) intact.

```md
[Fenced](https://fence.example.com)
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-link-ref-norm"
    assert {t["name"] for t in TOOL_SPEC} == {
        "inline_to_reference",
        "reference_to_inline",
        "audit_reference_links",
        "list_link_inventory",
    }


def test_inline_to_reference_deduplicates_and_skips_code() -> None:
    res = inline_to_reference(INLINE_DOC, label_prefix="r", sort_defs=True)
    assert res["converted_count"] == 3
    assert res["definition_count"] == 2
    assert "[Docs][r1]" in res["markdown"]
    assert "[More Docs][r1]" in res["markdown"]
    assert "`skip [Code](https://skip.example.com)`" in res["markdown"]
    assert "![Alt](assets/img.png)" in res["markdown"]
    assert "[Fenced](https://fence.example.com)" in res["markdown"]


def test_reference_to_inline_roundtrip() -> None:
    refs = inline_to_reference(INLINE_DOC, label_prefix="r")
    back = reference_to_inline(refs["markdown"])
    assert back["expanded_count"] == 3
    assert back["unresolved_labels"] == []
    assert "[Docs](https://docs.example.com)" in back["markdown"]
    assert '[API](https://api.example.com "API Spec")' in back["markdown"]


def test_audit_reference_links_catches_all() -> None:
    md = """Visit [Good][ok], [Missing][nope].

[ok]: https://ok.example.com
[ok]: https://dup.example.com
[dup2]: https://dup.example.com
[unused]: https://unused.example.com
"""
    res = audit_reference_links(md)
    assert res["valid"] is False
    assert res["undefined_labels"] == ["nope"]
    assert res["duplicate_labels"] == ["ok"]
    assert "unused" in res["unused_defs"]
    assert len(res["duplicate_urls"]) == 1


def test_list_link_inventory() -> None:
    inv = list_link_inventory(INLINE_DOC)
    assert inv["inline_count"] == 3
    assert inv["unique_url_count"] == 2


def test_reference_to_inline_shortcut_and_unused() -> None:
    md = "Read [Guide][].\n\n[guide]: https://guide.example.com\n[extra]: https://extra.example.com\n"
    out = reference_to_inline(md)
    assert "[Guide](https://guide.example.com)" in out["markdown"]
    assert out["preserved_unused_defs"] == ["extra"]


def test_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        inline_to_reference(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("list_link_inventory", {"markdown": INLINE_DOC})
    assert res["unique_url_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
