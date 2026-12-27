"""Unit tests for diff_secret_audit."""

from __future__ import annotations

import json
import pytest

from src.diff_secret_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_diff_hygiene,
    evaluate_prepush_gate,
    handle_tool_call,
    main,
    measure_entropy_strings,
    scan_diff_credentials,
)


def _synth_api_token() -> str:
    return "s" + "k" + "-proj-demo" + "1234567890"


def _synth_vcs_token() -> str:
    return "g" + "hp" + "_" + "a1B2c3D4e5F6g7H8"


def _diff(path: str, added_lines: list[str]) -> str:
    header = [f"diff --git a/{path} b/{path}", f"+++ b/{path}", f"@@ -1,1 +1,{len(added_lines)} @@"]
    return "\n".join(header + [f"+{ln}" for ln in added_lines]) + "\n"


def test_scan_diff_credentials_detects_and_redacts() -> None:
    tok1 = _synth_api_token()
    tok2 = _synth_vcs_token()
    diff = _diff("src/cfg.py", [f'TOKEN_A = "{tok1}"', f'TOKEN_B = "{tok2}"'])
    res = scan_diff_credentials(diff)
    assert res["clean"] is False
    assert res["error_count"] >= 2
    serialized = json.dumps(res)
    assert tok1 not in serialized
    assert tok2 not in serialized


def test_scan_diff_credentials_ignores_placeholders() -> None:
    diff = _diff("src/cfg.py", ['api_key = "your_key_placeholder_here"'])
    res = scan_diff_credentials(diff)
    assert res["clean"] is True


def test_measure_entropy_strings() -> None:
    high = "aZ9!pQ2@mX7#kL4$vR8%nB3^"
    low = "aaaaaaaaaaaaaaaaaaaaaaaa"
    res = measure_entropy_strings([high, low], min_entropy=3.5, min_length=16)
    assert res["flagged_count"] == 1
    assert res["items"][0]["flagged"] is True
    assert res["items"][1]["flagged"] is False


def test_check_diff_hygiene_flags_markers_and_breakpoints() -> None:
    diff = _diff(
        "src/app.py",
        [
            "<<<<<<< HEAD",
            "breakpoint()",
            "print('debug')",
            "x = '" + ("a" * 420) + "'",
        ],
    )
    res = check_diff_hygiene(diff, max_line_length=400)
    rules = {f["rule"] for f in res["findings"]}
    assert "conflict_marker" in rules
    assert "python_breakpoint" in rules
    assert "python_debug_print" in rules
    assert "oversized_line_blob" in rules


def test_check_diff_hygiene_skips_test_prints() -> None:
    diff = _diff("tests/test_app.py", ["print('ok')"])
    res = check_diff_hygiene(diff, ignore_test_prints=True)
    assert res["finding_count"] == 0


def test_evaluate_prepush_gate_block_and_pass() -> None:
    clean_diff = _diff("src/ok.py", ["def add(a, b):", "    return a + b"])
    ok = evaluate_prepush_gate(clean_diff)
    assert ok["decision"] == "pass"
    assert ok["allow_push"] is True

    bad_diff = _diff("src/bad.py", [f'KEY = "{_synth_api_token()}"'])
    bad = evaluate_prepush_gate(bad_diff)
    assert bad["decision"] == "block"
    assert bad["allow_push"] is False


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        scan_diff_credentials("   ")
    with pytest.raises(ValueError):
        measure_entropy_strings("not-a-list")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-diff-secret-audit"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("evaluate_prepush_gate", {"diff_text": _diff("a.py", ["x = 1"])})
    assert out["decision"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
