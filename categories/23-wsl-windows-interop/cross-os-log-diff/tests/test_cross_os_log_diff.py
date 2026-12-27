"""Unit tests for cross_os_log_diff."""

from __future__ import annotations

import json
import pytest

from src.cross_os_log_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_cross_os_logs,
    extract_log_errors,
    handle_tool_call,
    main,
    normalize_build_log,
    summarize_log_noise,
)

BS = chr(92)


def test_normalize_build_log_strips_noise_and_folds_paths() -> None:
    win_log = f"2026-12-26T10:00:01Z \x1b[32mPASS\x1b[0m e:{BS}app{BS}test_a.py 0x7fff12ab in 0.42s  \r\n"
    res = normalize_build_log(win_log)
    assert res["line_count"] == 1
    assert res["lines"][0] == "<TS> PASS <DRIVE:e>/app/test_a.py <ADDR> in <DUR>"
    assert res["noise_removed"]["ansi_escapes"] == 2
    assert res["noise_removed"]["crlf_count"] == 1


def test_diff_cross_os_logs_equivalent_despite_noise() -> None:
    win_log = f"2026-12-26T10:00:00Z \x1b[32mOK\x1b[0m e:{BS}proj{BS}a.py 0.12s\r\n"
    wsl_log = "2026-12-26T14:22:10Z OK /mnt/e/proj/a.py 0.91s\n"
    diff = diff_cross_os_logs(win_log, wsl_log)
    assert diff["equivalent"] is True
    assert diff["similarity"] == 1.0
    assert diff["added_lines"] == 0
    assert diff["removed_lines"] == 0


def test_diff_cross_os_logs_detects_real_diff() -> None:
    diff = diff_cross_os_logs("PASS a\nPASS b\n", "PASS a\nFAIL b\n", ignore_blank_lines=True)
    assert diff["equivalent"] is False
    assert diff["added_lines"] == 1
    assert diff["removed_lines"] == 1
    assert "-PASS b" in diff["unified_diff"]
    assert "+FAIL b" in diff["unified_diff"]


def test_extract_log_errors_and_warnings() -> None:
    log = "INFO boot\nWARNING slow disk\nERROR missing module\nTRACEBACK boom\n"
    both = extract_log_errors(log, include_warnings=True)
    assert both["status"] == "fail"
    assert both["error_count"] == 2
    assert both["warning_count"] == 1
    only_err = extract_log_errors(log, include_warnings=False)
    assert only_err["warning_count"] == 0


def test_summarize_log_noise_counts() -> None:
    raw = f"\x1b[31mFAIL\x1b[0m 12:34:56 e:{BS}x 150ms 0xabcdef\r\n"
    stats = summarize_log_noise(raw)
    assert stats["ansi_escapes"] == 2
    assert stats["clock_timestamps"] == 1
    assert stats["durations"] == 1
    assert stats["hex_addresses"] == 1
    assert stats["backslashes"] == 1
    assert stats["crlf_count"] == 1


def test_normalize_optional_toggles() -> None:
    res = normalize_build_log("12:00:00 1.5s", strip_timestamps=False, strip_durations=False)
    assert res["lines"][0] == "12:00:00 1.5s"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="string"):
        summarize_log_noise(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-log-diff"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("extract_log_errors", {"log_text": "INFO clean\n"})
    assert out["status"] == "pass"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
