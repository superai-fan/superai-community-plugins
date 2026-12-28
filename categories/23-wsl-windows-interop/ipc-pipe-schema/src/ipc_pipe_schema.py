#!/usr/bin/env python3
"""Cross-OS JSON-RPC & Stdio Framing Validator (pure Python 3.12 stdlib).

Offline validator and framer for NDJSON and Content-Length JSON-RPC 2.0
stdio transcripts (MCP/LSP), catching CRLF drift and envelope violations.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ipc-pipe-schema"

CONTENT_LENGTH_RE = re.compile(r"^Content-Length:[ \t]*(\d+)[ \t]*$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_ndjson_stream",
        "description": (
            "Validate newline-delimited JSON-RPC 2.0 stdio transcripts for CRLF "
            "endings, JSON parse errors, envelope conformance, and ID pairing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "validate_content_length_stream",
        "description": (
            "Validate Content-Length framed JSON-RPC 2.0 streams (MCP/LSP), "
            "detecting UTF-8 byte-length drift, CRLF header issues, and truncation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "check_id_pairing",
        "description": (
            "Cross-check JSON-RPC request and response IDs to detect duplicate IDs, "
            "unanswered request messages, and orphaned responses."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["messages"],
        },
    },
    {
        "name": "frame_jsonrpc_messages",
        "description": (
            "Encode JSON-RPC 2.0 message objects into canonical LF NDJSON or "
            "exact UTF-8 byte-counted Content-Length frames."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "framing": {
                    "type": "string",
                    "enum": ["ndjson", "content_length"],
                    "default": "content_length",
                },
            },
            "required": ["messages"],
        },
    },
]


def _classify_message(msg: Any, index: int) -> tuple[str, list[dict[str, Any]]]:
    findings: list[dict[str, Any]] = []
    if not isinstance(msg, dict):
        findings.append({
            "code": "NON_OBJECT_MESSAGE",
            "severity": "error",
            "index": index,
            "message": "JSON-RPC message must be a JSON object.",
        })
        return "invalid", findings

    if msg.get("jsonrpc") != "2.0":
        findings.append({
            "code": "INVALID_JSONRPC_VERSION",
            "severity": "error",
            "index": index,
            "message": f"Expected jsonrpc='2.0', got {msg.get('jsonrpc')!r}.",
        })

    has_method = "method" in msg
    has_result = "result" in msg
    has_error = "error" in msg
    has_id = "id" in msg

    if has_id:
        mid = msg["id"]
        if isinstance(mid, bool) or not isinstance(mid, (str, int, type(None))):
            findings.append({
                "code": "MALFORMED_ID_TYPE",
                "severity": "error",
                "index": index,
                "message": f"JSON-RPC id must be string, integer, or null; got {type(mid).__name__}.",
            })

    if has_method:
        if not isinstance(msg["method"], str) or not msg["method"].strip():
            findings.append({
                "code": "INVALID_METHOD_NAME",
                "severity": "error",
                "index": index,
                "message": "JSON-RPC method must be a non-empty string.",
            })
        if has_result or has_error:
            findings.append({
                "code": "MIXED_REQUEST_AND_RESPONSE",
                "severity": "error",
                "index": index,
                "message": "Message cannot contain both method and result/error.",
            })
        if "params" in msg and not isinstance(msg["params"], (dict, list)):
            findings.append({
                "code": "INVALID_PARAMS_TYPE",
                "severity": "error",
                "index": index,
                "message": "params must be an array or object when present.",
            })
        kind = "request" if has_id else "notification"
        return kind, findings

    if has_result and has_error:
        findings.append({
            "code": "BOTH_RESULT_AND_ERROR",
            "severity": "error",
            "index": index,
            "message": "Response cannot contain both result and error.",
        })
        return "response", findings

    if has_result or has_error:
        if not has_id:
            findings.append({
                "code": "RESPONSE_MISSING_ID",
                "severity": "error",
                "index": index,
                "message": "Response message must include an id field.",
            })
        if has_error:
            err_obj = msg["error"]
            if not isinstance(err_obj, dict) or not isinstance(err_obj.get("code"), int) or not isinstance(err_obj.get("message"), str):
                findings.append({
                    "code": "INVALID_ERROR_OBJECT",
                    "severity": "error",
                    "index": index,
                    "message": "error object must contain integer code and string message.",
                })
        return "response", findings

    findings.append({
        "code": "UNKNOWN_ENVELOPE_SHAPE",
        "severity": "error",
        "index": index,
        "message": "Message lacks method, result, or error field.",
    })
    return "invalid", findings


def check_id_pairing(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Check duplicate IDs, unanswered request messages, and orphaned responses."""
    if not isinstance(messages, list):
        raise ValueError("messages must be a list of objects")

    seen_reqs: set[Any] = set()
    seen_resps: set[Any] = set()
    duplicate_req_ids: list[Any] = []
    duplicate_resp_ids: list[Any] = []
    unmatched_req_ids: list[Any] = []
    orphan_resp_ids: list[Any] = []
    notifications = 0

    for msg in messages:
        if not isinstance(msg, dict):
            continue
        if "method" in msg:
            if "id" not in msg or msg["id"] is None:
                notifications += 1
                continue
            mid = msg["id"]
            if mid in seen_reqs:
                duplicate_req_ids.append(mid)
            seen_reqs.add(mid)
        elif "result" in msg or "error" in msg:
            mid = msg.get("id")
            if mid is None:
                continue
            if mid in seen_resps:
                duplicate_resp_ids.append(mid)
            seen_resps.add(mid)

    unmatched_req_ids = [mid for mid in sorted(seen_reqs, key=str) if mid not in seen_resps]
    orphan_resp_ids = [mid for mid in sorted(seen_resps, key=str) if mid not in seen_reqs]
    clean = not (duplicate_req_ids or duplicate_resp_ids or unmatched_req_ids or orphan_resp_ids)

    return {
        "clean": clean,
        "request_count": len(seen_reqs),
        "response_count": len(seen_resps),
        "notification_count": notifications,
        "duplicate_request_ids": duplicate_req_ids,
        "duplicate_response_ids": duplicate_resp_ids,
        "unanswered_request_ids": unmatched_req_ids,
        "orphan_response_ids": orphan_resp_ids,
    }


