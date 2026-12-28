"""Unit tests for win-env-dotenv-qa."""

from __future__ import annotations

import json
import pytest

from src.win_env_dotenv_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_env_template,
    compare_template_parity,
    handle_tool_call,
    main,
    normalize_env_template,
    validate_against_schema,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-env-dotenv-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_env_template",
        "compare_template_parity",
        "validate_against_schema",
        "normalize_env_template",
    }


def test_audit_env_template_clean() -> None:
    text = "# Service port\nAPP_PORT=3000\n# Token placeholder\nAPI_TOKEN=<your_token_here>\n"
    res = audit_env_template(text, require_comments=True)
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_env_template_detects_bom_crlf_dups_and_unsafe_secret() -> None:
    text = (
        "\ufeff"
        "lower_key=1\r\n"
        "APP_PORT=3000\r\n"
        "APP_PORT=3001\r\n"
        "export FLAG=true\r\n"
        'UNMATCHED="hello\r\n'
        "GREETING=hello world\r\n"
        "API_TOKEN=demo_value_99887766\r\n"
        "NO_EQUALS_LINE\r\n"
    )
    res = audit_env_template(text, require_comments=True)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "UTF8_BOM_PRESENT" in codes
    assert "CRLF_LINE_ENDINGS" in codes
    assert "NON_UPPERCASE_KEY" in codes
    assert "DUPLICATE_KEY" in codes
    assert "EXPORT_PREFIX_IN_TEMPLATE" in codes
    assert "MISMATCHED_QUOTES" in codes
    assert "UNQUOTED_WHITESPACE" in codes
    assert "UNSAFE_SENSITIVE_VALUE" in codes
    assert "MISSING_EQUALS" in codes
    assert "MISSING_DOC_COMMENT" in codes


def test_compare_template_parity() -> None:
    base = "APP_PORT=3000\nLOG_LEVEL=info\nFEATURE_X=true\n"
    target = "APP_PORT=three_thousand\nFEATURE_X=true\nNEW_KEY=1\n"
    res = compare_template_parity(base, target)
    assert res["in_sync"] is False
    assert res["missing_in_target"] == ["LOG_LEVEL"]
    assert res["extra_in_target"] == ["NEW_KEY"]
    assert res["type_drifts"] == [{"key": "APP_PORT", "base_type": "int", "target_type": "string"}]


def test_validate_against_schema_pass_and_fail() -> None:
    schema = {
        "APP_PORT": {"required": True, "type": "int"},
        "LOG_LEVEL": {"required": True, "type": "string", "enum": ["debug", "info", "warn"]},
        "PUBLIC_URL": {"required": True, "type": "url", "pattern": r"^https://"},
    }
    good = "APP_PORT=3000\nLOG_LEVEL=info\nPUBLIC_URL=https://example.test\n"
    assert validate_against_schema(good, schema)["valid"] is True

    bad = "APP_PORT=abc\nLOG_LEVEL=verbose\n"
    res = validate_against_schema(bad, schema)
    assert res["valid"] is False
    codes = {v["code"] for v in res["violations"]}
    assert codes == {"TYPE_MISMATCH", "ENUM_VIOLATION", "MISSING_REQUIRED_KEY"}


def test_normalize_env_template_strips_bom_crlf_and_sorts() -> None:
    raw = "\ufeffZ_KEY=hello world\r\nA_KEY=1\r\nA_KEY=2\r\n"
    res = normalize_env_template(raw, sort_keys=True)
    assert res["bom_removed"] is True
    assert res["crlf_converted"] == 3
    assert res["removed_duplicates"] == ["A_KEY"]
    assert res["normalized_content"] == 'A_KEY=1\nZ_KEY="hello world"\n'


def test_compare_template_parity_in_sync() -> None:
    txt = "APP_PORT=8080\nDEBUG=false\n"
    res = compare_template_parity(txt, txt)
    assert res["in_sync"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_env_template", {"content": "APP_PORT=3000\n"})
    assert res["valid"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
