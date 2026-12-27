"""Unit tests for cross_os_test_qa."""

from __future__ import annotations

import json
import pytest

from src.cross_os_test_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_encoding_calls,
    audit_python_portability,
    batch_audit_sources,
    explain_portability_rule,
    handle_tool_call,
    main,
)


def test_audit_python_portability_clean_module() -> None:
    src = (
        "from pathlib import Path\n"
        "import os, tempfile\n"
        "p = Path(tempfile.gettempdir()) / 'demo.txt'\n"
        "p.write_text('ok', encoding='utf-8')\n"
        "if os.name == 'posix':\n"
        "    uid = os.getuid()\n"
    )
    res = audit_python_portability(src, filename="clean.py")
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_python_portability_flags_all_hazards() -> None:
    src = (
        "import os\n"
        "from pathlib import Path\n"
        "txt = open('a.txt').read()\n"
        "parts = 'a/b'.split('/')\n"
        "joined = '/'.join(['a', 'b'])\n"
        "is_abs = txt.startswith('/')\n"
        "tmp = '/tmp/demo.txt'\n"
        "home = os.environ['HOME']\n"
        "uid = os.getuid()\n"
    )
    res = audit_python_portability(src)
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "MISSING_ENCODING" in codes
    assert "HARDCODED_SLASH_SPLIT" in codes
    assert "HARDCODED_SLASH_JOIN" in codes
    assert "UNGUARDED_LEADING_SLASH_CHECK" in codes
    assert "HARDCODED_TMP_LITERAL" in codes
    assert "NON_PORTABLE_HOME_ENV" in codes
    assert "POSIX_ONLY_OS_CALL" in codes


def test_audit_encoding_calls_ignores_binary_mode() -> None:
    src = (
        "from pathlib import Path\n"
        "raw = open('a.bin', 'rb').read()\n"
        "txt = Path('b.txt').read_text()\n"
        "ok = Path('c.txt').write_text('x', encoding='utf-8')\n"
    )
    rep = audit_encoding_calls(src)
    assert rep["status"] == "fail"
    assert rep["missing_count"] == 1


def test_audit_python_portability_syntax_error() -> None:
    rep = audit_python_portability("def broken(:\n    pass\n", filename="bad.py")
    assert rep["parse_ok"] is False
    assert rep["status"] == "fail"
    assert rep["findings"][0]["code"] == "SYNTAX_ERROR"


def test_batch_audit_sources_aggregates() -> None:
    rep = batch_audit_sources(
        {
            "ok.py": "txt = open('a', encoding='utf-8').read()\n",
            "bad.py": "import os\nos.getuid()\n",
        }
    )
    assert rep["file_count"] == 2
    assert rep["status"] == "fail"
    assert rep["failed_files"] == ["bad.py"]


def test_explain_portability_rule() -> None:
    single = explain_portability_rule("MISSING_ENCODING")
    assert single["code"] == "MISSING_ENCODING"
    assert "encoding='utf-8'" in single["rule"]["fix"]
    all_rules = explain_portability_rule()
    assert all_rules["rule_count"] >= 7
    with pytest.raises(ValueError, match="Unknown rule code"):
        explain_portability_rule("NO_SUCH_RULE")


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("audit_encoding_calls", {"source": "open('x', encoding='utf-8').close()\n"})
    assert res["status"] == "pass"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-test-qa"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
