"""Unit tests for ipc-pipe-schema."""

from __future__ import annotations

import json
import pytest

from src.ipc_pipe_schema import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_id_pairing,
    frame_jsonrpc_messages,
    handle_tool_call,
    main,
    validate_content_length_stream,
    validate_ndjson_stream,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ipc-pipe-schema"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_ndjson_stream",
        "validate_content_length_stream",
        "check_id_pairing",
        "frame_jsonrpc_messages",
    }


def test_validate_ndjson_stream_clean_roundtrip() -> None:
    transcript = (
        '{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
        '{"jsonrpc":"2.0","method":"notify","params":{}}\n'
        '{"jsonrpc":"2.0","id":1,"result":{"ok":true}}\n'
    )
    res = validate_ndjson_stream(transcript)
    assert res["valid"] is True
    assert res["kinds"] == {"request": 1, "notification": 1, "response": 1, "invalid": 0}
    assert res["pairing"]["clean"] is True


def test_validate_ndjson_stream_catches_errors_and_crlf() -> None:
    transcript = (
        '{"jsonrpc":"1.0","id":true,"method":"bad"}\r\n'
        '{"jsonrpc":"2.0","id":2,"result":{},"error":{"code":-1,"message":"x"}}\r\n'
        "{broken json\r\n"
        '{"jsonrpc":"2.0","result":{}}\r\n'
    )
    res = validate_ndjson_stream(transcript)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "CRLF_LINE_ENDINGS" in codes
    assert "INVALID_JSONRPC_VERSION" in codes
    assert "MALFORMED_ID_TYPE" in codes
    assert "BOTH_RESULT_AND_ERROR" in codes
    assert "INVALID_JSON" in codes
    assert "RESPONSE_MISSING_ID" in codes


def test_frame_and_validate_content_length_utf8() -> None:
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "echo", "params": {"text": "你好WSL"}},
        {"jsonrpc": "2.0", "id": 1, "result": {"ok": True}},
    ]
    framed = frame_jsonrpc_messages(msgs, framing="content_length")
    assert framed["byte_lengths"][0] > len(json.dumps(msgs[0], separators=(",", ":"), ensure_ascii=False))
    checked = validate_content_length_stream(framed["encoded"])
    assert checked["valid"] is True
    assert checked["frame_count"] == 2
    assert checked["pairing"]["clean"] is True


def test_validate_content_length_detects_truncation_and_bad_sep() -> None:
    trunc = 'Content-Length: 99\r\n\r\n{"jsonrpc":"2.0","id":1}'
    res_trunc = validate_content_length_stream(trunc)
    assert res_trunc["valid"] is False
    assert any(f["code"] == "TRUNCATED_FRAME" for f in res_trunc["findings"])

    body = '{"jsonrpc":"2.0","id":1,"method":"ping"}'
    lf_only = f"Content-Length: {len(body)}\n\n{body}"
    res_lf = validate_content_length_stream(lf_only)
    assert res_lf["valid"] is True
    assert any(f["code"] == "LF_ONLY_HEADER_SEPARATOR" for f in res_lf["findings"])


def test_validate_content_length_detects_drift() -> None:
    # Claim shorter byte length than body to simulate CRLF/byte drift.
    drifted = 'Content-Length: 20\r\n\r\n{"jsonrpc":"2.0","id":1,"method":"ping"}'
    res = validate_content_length_stream(drifted)
    assert res["valid"] is False
    assert any(f["code"] == "CONTENT_LENGTH_BODY_ERROR" for f in res["findings"])


def test_check_id_pairing_flags_duplicates_and_orphans() -> None:
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "a"},
        {"jsonrpc": "2.0", "id": 1, "method": "b"},
        {"jsonrpc": "2.0", "id": 2, "method": "c"},
        {"jsonrpc": "2.0", "id": 1, "result": {}},
        {"jsonrpc": "2.0", "id": 9, "result": {}},
    ]
    res = check_id_pairing(msgs)
    assert res["clean"] is False
    assert res["duplicate_request_ids"] == [1]
    assert res["unanswered_request_ids"] == [2]
    assert res["orphan_response_ids"] == [9]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    framed = handle_tool_call(
        "frame_jsonrpc_messages",
        {"messages": [{"jsonrpc": "2.0", "id": 1, "method": "ping"}], "framing": "ndjson"},
    )
    assert framed["encoded"].endswith("\n")
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        frame_jsonrpc_messages([], framing="xml")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
