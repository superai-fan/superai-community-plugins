"""Unit tests for py-doc-examples."""

from __future__ import annotations

import json
import pytest

from src.py_doc_examples import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_example_coverage,
    extract_doc_examples,
    handle_tool_call,
    lint_doc_examples,
    main,
    render_doc_example_report,
)


CLEAN_SAMPLE = '''
"""Demo math helpers.

```python
result = add(2, 3)
print(result)
```
"""

def add(left, right):
    """Add two values.

    >>> value = add(1, 2)
    >>> add(value, 4)
    7
    """
    return left + right


def helper_no_doc(item):
    return item
'''

BROKEN_SAMPLE = '''
def greet(name):
    """Greeting example.

    >>> greet("world"
    'hi'
    """
    return f"hi {name}"


def call_missing():
    """References a stale symbol.

    >>> obsolete_fn(123)
    123
    """
    return 123
'''


def test_extract_doc_examples_finds_doctest_and_fenced():
    res = extract_doc_examples(CLEAN_SAMPLE, filename="math_demo.py")
    assert res["doctest_count"] == 2
    assert res["fenced_count"] == 1
    assert res["example_count"] == 3


def test_lint_doc_examples_passes_clean_session_bindings():
    res = lint_doc_examples(CLEAN_SAMPLE, filename="math_demo.py")
    assert res["passed"] is True
    assert res["syntax_error_count"] == 0
    assert res["unresolved_symbol_count"] == 0


def test_lint_doc_examples_catches_syntax_and_unresolved_symbols():
    res = lint_doc_examples(BROKEN_SAMPLE, filename="broken.py")
    assert res["passed"] is False
    assert res["syntax_error_count"] == 1
    assert res["unresolved_symbol_count"] == 1
    rules = {f["rule"] for f in res["findings"]}
    assert rules == {"syntax_error", "unresolved_symbol"}


def test_lint_doc_examples_respects_extra_allowed_symbols():
    res = lint_doc_examples(BROKEN_SAMPLE, extra_allowed_symbols=["obsolete_fn"])
    assert res["syntax_error_count"] == 1
    assert res["unresolved_symbol_count"] == 0


def test_check_example_coverage_reports_covered_and_missing():
    cov = check_example_coverage(CLEAN_SAMPLE)
    assert cov["total_public_symbols"] == 2
    assert cov["covered_symbols"] == ["add"]
    assert cov["missing_symbols"] == ["helper_no_doc"]
    assert cov["coverage_pct"] == 50.0


def test_render_doc_example_report_markdown():
    rep = render_doc_example_report(BROKEN_SAMPLE, filename="broken.py")
    md = rep["markdown"]
    assert "# Docstring Example Report: broken.py" in md
    assert "syntax_error" in md
    assert "obsolete_fn" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="syntax error"):
        extract_doc_examples("def bad(:\n    pass\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("no_such_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("lint_doc_examples", {"source": CLEAN_SAMPLE})
    assert res["passed"] is True
    assert PLUGIN_ID == "superai-py-doc-examples"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "extract_doc_examples",
        "lint_doc_examples",
        "check_example_coverage",
        "render_doc_example_report",
    }
