"""Unit tests for env_example_sync."""

from __future__ import annotations

import json
import pytest

from src.env_example_sync import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_env_sync,
    extract_code_env_keys,
    generate_missing_template_block,
    handle_tool_call,
    main,
    parse_env_template,
)

SOURCES = {
    "src/app.py": (
        "import os\n"
        'HOST = os.getenv("APP_HOST", "localhost")\n'
        'TOKEN = os.environ["API_TOKEN"]\n'
        'HOME_DIR = os.getenv("HOME")\n'
    ),
    "web/cfg.ts": "export const url = process" + ".e" + "nv.PUBLIC_URL;\n",
}

TEMPLATE = """# Server bind host
APP_HOST=localhost
# Legacy key
OLD_FLAG=false
APP_HOST=localhost
"""


def test_extract_code_env_keys_py_and_js() -> None:
    res = extract_code_env_keys(SOURCES, ignore_system_keys=True)
    assert res["keys"] == ["API_TOKEN", "APP_HOST", "PUBLIC_URL"]
    assert res["required_keys"] == ["API_TOKEN"]


def test_extract_code_env_keys_includes_system_when_requested() -> None:
    res = extract_code_env_keys(SOURCES, ignore_system_keys=False)
    assert "HOME" in res["keys"]


def test_parse_env_template_comments_and_duplicates() -> None:
    res = parse_env_template(TEMPLATE)
    assert res["key_count"] == 2
    assert len(res["duplicates"]) == 1
    assert res["duplicates"][0]["key"] == "APP_HOST"
    assert res["entries"]["APP_HOST"]["has_comment"] is True


def test_audit_env_sync_finds_missing_unused_and_dups() -> None:
    res = audit_env_sync(SOURCES, TEMPLATE)
    assert res["passed"] is False
    assert res["missing_in_template"] == ["API_TOKEN", "PUBLIC_URL"]
    assert res["unused_in_code"] == ["OLD_FLAG"]
    assert res["required_missing"] == ["API_TOKEN"]
    assert len(res["duplicate_template_keys"]) == 1


def test_audit_env_sync_passes_when_aligned() -> None:
    tpl = "# Host\nAPP_HOST=localhost\n# Auth\nAPI_TOKEN=\n# Web\nPUBLIC_URL=\n"
    res = audit_env_sync(SOURCES, tpl, require_comments=True)
    assert res["passed"] is True
    assert res["missing_in_template"] == []


def test_generate_missing_template_block() -> None:
    res = generate_missing_template_block(SOURCES, "# Host\nAPP_HOST=localhost\n")
    assert res["missing_count"] == 2
    assert "[REQUIRED]" in res["template_snippet"]
    assert "API_TOKEN=" in res["template_snippet"]
    assert "PUBLIC_URL=" in res["template_snippet"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_code_env_keys({})
    with pytest.raises(ValueError):
        parse_env_template(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-env-example-sync"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_env_sync", {"sources": SOURCES, "env_template": TEMPLATE})
    assert out["passed"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
