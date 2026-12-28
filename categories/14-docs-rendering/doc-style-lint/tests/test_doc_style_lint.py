"""Unit tests for doc-style-lint plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_style_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    fix_cjk_spacing,
    handle_tool_call,
    lint_doc_style,
    main,
    normalize_whitespace,
    render_style_report,
)

MESSY_MD = """# 文档规范

使用Python3构建API服务,支持JSON格式。  
这里有  两个空格和“弯引号”。

```text
使用Python3不处理代码块  
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-style-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_doc_style",
        "fix_cjk_spacing",
        "normalize_whitespace",
        "render_style_report",
    }


def test_lint_doc_style_detects_rules() -> None:
    res = lint_doc_style(MESSY_MD)
    assert res["issue_count"] >= 4
    rules = set(res["by_rule"].keys())
    assert {"cjk_latin_spacing", "mixed_punctuation", "trailing_whitespace", "double_space", "curly_quote"}.issubset(rules)


def test_lint_clean_doc_scores_100() -> None:
    clean = "# 文档规范\n\n使用 Python 3 构建 API 服务，支持 JSON 格式。\n"
    res = lint_doc_style(clean)
    assert res["score"] == 100.0
    assert res["issue_count"] == 0


def test_fix_cjk_spacing_skips_code() -> None:
    out = fix_cjk_spacing("使用Python3处理`JSON数据`和API。\n\n```\n使用Python3\n```\n")
    assert out["changed_lines"] == 1
    assert "使用 Python3 处理`JSON数据`和 API。" in out["markdown"]
    assert "```\n使用Python3\n```" in out["markdown"]


def test_normalize_whitespace() -> None:
    out = normalize_whitespace("Hello   world  \n\tindented\n```\nkeep   spaces  \n```\n")
    assert out["changed_lines"] == 2
    assert "Hello world\n" in out["markdown"]
    assert "keep   spaces  " in out["markdown"]


def test_render_style_report() -> None:
    rep = render_style_report(MESSY_MD, title="Style Check")
    assert "# Style Check" in rep["markdown"]
    assert "## Summary by Rule" in rep["markdown"]


def test_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        lint_doc_style(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("fix_cjk_spacing", {"markdown": "用Go写CLI"})
    assert res["markdown"] == "用 Go 写 CLI"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
