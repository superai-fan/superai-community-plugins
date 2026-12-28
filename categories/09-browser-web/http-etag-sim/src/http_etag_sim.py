"""Pure-stdlib RFC 9110 HTTP conditional-request (ETag/Last-Modified) simulator."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-http-etag-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_etag",
        "description": "Compute a deterministic strong or weak SHA-256 ETag for content text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "weak": {"type": "boolean"},
                "hex_length": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "compare_etags",
        "description": "Compare two HTTP ETags using RFC 9110 strong or weak comparison semantics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "etag_a": {"type": "string"},
                "etag_b": {"type": "string"},
                "mode": {"type": "string", "enum": ["strong", "weak"]},
            },
            "required": ["etag_a", "etag_b"],
        },
    },
    {
        "name": "evaluate_conditional_request",
        "description": "Evaluate RFC 9110 If-Match, If-Unmodified-Since, If-None-Match, and If-Modified-Since headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "method": {"type": "string"},
                "headers": {"type": "object"},
                "current_etag": {"type": "string"},
                "last_modified": {"type": "string"},
                "resource_exists": {"type": "boolean"},
            },
            "required": ["method"],
        },
    },
    {
        "name": "batch_evaluate_conditionals",
        "description": "Evaluate multiple conditional-request test cases in a single call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["cases"],
        },
    },
    {
        "name": "simulate_optimistic_updates",
        "description": "Replay sequential reads and conditional writes to verify lost-update prevention.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_content": {"type": "string"},
                "operations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["initial_content", "operations"],
        },
    },
]


def _parse_etag(raw: str) -> tuple[bool, str]:
    """Return (is_weak, opaque_tag_without_quotes)."""
    s = raw.strip()
    if s.startswith("W/"):
        inner = s[2:].strip()
        if len(inner) >= 2 and inner[0] == '"' and inner[-1] == '"':
            return True, inner[1:-1]
        raise ValueError(f"Malformed weak ETag: '{raw}'")
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return False, s[1:-1]
    raise ValueError(f"Malformed ETag (must be quoted): '{raw}'")


def _parse_http_date(raw: str | None) -> datetime | None:
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip()
    iso_cand = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(iso_cand)
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def _split_etag_list(raw: str) -> list[str]:
    s = raw.strip()
    if s == "*":
        return ["*"]
    items: list[str] = []
    buf: list[str] = []
    in_q = False
    for ch in s:
        if ch == '"':
            in_q = not in_q
            buf.append(ch)
        elif ch == "," and not in_q:
            tok = "".join(buf).strip()
            if tok:
                items.append(tok)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def generate_etag(content: str, weak: bool = False, hex_length: int = 16) -> dict[str, Any]:
    """Generate a deterministic SHA-256 ETag for text content."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if not (8 <= hex_length <= 64):
        raise ValueError("hex_length must be between 8 and 64")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:hex_length]
    etag = f'W/"{digest}"' if weak else f'"{digest}"'
    return {
        "etag": etag,
        "weak": weak,
        "byte_length": len(content.encode("utf-8")),
    }


def compare_etags(etag_a: str, etag_b: str, mode: str = "strong") -> dict[str, Any]:
    """Compare two ETags under RFC 9110 strong or weak comparison."""
    if mode not in ("strong", "weak"):
        raise ValueError("mode must be 'strong' or 'weak'")
    wa, ta = _parse_etag(etag_a)
    wb, tb = _parse_etag(etag_b)
    if mode == "weak":
        matched = ta == tb
    else:
        matched = (not wa) and (not wb) and (ta == tb)
    return {
        "etag_a": etag_a,
        "etag_b": etag_b,
        "mode": mode,
        "matched": matched,
    }


def _match_etag_list(header_val: str, current_etag: str | None, resource_exists: bool, mode: str) -> bool:
    tokens = _split_etag_list(header_val)
    if tokens == ["*"]:
        return resource_exists
    if not resource_exists or not current_etag:
        return False
    for tok in tokens:
        try:
            if compare_etags(tok, current_etag, mode=mode)["matched"]:
                return True
        except ValueError:
            continue
    return False


