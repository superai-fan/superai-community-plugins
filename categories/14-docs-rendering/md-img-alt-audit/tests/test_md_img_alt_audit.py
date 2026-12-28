"""Unit tests for md-img-alt-audit plugin."""

from __future__ import annotations

import json

import pytest

from src.md_img_alt_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_image_refs,
    extract_images,
    handle_tool_call,
    main,
    render_image_audit_markdown,
    suggest_alt_text,
)

SAMPLE_MD = """# Architecture

![System topology overview](assets/topology.svg)
![](assets/missing_alt.bmp)
![screenshot](https://media.example.com/demo.png)
<img src="assets/big.png" alt="big.png">

```md
![](assets/in_code_fence.png)
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-img-alt-audit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_images",
        "audit_image_refs",
        "suggest_alt_text",
        "render_image_audit_markdown",
    }


def test_extract_images_skips_code_fence() -> None:
    res = extract_images(SAMPLE_MD)
    assert res["image_count"] == 4
    srcs = [i["src"] for i in res["images"]]
    assert "assets/in_code_fence.png" not in srcs


def test_audit_image_refs_flags_all_issues() -> None:
    res = audit_image_refs(
        SAMPLE_MD,
        existing_assets=["assets/topology.svg", "assets/big.png"],
        asset_sizes_kb={"assets/big.png": 820.0},
        max_size_kb=500.0,
    )
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"missing_alt", "unoptimized_format", "missing_asset", "generic_alt", "external_hotlink", "oversized_image"}.issubset(codes)


def test_audit_clean_doc() -> None:
    md = "![Release dashboard metrics](assets/dash.webp)\n"
    res = audit_image_refs(md, existing_assets=["assets/dash.webp"])
    assert res["valid"] is True
    assert res["score"] == 100.0


def test_suggest_alt_text() -> None:
    res = suggest_alt_text(SAMPLE_MD)
    assert res["suggestion_count"] == 3
    assert "Architecture" in res["suggestions"][0]["suggested_alt"]


def test_render_image_audit_markdown() -> None:
    rep = render_image_audit_markdown(SAMPLE_MD, title="Doc Img QA")
    assert "# Doc Img QA" in rep["markdown"]
    assert "`missing_alt`" in rep["markdown"]


def test_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        extract_images(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_images", {"markdown": SAMPLE_MD})
    assert res["image_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