def validate_ndjson_stream(transcript: str) -> dict[str, Any]:
    """Validate newline-delimited JSON-RPC 2.0 stdio messages."""
    if not isinstance(transcript, str):
        raise ValueError("transcript must be a string")

    findings: list[dict[str, Any]] = []
    crlf_count = transcript.count("\r\n")
    if crlf_count > 0:
        findings.append({
            "code": "CRLF_LINE_ENDINGS",
            "severity": "warning",
            "index": 0,
            "message": f"Detected {crlf_count} CRLF line endings; prefer LF in stdio NDJSON.",
        })

    messages: list[dict[str, Any]] = []
    kinds: dict[str, int] = {"request": 0, "notification": 0, "response": 0, "invalid": 0}
    lines = transcript.replace("\r\n", "\n").split("\n")

    for line_no, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            findings.append({
                "code": "INVALID_JSON",
                "severity": "error",
                "index": line_no,
                "message": f"Line {line_no} JSON parse error: {exc.msg}.",
            })
            kinds["invalid"] += 1
            continue
        kind, msg_findings = _classify_message(obj, line_no)
        kinds[kind] += 1
        findings.extend(msg_findings)
        if isinstance(obj, dict):
            messages.append(obj)

    pairing = check_id_pairing(messages)
    has_errors = any(f["severity"] == "error" for f in findings)
    return {
        "framing": "ndjson",
        "valid": not has_errors,
        "message_count": len(messages),
        "kinds": kinds,
        "crlf_count": crlf_count,
        "findings": findings,
        "pairing": pairing,
    }