def evaluate_conditional_request(
    method: str,
    headers: dict[str, Any] | None = None,
    current_etag: str | None = None,
    last_modified: str | None = None,
    resource_exists: bool = True,
) -> dict[str, Any]:
    """Evaluate RFC 9110 Section 13.2.2 conditional request precedence."""
    m = str(method).strip().upper()
    hdrs = {str(k).strip().lower(): str(v).strip() for k, v in (headers or {}).items()}
    trace: list[str] = []
    cur_dt = _parse_http_date(last_modified)

    # Step 1: If-Match (strong comparison)
    if "if-match" in hdrs:
        ok = _match_etag_list(hdrs["if-match"], current_etag, resource_exists, mode="strong")
        trace.append(f"If-Match:{'pass' if ok else 'fail'}")
        if not ok:
            return {"method": m, "status": 412, "reason": "if_match_failed", "trace": trace}
    # Step 2: If-Unmodified-Since (ignored if If-Match present)
    elif "if-unmodified-since" in hdrs and cur_dt is not None:
        ius_dt = _parse_http_date(hdrs["if-unmodified-since"])
        if ius_dt is not None:
            ok = cur_dt <= ius_dt
            trace.append(f"If-Unmodified-Since:{'pass' if ok else 'fail'}")
            if not ok:
                return {"method": m, "status": 412, "reason": "if_unmodified_since_failed", "trace": trace}

    # Step 3: If-None-Match (weak comparison)
    if "if-none-match" in hdrs:
        matched = _match_etag_list(hdrs["if-none-match"], current_etag, resource_exists, mode="weak")
        trace.append(f"If-None-Match:{'matched' if matched else 'miss'}")
        if matched:
            if m in ("GET", "HEAD"):
                return {"method": m, "status": 304, "reason": "if_none_match_not_modified", "trace": trace}
            return {"method": m, "status": 412, "reason": "if_none_match_precondition_failed", "trace": trace}
    # Step 4: If-Modified-Since (only GET/HEAD and when If-None-Match absent)
    elif m in ("GET", "HEAD") and "if-modified-since" in hdrs and cur_dt is not None:
        ims_dt = _parse_http_date(hdrs["if-modified-since"])
        if ims_dt is not None:
            not_mod = cur_dt <= ims_dt
            trace.append(f"If-Modified-Since:{'not_modified' if not_mod else 'modified'}")
            if not_mod:
                return {"method": m, "status": 304, "reason": "if_modified_since_not_modified", "trace": trace}

    return {"method": m, "status": 200, "reason": "proceed_normal", "trace": trace}


def batch_evaluate_conditionals(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate a list of conditional request cases."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list of objects")
    results = []
    for idx, c in enumerate(cases):
        ev = evaluate_conditional_request(
            method=str(c.get("method", "GET")),
            headers=c.get("headers"),
            current_etag=c.get("current_etag"),
            last_modified=c.get("last_modified"),
            resource_exists=bool(c.get("resource_exists", True)),
        )
        results.append({"index": idx, "name": c.get("name"), **ev})
    return {
        "case_count": len(results),
        "results": results,
    }


def simulate_optimistic_updates(initial_content: str, operations: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay reads and conditional writes verifying lost-update protection."""
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    content = initial_content
    etag = generate_etag(content)["etag"]
    log: list[dict[str, Any]] = []
    conflicts = 0
    not_modified = 0

    for idx, op in enumerate(operations):
        method = str(op.get("method", "GET")).upper()
        headers = op.get("headers") or {}
        ev = evaluate_conditional_request(method=method, headers=headers, current_etag=etag, resource_exists=True)
        status = ev["status"]
        if status == 304:
            not_modified += 1
        elif status == 412:
            conflicts += 1
        elif status == 200 and method in ("PUT", "PATCH") and "content" in op:
            content = str(op["content"])
            etag = generate_etag(content)["etag"]
        log.append({"step": idx, "method": method, "status": status, "etag_after": etag, "reason": ev["reason"]})

    return {
        "final_etag": etag,
        "final_content": content,
        "conflict_count": conflicts,
        "not_modified_count": not_modified,
        "log": log,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_etag":
            res = generate_etag(args["content"], weak=bool(args.get("weak", False)), hex_length=int(args.get("hex_length", 16)))
        elif tool_name == "compare_etags":
            res = compare_etags(args["etag_a"], args["etag_b"], mode=str(args.get("mode", "strong")))
        elif tool_name == "evaluate_conditional_request":
            res = evaluate_conditional_request(
                method=args["method"],
                headers=args.get("headers"),
                current_etag=args.get("current_etag"),
                last_modified=args.get("last_modified"),
                resource_exists=bool(args.get("resource_exists", True)),
            )
        elif tool_name == "batch_evaluate_conditionals":
            res = batch_evaluate_conditionals(args["cases"])
        elif tool_name == "simulate_optimistic_updates":
            res = simulate_optimistic_updates(args["initial_content"], args["operations"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTTP ETag conditional simulator")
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
