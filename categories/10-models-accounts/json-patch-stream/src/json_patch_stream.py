"""Pure-stdlib incremental partial-JSON stream parser for LLM token fragments."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-json-patch-stream"

_PARTIAL_LITERAL_MAP: tuple[tuple[str, str], ...] = (
    ("true", "true"),
    ("false", "false"),
    ("null", "null"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_partial",
        "description": "Safely auto-close and parse a partial/truncated JSON string for live preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partial": {"type": "string"},
                "expected_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["partial"],
        },
    },
    {
        "name": "replay_chunks",
        "description": "Incrementally replay streamed JSON token chunks and emit snapshots and key deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "string"}},
                "expected_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["chunks"],
        },
    },
    {
        "name": "measure_completion",
        "description": "Measure how many target schema keys have materialized in a partial JSON prefix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partial": {"type": "string"},
                "schema": {"type": "object"},
            },
            "required": ["partial", "schema"],
        },
    },
    {
        "name": "detect_stream_stall",
        "description": "Detect repeated or non-advancing token chunks in a streamed JSON buffer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "string"}},
                "repeat_threshold": {"type": "integer"},
            },
            "required": ["chunks"],
        },
    },
]


def _scan_and_close(raw: str) -> tuple[str, list[str], int]:
    """Scan partial JSON prefix and append minimal valid closing syntax."""
    text = raw.lstrip()
    if not text:
        return "", ["empty_buffer"], 0

    out: list[str] = []
    stack: list[str] = []
    in_str = False
    escaped = False
    repairs: list[str] = []

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            if escaped:
                out.append(ch)
                escaped = False
            elif ch == "\\":
                out.append(ch)
                escaped = True
            elif ch == '"':
                out.append(ch)
                in_str = False
            elif ch == "\n":
                out.append("\\n")
            elif ch == "\r":
                out.append("\\r")
            elif ch == "\t":
                out.append("\\t")
            else:
                out.append(ch)
        else:
            out.append(ch)
            if ch == '"':
                in_str = True
            elif ch == "{":
                stack.append("}")
            elif ch == "[":
                stack.append("]")
            elif ch in ("}", "]"):
                if stack and stack[-1] == ch:
                    stack.pop()
        i += 1

    open_depth = len(stack)

    if in_str:
        if escaped:
            out.pop()
            repairs.append("dropped_dangling_escape")
        # Handle incomplete \uXXXX escape near EOF.
        tail = "".join(out[-6:])
        u_match = re.search(r"\\u[0-9a-fA-F]{0,3}$", tail)
        if u_match:
            trim = len(u_match.group(0))
            del out[-trim:]
            repairs.append("dropped_partial_unicode_escape")
        out.append('"')
        repairs.append("closed_open_string")

    candidate = "".join(out).rstrip()

    # Complete truncated literals (e.g. "tru" -> "true", "nul" -> "null").
    lit_match = re.search(r"([:,\[{\s])([a-zA-Z]+)$", candidate)
    if lit_match:
        frag = lit_match.group(2).lower()
        for full, repl in _PARTIAL_LITERAL_MAP:
            if full.startswith(frag) and frag != full:
                candidate = candidate[: -len(frag)] + repl
                repairs.append(f"completed_literal:{frag}->{repl}")
                break

    # Handle dangling exponent or trailing decimal point in numbers.
    if re.search(r"\d\.$", candidate):
        candidate += "0"
        repairs.append("completed_trailing_decimal")
    elif re.search(r"\d[eE][+-]?$", candidate):
        candidate += "0"
        repairs.append("completed_trailing_exponent")

    # Strip trailing comma before closing containers.
    stripped = candidate.rstrip()
    if stripped.endswith(","):
        candidate = stripped[:-1]
        repairs.append("trimmed_trailing_comma")
        stripped = candidate.rstrip()

    # If inside an object and ended with a colon (key waiting for value), supply null.
    if stack and stack[-1] == "}" and stripped.endswith(":"):
        candidate = stripped + " null"
        repairs.append("filled_missing_value_null")
        stripped = candidate.rstrip()

    # If inside an object and ended with a bare quoted key awaiting colon+value, append ": null".
    if stack and stack[-1] == "}" and re.search(r'(?:[{,])\s*"(?:\\.|[^"\\])*"$', stripped):
        candidate = stripped + ": null"
        repairs.append("filled_pending_key_null")

    if stack:
        closers = "".join(reversed(stack))
        candidate += closers
        repairs.append(f"closed_containers:{closers}")

    return candidate, repairs, open_depth


def parse_partial(partial: str, expected_keys: list[str] | None = None) -> dict[str, Any]:
    """Safely auto-close and parse a partial JSON prefix for live preview."""
    if not isinstance(partial, str):
        raise ValueError("partial must be a string")
    raw_stripped = partial.strip()
    is_complete = False
    parsed: Any = None
    repairs: list[str] = []
    open_depth = 0
    error: str | None = None

    if raw_stripped:
        try:
            parsed = json.loads(raw_stripped)
            is_complete = True
            closed_text = raw_stripped
        except json.JSONDecodeError:
            closed_text, repairs, open_depth = _scan_and_close(raw_stripped)
            try:
                parsed = json.loads(closed_text)
            except json.JSONDecodeError as exc:
                error = f"partial_parse_failed: {exc.msg}"
    else:
        closed_text = ""
        repairs = ["empty_buffer"]

    present_keys = sorted(parsed.keys()) if isinstance(parsed, dict) else []
    completion_pct: float | None = None
    missing_keys: list[str] = []
    if isinstance(expected_keys, list) and expected_keys:
        exp = [str(k) for k in expected_keys]
        present_set = set(present_keys)
        hits = sum(1 for k in exp if k in present_set)
        missing_keys = [k for k in exp if k not in present_set]
        completion_pct = round(hits / len(exp) * 100.0, 2)
    elif is_complete:
        completion_pct = 100.0

    return {
        "valid_preview": parsed is not None or (closed_text == "null" and not error),
        "is_complete": is_complete,
        "open_depth": open_depth,
        "repairs": repairs,
        "parsed": parsed,
        "present_keys": present_keys,
        "missing_keys": missing_keys,
        "completion_pct": completion_pct,
        "closed_text": closed_text,
        "error": error,
    }


def replay_chunks(chunks: list[str], expected_keys: list[str] | None = None) -> dict[str, Any]:
    """Incrementally replay token chunks and record preview snapshots and key deltas."""
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list of strings")
    buf = ""
    prev_keys: set[str] = set()
    snapshots: list[dict[str, Any]] = []
    first_valid_chunk: int | None = None
    complete_chunk: int | None = None

    for idx, ch in enumerate(chunks):
        buf += str(ch)
        res = parse_partial(buf, expected_keys=expected_keys)
        cur_keys = set(res["present_keys"])
        new_keys = sorted(cur_keys - prev_keys)
        prev_keys = cur_keys
        if res["valid_preview"] and first_valid_chunk is None:
            first_valid_chunk = idx
        if res["is_complete"] and complete_chunk is None:
            complete_chunk = idx
        snapshots.append({
            "chunk_index": idx,
            "buffer_len": len(buf),
            "valid_preview": res["valid_preview"],
            "is_complete": res["is_complete"],
            "open_depth": res["open_depth"],
            "new_keys": new_keys,
            "completion_pct": res["completion_pct"],
            "parsed": res["parsed"],
        })

    stall_report = detect_stream_stall(chunks)
    return {
        "chunk_count": len(chunks),
        "first_valid_chunk": first_valid_chunk,
        "complete_chunk": complete_chunk,
        "final_complete": snapshots[-1]["is_complete"],
        "final_parsed": snapshots[-1]["parsed"],
        "stalled": stall_report["stalled"],
        "snapshots": snapshots,
    }


def measure_completion(partial: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Measure key completion ratio against a target JSON Schema."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    required = [str(k) for k in schema.get("required", [])] if isinstance(schema.get("required"), list) else []
    target_keys = required or sorted(props.keys())
    res = parse_partial(partial, expected_keys=target_keys)
    return {
        "is_complete_json": res["is_complete"],
        "required_keys": required,
        "target_keys": target_keys,
        "present_keys": res["present_keys"],
        "missing_keys": res["missing_keys"],
        "completion_pct": res["completion_pct"] if res["completion_pct"] is not None else 0.0,
        "valid_preview": res["valid_preview"],
    }


def detect_stream_stall(chunks: list[str], repeat_threshold: int = 3) -> dict[str, Any]:
    """Detect consecutive duplicate or empty non-advancing chunks."""
    if not isinstance(chunks, list):
        raise ValueError("chunks must be a list of strings")
    if repeat_threshold < 2:
        raise ValueError("repeat_threshold must be >= 2")

    empty_chunks = 0
    max_repeat_run = 0
    cur_run = 0
    prev: str | None = None
    stall_events: list[dict[str, Any]] = []

    for idx, raw_ch in enumerate(chunks):
        ch = str(raw_ch)
        if not ch:
            empty_chunks += 1
        if prev is not None and ch == prev:
            cur_run += 1
        else:
            if prev is not None and cur_run >= repeat_threshold:
                stall_events.append({"token": prev[:40], "end_index": idx - 1, "repeat_count": cur_run})
            prev = ch
            cur_run = 1
        if cur_run > max_repeat_run:
            max_repeat_run = cur_run

    if prev is not None and cur_run >= repeat_threshold:
        stall_events.append({"token": prev[:40], "end_index": len(chunks) - 1, "repeat_count": cur_run})

    return {
        "chunk_count": len(chunks),
        "empty_chunks": empty_chunks,
        "max_repeat_run": max_repeat_run,
        "stalled": bool(stall_events),
        "stall_events": stall_events,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_partial":
            result = parse_partial(args["partial"], expected_keys=args.get("expected_keys"))
        elif tool_name == "replay_chunks":
            result = replay_chunks(args["chunks"], expected_keys=args.get("expected_keys"))
        elif tool_name == "measure_completion":
            result = measure_completion(args["partial"], args["schema"])
        elif tool_name == "detect_stream_stall":
            result = detect_stream_stall(args["chunks"], repeat_threshold=int(args.get("repeat_threshold", 3)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Incremental partial-JSON stream parser")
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
