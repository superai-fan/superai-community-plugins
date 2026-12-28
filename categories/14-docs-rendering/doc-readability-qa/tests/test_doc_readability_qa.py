"""Unit tests for doc-readability-qa plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_readability_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_readability_metrics,
    handle_tool_call,
    lint_tech_doc_style,
    main,
    render_qa_report_markdown,
    score_doc_quality,
)

CLEAR_DOC = """# Quick Start
Install the tool in two steps.
Run the check command on your project folder.
Read the summary output and fix warnings.

```bash
echo ok
```

## 中文说明
先安装工具，再执行检查命令。
查看输出结果并按提示修复问题。
"""

NOISY_DOC = """# Title
### Skipped Heading

The configuration file is generated and was validated seamlessly to leverage synergy across teams when the system initializes many complex background tasks in parallel during peak traffic hours.

```
unlabeled block
```

我们要拉通各团队并对齐一下颗粒度，同时沉淀下来完整方法论，这个超长的中文句子包含了非常多修饰语和重复表达导致读者很难一口气理解核心意思。
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-doc-readability-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_readability_metrics",
        "lint_tech_doc_style",
        "score_doc_quality",
        "render_qa_report_markdown",
    }


def test_compute_readability_metrics_bilingual() -> None:
    m = compute_readability_metrics(CLEAR_DOC)
    assert m["english"]["word_count"] > 10
    assert m["english"]["flesch_reading_ease"] > 50
    assert m["chinese"]["char_count"] > 15
    assert m["chinese"]["sentence_count"] == 2


def test_lint_tech_doc_style_clean_doc() -> None:
    res = lint_tech_doc_style(CLEAR_DOC)
    assert res["unlabeled_fences"] == 0
    assert res["finding_count"] == 0


def test_lint_tech_doc_style_catches_issues() -> None:
    res = lint_tech_doc_style(NOISY_DOC, max_en_sentence_words=20, max_zh_sentence_chars=35)
    codes = {f["code"] for f in res["findings"]}
    assert "HEADING_JUMP" in codes
    assert "UNLABELED_CODE_FENCE" in codes
    assert "PASSIVE_VOICE" in codes
    assert "JARGON_FILLER" in codes
    assert "LONG_EN_SENTENCE" in codes
    assert "LONG_ZH_SENTENCE" in codes


def test_score_doc_quality_compares_clean_vs_noisy() -> None:
    good = score_doc_quality(CLEAR_DOC)
    bad = score_doc_quality(NOISY_DOC)
    assert good["score"] >= 90
    assert good["grade"] == "A"
    assert bad["score"] < good["score"]


def test_render_qa_report_markdown() -> None:
    out = render_qa_report_markdown(NOISY_DOC, title="Spec Review")
    assert "# Spec Review" in out["markdown"]
    assert "Top Recommendations" in out["markdown"]


def test_compute_metrics_empty_markdown() -> None:
    m = compute_readability_metrics("")
    assert m["english"]["word_count"] == 0
    assert m["chinese"]["char_count"] == 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("score_doc_quality", {"markdown": CLEAR_DOC})
    assert out["grade"] == "A"
