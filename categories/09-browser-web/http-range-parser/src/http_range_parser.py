"""Pure-stdlib RFC 9110 HTTP Range, Content-Range, and If-Range parser and planner."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-http-range-parser"

_RANGE_SPEC_RE = re.compile(r"^\s*(\d*)\s*-\s*(\d*)\s*$")
_CONTENT_RANGE_RE = re.compile(r"^\s*([a-zA-Z]+)\s+(?:(\d+)-(\d+)|(\*))/(\d+|\*)\s*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_range_header",
        "description": "Parse an RFC 9110 HTTP Range header into structured byte-range specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "parse_content_range",
        "description": "Parse and validate an RFC 9110 Content-Range response header.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "evaluate_range_request",
        "description": "Evaluate Range request satisfiability (200/206/416), coalesce overlaps, and emit response headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "range_header": {"type": "string"},
                "total_length": {"type": "integer"},
                "coalesce": {"type": "boolean"},
                "if_range": {"type": "string"},
                "etag": {"type": "string"},
                "last_modified": {"type": "string"},
            },
            "required": ["range_header", "total_length"],
        },
    },
    {
        "name": "check_if_range",
        "description": "Evaluate an If-Range header against the current strong ETag or Last-Modified timestamp.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "if_range": {"type": "string"},
                "etag": {"type": "string"},
                "last_modified": {"type": "string"},
            },
            "required": ["if_range"],
        },
    },
    {
        "name": "plan_chunk_ranges",
        "description": "Slice a total byte length into balanced Range headers for resumable chunked downloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_length": {"type": "integer"},
                "chunk_size": {"type": "integer"},
            },
            "required": ["total_length", "chunk_size"],
        },
    },
]


def _parse_http_date(raw: str | None) -> datetime | None:
    if not raw or not raw.strip():
        return None
    try:
        dt = parsedate_to_datetime(raw.strip())
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_range_header(header: str) -> dict[str, Any]:
    """Parse an HTTP Range request header string."""
    if not isinstance(header, str) or not header.strip():
        raise ValueError("header must be a non-empty string")
    raw = header.strip()
    if raw.lower().startswith("range:"):
        raw = raw.split(":", 1)[1].strip()
    if "=" not in raw:
        return {"valid": False, "unit": None, "ranges": [], "error": "Missing '=' unit separator"}
    unit, spec_list = raw.split("=", 1)
    unit_clean = unit.strip().lower()
    if unit_clean != "bytes":
        return {"valid": False, "unit": unit_clean, "ranges": [], "error": f"Unsupported range unit '{unit_clean}'"}

    parsed_ranges: list[dict[str, Any]] = []
    for chunk in spec_list.split(","):
        m = _RANGE_SPEC_RE.match(chunk)
        if not m:
            return {"valid": False, "unit": unit_clean, "ranges": [], "error": f"Malformed range spec '{chunk.strip()}'"}
        s_str, e_str = m.groups()
        if not s_str and not e_str:
            return {"valid": False, "unit": unit_clean, "ranges": [], "error": "Empty range '-' is invalid"}
        if s_str and e_str:
            s_val, e_val = int(s_str), int(e_str)
            if e_val < s_val:
                return {"valid": False, "unit": unit_clean, "ranges": [], "error": f"End {e_val} is less than start {s_val}"}
            parsed_ranges.append({"kind": "bounded", "start": s_val, "end": e_val})
        elif s_str:
            parsed_ranges.append({"kind": "open_ended", "start": int(s_str), "end": None})
        else:
            suffix = int(e_str)
            if suffix == 0:
                parsed_ranges.append({"kind": "suffix_zero", "start": None, "end": 0})
            else:
                parsed_ranges.append({"kind": "suffix", "start": None, "end": suffix})

    return {"valid": True, "unit": unit_clean, "range_count": len(parsed_ranges), "ranges": parsed_ranges}


def parse_content_range(header: str) -> dict[str, Any]:
    """Parse and validate an RFC 9110 Content-Range header."""
    if not isinstance(header, str) or not header.strip():
        raise ValueError("header must be a non-empty string")
    raw = header.strip()
    if raw.lower().startswith("content-range:"):
        raw = raw.split(":", 1)[1].strip()
    m = _CONTENT_RANGE_RE.match(raw)
    if not m:
        return {"valid": False, "error": f"Malformed Content-Range header '{raw}'"}
    unit, s_str, e_str, star, total_str = m.groups()
    total = None if total_str == "*" else int(total_str)
    if star:
        return {"valid": True, "unit": unit.lower(), "unsatisfied": True, "start": None, "end": None, "total_length": total}
    start = int(s_str)
    end = int(e_str)
    if end < start:
        return {"valid": False, "error": f"Range end {end} < start {start}"}
    if total is not None and end >= total:
        return {"valid": False, "error": f"Range end {end} >= total length {total}"}
    return {
        "valid": True,
        "unit": unit.lower(),
        "unsatisfied": False,
        "start": start,
        "end": end,
        "length": end - start + 1,
        "total_length": total,
    }


def check_if_range(
    if_range: str,
    etag: str | None = None,
    last_modified: str | None = None,
) -> dict[str, Any]:
    """Evaluate If-Range validator per RFC 9110 Section 13.1.5."""
    val = str(if_range).strip()
    if not val:
        raise ValueError("if_range must be non-empty")
    if val.startswith('"') or val.startswith("W/"):
        if val.startswith("W/"):
            return {"matches": False, "reason": "weak_etag_forbidden_in_if_range"}
        if etag and not etag.startswith("W/") and val == etag.strip():
            return {"matches": True, "reason": "strong_etag_match"}
        return {"matches": False, "reason": "etag_mismatch"}

    req_dt = _parse_http_date(val)
    cur_dt = _parse_http_date(last_modified)
    if req_dt is None:
        return {"matches": False, "reason": "invalid_if_range_date"}
    if cur_dt is None:
        return {"matches": False, "reason": "missing_last_modified"}
    if req_dt == cur_dt:
        return {"matches": True, "reason": "http_date_exact_match"}
    return {"matches": False, "reason": "last_modified_changed"}


def _coalesce_ranges(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not spans:
        return []
    ordered = sorted(spans)
    merged = [ordered[0]]
    for s, e in ordered[1:]:
        ls, le = merged[-1]
        if s <= le + 1:
            merged[-1] = (ls, max(le, e))
        else:
            merged.append((s, e))
    return merged


def evaluate_range_request(
    range_header: str,
    total_length: int,
    coalesce: bool = True,
    if_range: str | None = None,
    etag: str | None = None,
    last_modified: str | None = None,
) -> dict[str, Any]:
    """Evaluate a Range request against a resource byte length."""
    if total_length < 0:
        raise ValueError("total_length must be non-negative")
    if if_range:
        ir = check_if_range(if_range, etag=etag, last_modified=last_modified)
        if not ir["matches"]:
            return {
                "status": 200,
                "reason": f"if_range_failed:{ir['reason']}",
                "content_length": total_length,
                "accept_ranges": "bytes",
                "content_range": None,
                "multipart": False,
                "resolved_ranges": [],
            }

    parsed = parse_range_header(range_header)
    if not parsed["valid"]:
        return {
            "status": 200,
            "reason": f"invalid_range_ignored:{parsed['error']}",
            "content_length": total_length,
            "accept_ranges": "bytes",
            "content_range": None,
            "multipart": False,
            "resolved_ranges": [],
        }

    spans: list[tuple[int, int]] = []
    if total_length > 0:
        for r in parsed["ranges"]:
            kind = r["kind"]
            if kind == "bounded":
                if r["start"] < total_length:
                    spans.append((r["start"], min(r["end"], total_length - 1)))
            elif kind == "open_ended":
                if r["start"] < total_length:
                    spans.append((r["start"], total_length - 1))
            elif kind == "suffix":
                start = max(0, total_length - r["end"])
                spans.append((start, total_length - 1))

    if not spans:
        return {
            "status": 416,
            "reason": "range_not_satisfiable",
            "content_length": 0,
            "accept_ranges": "bytes",
            "content_range": f"bytes */{total_length}",
            "multipart": False,
            "resolved_ranges": [],
        }

    final_spans = _coalesce_ranges(spans) if coalesce else spans
    resolved = [{"start": s, "end": e, "length": e - s + 1} for s, e in final_spans]
    is_multi = len(resolved) > 1
    content_range = None if is_multi else f"bytes {resolved[0]['start']}-{resolved[0]['end']}/{total_length}"
    total_out = sum(x["length"] for x in resolved)
    return {
        "status": 206,
        "reason": "partial_content_multipart" if is_multi else "partial_content_single",
        "content_length": total_out,
        "accept_ranges": "bytes",
        "content_range": content_range,
        "multipart": is_multi,
        "resolved_ranges": resolved,
    }


def plan_chunk_ranges(total_length: int, chunk_size: int) -> dict[str, Any]:
    """Slice a resource into balanced resumable Range request headers."""
    if total_length < 0 or chunk_size <= 0:
        raise ValueError("Require total_length >= 0 and chunk_size > 0")
    chunks: list[dict[str, Any]] = []
    pos = 0
    idx = 0
    while pos < total_length:
        end = min(pos + chunk_size - 1, total_length - 1)
        chunks.append({
            "index": idx,
            "start": pos,
            "end": end,
            "length": end - pos + 1,
            "range_header": f"bytes={pos}-{end}",
        })
        pos = end + 1
        idx += 1
    return {
        "total_length": total_length,
        "chunk_size": chunk_size,
        "chunk_count": len(chunks),
        "chunks": chunks,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_range_header":
            res = parse_range_header(args["header"])
        elif tool_name == "parse_content_range":
            res = parse_content_range(args["header"])
        elif tool_name == "evaluate_range_request":
            res = evaluate_range_request(
                range_header=args["range_header"],
                total_length=int(args["total_length"]),
                coalesce=bool(args.get("coalesce", True)),
                if_range=args.get("if_range"),
                etag=args.get("etag"),
                last_modified=args.get("last_modified"),
            )
        elif tool_name == "check_if_range":
            res = check_if_range(args["if_range"], etag=args.get("etag"), last_modified=args.get("last_modified"))
        elif tool_name == "plan_chunk_ranges":
            res = plan_chunk_ranges(int(args["total_length"]), int(args["chunk_size"]))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline RFC 9110 HTTP range parser")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
