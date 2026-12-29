"""Unit tests for wsl-path-env-lint."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_env_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_entrypoint,
    audit_entrypoint_batch,
    handle_tool_call,
    main,
    render_wrapper_script,
    suggest_shebang,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-path-env-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_entrypoint",
        "audit_entrypoint_batch",
        "suggest_shebang",
        "render_wrapper_script",
    }


def test_audit_entrypoint_clean() -> None:
    script = '#!/usr/bin/env bash\npython3 main.py "$@"\n'
    res = audit_entrypoint("run.sh", script, mode="0755")
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_entrypoint_detects_bom_crlf_and_mode() -> None:
    script = "\ufeff#!/usr/local/bin/python3 -u\r\nrun $@\r\n"
    res = audit_entrypoint("bad.py", script, mode="0646")
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "UTF8_BOM_BEFORE_SHEBANG",
        "CRLF_SHEBANG_BREAKAGE",
        "HARDCODED_INTERPRETER_PATH",
        "MISSING_EXECUTE_BIT",
        "WORLD_WRITABLE_SCRIPT",
        "UNQUOTED_WRAPPER_ARGS",
    } <= codes


def test_audit_entrypoint_env_multi_arg_and_missing_shebang() -> None:
    multi = audit_entrypoint("a.sh", "#!/usr/bin/env python3 -u\n", mode="0755")
    assert any(f["code"] == "ENV_MULTI_ARG_PORTABILITY" for f in multi["findings"])

    missing = audit_entrypoint("b.sh", "echo hi\n", mode="0755")
    assert any(f["code"] == "MISSING_SHEBANG" for f in missing["findings"])


def test_audit_entrypoint_batch() -> None:
    res = audit_entrypoint_batch([
        {"filename": "ok.sh", "content": "#!/bin/sh\necho ok\n", "mode": "0755"},
        {"filename": "bad.sh", "content": "#!/bin/sh\necho bad\n", "mode": "0644"},
    ])
    assert res["total_entries"] == 2
    assert res["passed_count"] == 1
    assert res["failed_count"] == 1
    assert res["all_valid"] is False


def test_suggest_shebang() -> None:
    assert suggest_shebang("python")["shebang"] == "#!/usr/bin/env python3"
    assert suggest_shebang("sh")["shebang"] == "#!/bin/sh"
    assert suggest_shebang("customlang")["known_runtime"] is False


def test_render_wrapper_script() -> None:
    res = render_wrapper_script(
        target_command="/opt/tools/cli",
        runtime="sh",
        working_dir="/srv/projects/app",
        env_vars={"APP_MODE": "dev"},
    )
    assert res["audit"]["valid"] is True
    assert "export APP_MODE='dev'" in res["script"]
    assert '"/opt/tools/cli"' not in res["script"]
    assert '/opt/tools/cli "$@"' in res["script"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("suggest_shebang", {"runtime": "node"})
    assert res["shebang"] == "#!/usr/bin/env node"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
