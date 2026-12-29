"""Pure-stdlib Server-Sent Events (SSE) chunked reassembler and LLM delta normalizer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-stream-sse-parser"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_sse_chunks",
        "description": "Parse raw SSE text or fragmented chunk list into structured event frames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string", "description": "Optional complete SSE text."},
                "chunks": {"type": "array", "items": {"type": "string"}, "description": "Optional fragmented chunk strings."},
            },
        },
    },
    {
        "name": "reassemble_llm_stream",
        "description": "Reassemble OpenAI, Anthropic, or Gemini SSE delta streams into text and tool calls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string"},
                "chunks": {"type": "array", "items": {"type": "string"}},
                "provider": {"type": "string", "enum": ["auto", "openai", "anthropic", "gemini"]},
            },
        },
    },
    {
        "name": "audit_stream_health",
        "description": "Audit an SSE LLM stream for missing termination, malformed JSON, ID gaps, and error events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string"},
                "chunks": {"type": "array", "items": {"type": "string"}},
                "provider": {"type": "string", "enum": ["auto", "openai", "anthropic", "gemini"]},
            },
        },
    },
    {
        "name": "encode_sse_events",
        "description": "Encode structured event dicts back into canonical SSE frame text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
]


def _combine_input(raw: str | None = None, chunks: list[str] | None = None) -> tuple[str, int]:
    if isinstance(chunks, list):
        return "".join(str(c) for c in chunks), len(chunks)
    if isinstance(raw, str):
        return raw, 1
    raise ValueError("Provide either 'raw' string or 'chunks' list")


def parse_sse_chunks(raw: str | None = None, chunks: list[str] | None = None) -> dict[str, Any]:
    """Parse SSE frames across arbitrary fragmented chunk boundaries."""
    stream_text, chunk_count = _combine_input(raw=raw, chunks=chunks)
    # Normalize CRLF and lone CR line endings per SSE spec.
    normalized = stream_text.replace("\r\n", "\n").replace("\r", "\n")

    events: list[dict[str, Any]] = []
    comments = 0
    retry_ms: int | None = None
    event_type = "message"
    event_id: str | None = None
    data_lines: list[str] = []
    has_fields = False

    def _flush() -> None:
        nonlocal event_type, event_id, data_lines, has_fields
        if not has_fields and not data_lines:
            return
        events.append({
            "index": len(events),
            "event": event_type,
            "id": event_id,
            "data": "\n".join(data_lines),
        })
        event_type = "message"
        event_id = None
        data_lines = []
        has_fields = False

    lines = normalized[:-1].split("\n") if normalized.endswith("\n") else normalized.split("\n")
    for line in lines:
        if line == "":
            _flush()
            continue
        if line.startswith(":"):
            comments += 1
            continue
        if ":" in line:
            field, value = line.split(":", 1)
            if value.startswith(" "):
                value = value[1:]
        else:
            field, value = line, ""

        if field == "data":
            data_lines.append(value)
            has_fields = True
        elif field == "event":
            event_type = value or "message"
            has_fields = True
        elif field == "id":
            event_id = value
            has_fields = True
        elif field == "retry":
            if value.isdigit():
                retry_ms = int(value)
            has_fields = True

    trailing_incomplete = bool(data_lines or has_fields)
    if trailing_incomplete:
        _flush()

    return {
        "chunk_count": chunk_count,
        "event_count": len(events),
        "comment_keepalives": comments,
        "retry_ms": retry_ms,
        "trailing_incomplete_frame": trailing_incomplete,
        "events": events,
    }


def _detect_chunk_provider(payload: dict[str, Any], event_type: str) -> str:
    if "choices" in payload:
        return "openai"
    if event_type in ("content_block_start", "content_block_delta", "message_start", "message_delta", "message_stop"):
        return "anthropic"
    if payload.get("type") in ("content_block_start", "content_block_delta", "message_delta", "message_stop"):
        return "anthropic"
    if "candidates" in payload:
        return "gemini"
    return "unknown"


def reassemble_llm_stream(
    raw: str | None = None,
    chunks: list[str] | None = None,
    provider: str = "auto",
) -> dict[str, Any]:
    """Reassemble OpenAI, Anthropic, or Gemini SSE delta streams."""
    if provider not in ("auto", "openai", "anthropic", "gemini"):
        raise ValueError("provider must be 'auto', 'openai', 'anthropic', or 'gemini'")
    parsed = parse_sse_chunks(raw=raw, chunks=chunks)
    text_parts: list[str] = []
    tool_calls: dict[int, dict[str, Any]] = {}
    malformed_frames: list[dict[str, Any]] = []
    error_frames: list[dict[str, Any]] = []
    usage: dict[str, Any] = {}
    finish_reason: str | None = None
    saw_done = False
    detected_provider = provider if provider != "auto" else "unknown"

    for ev in parsed["events"]:
        data_str = ev["data"].strip()
        if ev["event"] == "error":
            error_frames.append({"index": ev["index"], "data": data_str})
            continue
        if data_str == "[DONE]":
            saw_done = True
            continue
        if not data_str:
            continue
        try:
            payload = json.loads(data_str)
        except json.JSONDecodeError as exc:
            malformed_frames.append({"index": ev["index"], "error": exc.msg, "snippet": data_str[:80]})
            continue
        if not isinstance(payload, dict):
            malformed_frames.append({"index": ev["index"], "error": "payload must be an object", "snippet": data_str[:80]})
            continue

        if "error" in payload and payload["error"]:
            error_frames.append({"index": ev["index"], "error": payload["error"]})
            continue

        prov = _detect_chunk_provider(payload, ev["event"]) if provider == "auto" else provider
        if detected_provider == "unknown" and prov != "unknown":
            detected_provider = prov

        if prov == "openai":
            if isinstance(payload.get("usage"), dict):
                usage = dict(payload["usage"])
            for choice in payload.get("choices", []):
                if not isinstance(choice, dict):
                    continue
                if choice.get("finish_reason"):
                    finish_reason = str(choice["finish_reason"])
                delta = choice.get("delta", {})
                if isinstance(delta, dict):
                    if isinstance(delta.get("content"), str):
                        text_parts.append(delta["content"])
                    for tc in delta.get("tool_calls", []):
                        if not isinstance(tc, dict):
                            continue
                        tidx = int(tc.get("index", 0))
                        entry = tool_calls.setdefault(tidx, {"index": tidx, "id": "", "name": "", "arguments": ""})
                        if tc.get("id"):
                            entry["id"] = str(tc["id"])
                        fn = tc.get("function", {})
                        if isinstance(fn, dict):
                            if fn.get("name"):
                                entry["name"] += str(fn["name"])
                            if fn.get("arguments"):
                                entry["arguments"] += str(fn["arguments"])

        elif prov == "anthropic":
            ptype = payload.get("type") or ev["event"]
            if ptype == "message_stop":
                saw_done = True
            elif ptype == "message_delta":
                delta = payload.get("delta", {})
                if isinstance(delta, dict) and delta.get("stop_reason"):
                    finish_reason = str(delta["stop_reason"])
                if isinstance(payload.get("usage"), dict):
                    usage.update(payload["usage"])
            elif ptype == "content_block_start":
                idx = int(payload.get("index", 0))
                blk = payload.get("content_block", {})
                if isinstance(blk, dict) and blk.get("type") == "tool_use":
                    tool_calls[idx] = {
                        "index": idx,
                        "id": str(blk.get("id", "")),
                        "name": str(blk.get("name", "")),
                        "arguments": "",
                    }
            elif ptype == "content_block_delta":
                idx = int(payload.get("index", 0))
                delta = payload.get("delta", {})
                if isinstance(delta, dict):
                    if delta.get("type") == "text_delta" and isinstance(delta.get("text"), str):
                        text_parts.append(delta["text"])
                    elif delta.get("type") == "input_json_delta" and isinstance(delta.get("partial_json"), str):
                        entry = tool_calls.setdefault(idx, {"index": idx, "id": "", "name": "", "arguments": ""})
                        entry["arguments"] += delta["partial_json"]

        elif prov == "gemini":
            if isinstance(payload.get("usageMetadata"), dict):
                usage = dict(payload["usageMetadata"])
            for cand in payload.get("candidates", []):
                if not isinstance(cand, dict):
                    continue
                if cand.get("finishReason"):
                    finish_reason = str(cand["finishReason"])
                    saw_done = True
                content = cand.get("content", {})
                if isinstance(content, dict):
                    for part in content.get("parts", []):
                        if isinstance(part, dict) and isinstance(part.get("text"), str):
                            text_parts.append(part["text"])
                        elif isinstance(part, dict) and isinstance(part.get("functionCall"), dict):
                            fc = part["functionCall"]
                            tidx = len(tool_calls)
                            tool_calls[tidx] = {
                                "index": tidx,
                                "id": f"fc-{tidx}",
                                "name": str(fc.get("name", "")),
                                "arguments": json.dumps(fc.get("args", {}), ensure_ascii=False),
                            }

    ordered_tools = [tool_calls[k] for k in sorted(tool_calls.keys())]
    return {
        "provider": detected_provider,
        "chunk_count": parsed["chunk_count"],
        "event_count": parsed["event_count"],
        "comment_keepalives": parsed["comment_keepalives"],
        "text": "".join(text_parts),
        "tool_calls": ordered_tools,
        "finish_reason": finish_reason,
        "saw_done": saw_done,
        "trailing_incomplete_frame": parsed["trailing_incomplete_frame"],
        "usage": usage,
        "malformed_frames": malformed_frames,
        "error_frames": error_frames,
    }


def audit_stream_health(
    raw: str | None = None,
    chunks: list[str] | None = None,
    provider: str = "auto",
) -> dict[str, Any]:
    """Audit SSE stream completeness, framing, numeric ID continuity, and errors."""
    parsed = parse_sse_chunks(raw=raw, chunks=chunks)
    stream = reassemble_llm_stream(raw=raw, chunks=chunks, provider=provider)
    issues: list[dict[str, str]] = []

    if stream["malformed_frames"]:
        issues.append({"severity": "error", "code": "malformed_json_frame", "detail": f"{len(stream['malformed_frames'])} frame(s) failed JSON decode."})
    if stream["error_frames"]:
        issues.append({"severity": "error", "code": "error_event", "detail": f"{len(stream['error_frames'])} error frame(s) received."})
    if stream["trailing_incomplete_frame"]:
        issues.append({"severity": "warning", "code": "incomplete_eof_frame", "detail": "Stream ended without blank-line terminator."})
    if not stream["saw_done"] and not stream["finish_reason"]:
        issues.append({"severity": "warning", "code": "missing_done_marker", "detail": "No termination marker or finish_reason observed."})

    last_int_id: int | None = None
    id_gaps = 0
    for ev in parsed["events"]:
        ev_id = ev.get("id")
        if ev_id is not None and ev_id.isdigit():
            cur = int(ev_id)
            if last_int_id is not None and cur > last_int_id + 1:
                id_gaps += 1
            last_int_id = cur
    if id_gaps:
        issues.append({"severity": "warning", "code": "sequence_id_gap", "detail": f"Detected {id_gaps} gap(s) in numeric event IDs."})

    healthy = not any(i["severity"] == "error" for i in issues) and stream["saw_done"]
    return {
        "healthy": healthy,
        "provider": stream["provider"],
        "event_count": stream["event_count"],
        "id_gaps": id_gaps,
        "issue_count": len(issues),
        "issues": issues,
        "saw_done": stream["saw_done"],
        "finish_reason": stream["finish_reason"],
    }


def encode_sse_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Serialize structured event objects into canonical SSE wire text."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")
    blocks: list[str] = []
    for ev in events:
        if not isinstance(ev, dict):
            raise ValueError("each event must be an object")
        lines: list[str] = []
        if ev.get("id") is not None:
            lines.append(f"id: {ev['id']}")
        if ev.get("event") and ev.get("event") != "message":
            lines.append(f"event: {ev['event']}")
        if ev.get("retry") is not None:
            lines.append(f"retry: {int(ev['retry'])}")
        data = ev.get("data", "")
        data_text = json.dumps(data, ensure_ascii=False) if isinstance(data, (dict, list)) else str(data)
        for dl in data_text.split("\n"):
            lines.append(f"data: {dl}")
        blocks.append("\n".join(lines) + "\n\n")
    wire = "".join(blocks)
    return {"event_count": len(blocks), "byte_length": len(wire.encode("utf-8")), "sse_text": wire}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_sse_chunks":
            result = parse_sse_chunks(raw=args.get("raw"), chunks=args.get("chunks"))
        elif tool_name == "reassemble_llm_stream":
            result = reassemble_llm_stream(
                raw=args.get("raw"),
                chunks=args.get("chunks"),
                provider=str(args.get("provider", "auto")),
            )
        elif tool_name == "audit_stream_health":
            result = audit_stream_health(
                raw=args.get("raw"),
                chunks=args.get("chunks"),
                provider=str(args.get("provider", "auto")),
            )
        elif tool_name == "encode_sse_events":
            result = encode_sse_events(args["events"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SSE chunked stream reassembler & delta normalizer")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