def validate_content_length_stream(transcript: str) -> dict[str, Any]:
    """Validate Content-Length framed JSON-RPC 2.0 stdio byte streams."""
    if not isinstance(transcript, str):
        raise ValueError("transcript must be a string")

    raw_bytes = transcript.encode("utf-8")
    pos = 0
    frame_idx = 0
    findings: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = []
    kinds: dict[str, int] = {"request": 0, "notification": 0, "response": 0, "invalid": 0}

    while pos < len(raw_bytes):
        if raw_bytes[pos:pos + 2] == b"\r\n":
            pos += 2
            continue
        if raw_bytes[pos:pos + 1] == b"\n":
            pos += 1
            continue

        frame_idx += 1
        sep_crlf = raw_bytes.find(b"\r\n\r\n", pos)
        sep_lf = raw_bytes.find(b"\n\n", pos)

        if sep_crlf != -1 and (sep_lf == -1 or sep_crlf < sep_lf):
            header_end = sep_crlf
            sep_len = 4
        elif sep_lf != -1:
            header_end = sep_lf
            sep_len = 2
            findings.append({
                "code": "LF_ONLY_HEADER_SEPARATOR",
                "severity": "warning",
                "index": frame_idx,
                "message": "Header separator uses LF-LF instead of canonical CRLF-CRLF.",
            })
        else:
            findings.append({
                "code": "MISSING_HEADER_SEPARATOR",
                "severity": "error",
                "index": frame_idx,
                "message": "Frame is missing blank line separating headers from body.",
            })
            break

        header_text = raw_bytes[pos:header_end].decode("utf-8", errors="replace")
        declared_len: int | None = None
        for hline in header_text.replace("\r\n", "\n").split("\n"):
            m = CONTENT_LENGTH_RE.match(hline.strip())
            if m:
                declared_len = int(m.group(1))
                break

        if declared_len is None:
            findings.append({
                "code": "MISSING_CONTENT_LENGTH",
                "severity": "error",
                "index": frame_idx,
                "message": f"Frame {frame_idx} header lacks Content-Length.",
            })
            break

        body_start = header_end + sep_len
        body_end = body_start + declared_len
        if body_end > len(raw_bytes):
            available = len(raw_bytes) - body_start
            findings.append({
                "code": "TRUNCATED_FRAME",
                "severity": "error",
                "index": frame_idx,
                "message": f"Declared Content-Length={declared_len}, only {available} bytes remain.",
            })
            break

        body_bytes = raw_bytes[body_start:body_end]
        pos = body_end

        if b"\r\n" in body_bytes:
            findings.append({
                "code": "CRLF_INSIDE_BODY",
                "severity": "info",
                "index": frame_idx,
                "message": "Frame body contains CRLF; cross-OS text conversion can shift byte counts.",
            })

        try:
            body_text = body_bytes.decode("utf-8")
            obj = json.loads(body_text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            findings.append({
                "code": "CONTENT_LENGTH_BODY_ERROR",
                "severity": "error",
                "index": frame_idx,
                "message": f"Frame {frame_idx} body decode/parse failed (possible byte-length drift): {exc}.",
            })
            kinds["invalid"] += 1
            continue

        kind, msg_findings = _classify_message(obj, frame_idx)
        kinds[kind] += 1
        findings.extend(msg_findings)
        if isinstance(obj, dict):
            messages.append(obj)

    pairing = check_id_pairing(messages)
    has_errors = any(f["severity"] == "error" for f in findings)
    return {
        "framing": "content_length",
        "valid": not has_errors,
        "frame_count": frame_idx,
        "message_count": len(messages),
        "kinds": kinds,
        "findings": findings,
        "pairing": pairing,
    }


def frame_jsonrpc_messages(
    messages: list[dict[str, Any]],
    framing: str = "content_length",
) -> dict[str, Any]:
    """Encode JSON-RPC 2.0 message objects into NDJSON or Content-Length frames."""
    if not isinstance(messages, list):
        raise ValueError("messages must be a list of objects")
    if framing not in ("ndjson", "content_length"):
        raise ValueError(f"Unsupported framing: {framing}")

    chunks: list[str] = []
    byte_lengths: list[int] = []
    for msg in messages:
        payload = json.dumps(msg, separators=(",", ":"), ensure_ascii=False)
        payload_bytes = len(payload.encode("utf-8"))
        byte_lengths.append(payload_bytes)
        if framing == "ndjson":
            chunks.append(payload + "\n")
        else:
            chunks.append(f"Content-Length: {payload_bytes}\r\n\r\n{payload}")

    return {
        "framing": framing,
        "message_count": len(messages),
        "byte_lengths": byte_lengths,
        "encoded": "".join(chunks),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the IPC pipe validator."""
    args = arguments or {}
    if name == "validate_ndjson_stream":
        return validate_ndjson_stream(transcript=args["transcript"])
    if name == "validate_content_length_stream":
        return validate_content_length_stream(transcript=args["transcript"])
    if name == "check_id_pairing":
        return check_id_pairing(messages=args["messages"])
    if name == "frame_jsonrpc_messages":
        return frame_jsonrpc_messages(
            messages=args["messages"],
            framing=args.get("framing", "content_length"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS JSON-RPC & Stdio Framing Validator")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
