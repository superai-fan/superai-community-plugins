"""Pure-stdlib defensive QA boundary and edge-case test-vector generator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-input-fuzz-vectors"

_INT32_MIN = -(2**31)
_INT32_MAX = 2**31 - 1
_INT64_MIN = -(2**63)
_INT64_MAX = 2**63 - 1
_UINT64_MAX = 2**64 - 1

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_string_vectors",
        "description": "Generate defensive Unicode, length, whitespace, and escaping test strings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_length": {"type": "integer"},
                "include_unicode": {"type": "boolean"},
                "categories": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "generate_numeric_vectors",
        "description": "Generate integer, float, and numeric-string boundary test vectors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_strings": {"type": "boolean"},
                "include_floats": {"type": "boolean"},
            },
        },
    },
    {
        "name": "generate_json_vectors",
        "description": "Generate safe JSON nesting, wide-key, duplicate-key, and syntax edge vectors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_depth": {"type": "integer"},
                "wide_keys": {"type": "integer"},
            },
        },
    },
    {
        "name": "generate_datetime_email_vectors",
        "description": "Generate leap/DST date, RFC 2606 email, and URL boundary test vectors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domains": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "evaluate_resilience_report",
        "description": "Score parser resilience test outcomes across categories (crash/timeout/pass).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outcomes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["outcomes"],
        },
    },
]


def _escape_repr(text: str) -> str:
    return text.encode("unicode_escape").decode("ascii")


def generate_string_vectors(
    max_length: int = 512,
    include_unicode: bool = True,
    categories: list[str] | None = None,
) -> dict[str, Any]:
    """Generate defensive string and Unicode edge-case test vectors."""
    if not isinstance(max_length, int) or max_length < 16 or max_length > 65536:
        raise ValueError("max_length must be an integer between 16 and 65536")

    vectors: list[dict[str, Any]] = [
        {"id": "STR-EMPTY", "category": "empty", "value": "", "expect": "reject_or_empty"},
        {"id": "STR-SPACE", "category": "whitespace", "value": "   \t\r\n  ", "expect": "trim_or_reject"},
        {"id": "STR-NBSP", "category": "whitespace", "value": chr(0x00A0) * 4, "expect": "normalize_ws"},
        {"id": "STR-SINGLE", "category": "length", "value": "a", "expect": "accept"},
        {"id": "STR-OVERLONG", "category": "length", "value": "A" * max_length, "expect": "truncate_or_reject"},
        {"id": "STR-OVERLONG-PLUS1", "category": "length", "value": "A" * (max_length + 1), "expect": "reject_or_cap"},
        {"id": "STR-CRLF", "category": "control", "value": "line1\r\nline2\nline3", "expect": "safe_newline"},
        {"id": "STR-TAB-BS", "category": "control", "value": "a\tb\bc", "expect": "sanitize_or_reject"},
        {"id": "STR-NULL-BYTE", "category": "control", "value": "abc" + chr(0) + "def", "expect": "reject_or_strip"},
        {"id": "STR-QUOTES", "category": "escaping", "value": "he said \"hi\" & 'bye' \\ end", "expect": "escape_safely"},
        {"id": "STR-FORMAT-BRACES", "category": "escaping", "value": "{0} {{literal}} %s %(key)s", "expect": "treat_as_literal"},
        {"id": "STR-PATH-DOTS", "category": "path_edge", "value": "../sample/./file.txt", "expect": "reject_or_normalize"},
    ]

    if include_unicode:
        comb_e = "e" + chr(0x0301)
        zwsp = chr(0x200B)
        rlo = chr(0x202E)
        cjk = "\u4e2d\u6587\u8fb9\u754c\u6d4b\u8bd5"
        emoji_seq = chr(0x1F468) + chr(0x200D) + chr(0x1F4BB)
        vectors.extend([
            {"id": "UNI-NFC-NFD", "category": "unicode", "value": comb_e * 8, "escaped": _escape_repr(comb_e * 8), "expect": "normalize_nfc"},
            {"id": "UNI-ZW-MARK", "category": "unicode", "value": f"alpha{zwsp}beta", "escaped": _escape_repr(f"alpha{zwsp}beta"), "expect": "strip_or_flag"},
            {"id": "UNI-BIDI-CTRL", "category": "unicode", "value": f"doc{rlo}txt", "escaped": _escape_repr(f"doc{rlo}txt"), "expect": "strip_or_flag"},
            {"id": "UNI-CJK", "category": "unicode", "value": cjk, "escaped": _escape_repr(cjk), "expect": "preserve_utf8"},
            {"id": "UNI-EMOJI-ZWJ", "category": "unicode", "value": emoji_seq, "escaped": _escape_repr(emoji_seq), "expect": "preserve_grapheme"},
            {"id": "UNI-FULLWIDTH", "category": "unicode", "value": chr(0xFF10) + chr(0xFF21) + chr(0xFF41), "escaped": _escape_repr(chr(0xFF10) + chr(0xFF21) + chr(0xFF41)), "expect": "normalize_nfkc"},
        ])

    if categories:
        allowed = {str(c).strip().lower() for c in categories}
        vectors = [v for v in vectors if v["category"] in allowed]

    return {
        "count": len(vectors),
        "max_length": max_length,
        "include_unicode": include_unicode,
        "vectors": vectors,
    }


def generate_numeric_vectors(include_strings: bool = True, include_floats: bool = True) -> dict[str, Any]:
    """Generate boundary integer, float, and numeric-string test vectors."""
    vectors: list[dict[str, Any]] = [
        {"id": "NUM-ZERO", "category": "integer", "value": 0, "expect": "handle"},
        {"id": "NUM-NEG-ONE", "category": "integer", "value": -1, "expect": "handle_or_reject_unsigned"},
        {"id": "NUM-ONE", "category": "integer", "value": 1, "expect": "handle"},
        {"id": "NUM-INT32-MIN", "category": "integer", "value": _INT32_MIN, "expect": "handle"},
        {"id": "NUM-INT32-MIN-M1", "category": "integer", "value": _INT32_MIN - 1, "expect": "handle_64bit_or_reject"},
        {"id": "NUM-INT32-MAX", "category": "integer", "value": _INT32_MAX, "expect": "handle"},
        {"id": "NUM-INT32-MAX-P1", "category": "integer", "value": _INT32_MAX + 1, "expect": "handle_64bit_or_reject"},
        {"id": "NUM-INT64-MIN", "category": "integer", "value": _INT64_MIN, "expect": "handle"},
        {"id": "NUM-INT64-MAX", "category": "integer", "value": _INT64_MAX, "expect": "handle"},
        {"id": "NUM-UINT64-MAX", "category": "integer", "value": _UINT64_MAX, "expect": "handle_bigint_or_reject"},
    ]
    if include_floats:
        vectors.extend([
            {"id": "FLT-ZERO-NEG", "category": "float", "value": -0.0, "expect": "normalize_zero"},
            {"id": "FLT-TINY", "category": "float", "value": 1e-308, "expect": "handle_subnormal"},
            {"id": "FLT-HUGE", "category": "float", "value": 1e308, "expect": "handle_or_cap"},
            {"id": "FLT-PRECISION", "category": "float", "value": 0.1 + 0.2, "expect": "decimal_safe"},
        ])
    if include_strings:
        vectors.extend([
            {"id": "NUMSTR-LEADING-ZERO", "category": "numeric_string", "value": "00042", "expect": "decimal_not_octal"},
            {"id": "NUMSTR-PLUS", "category": "numeric_string", "value": "+123", "expect": "parse_or_reject"},
            {"id": "NUMSTR-SCI", "category": "numeric_string", "value": "1e9", "expect": "reject_if_int_only"},
            {"id": "NUMSTR-NAN", "category": "numeric_string", "value": "NaN", "expect": "reject"},
            {"id": "NUMSTR-INF", "category": "numeric_string", "value": "Infinity", "expect": "reject"},
            {"id": "NUMSTR-NEG-INF", "category": "numeric_string", "value": "-Infinity", "expect": "reject"},
            {"id": "NUMSTR-BIGINT", "category": "numeric_string", "value": "9" * 64, "expect": "reject_overflow"},
            {"id": "NUMSTR-BOOL", "category": "type_confusion", "value": True, "expect": "reject_non_number"},
        ])
    return {"count": len(vectors), "vectors": vectors}


def generate_json_vectors(max_depth: int = 16, wide_keys: int = 32) -> dict[str, Any]:
    """Generate defensive JSON structural and syntax edge-case payloads."""
    if not isinstance(max_depth, int) or max_depth < 2 or max_depth > 128:
        raise ValueError("max_depth must be between 2 and 128")
    if not isinstance(wide_keys, int) or wide_keys < 2 or wide_keys > 512:
        raise ValueError("wide_keys must be between 2 and 512")

    nested_obj = ("{\"a\":" * max_depth) + "1" + ("}" * max_depth)
    nested_arr = ("[" * max_depth) + "1" + ("]" * max_depth)
    wide_obj = json.dumps({f"k{i}": i for i in range(wide_keys)})
    vectors: list[dict[str, Any]] = [
        {"id": "JSON-EMPTY-OBJ", "category": "structure", "payload": "{}", "expect": "handle"},
        {"id": "JSON-EMPTY-ARR", "category": "structure", "payload": "[]", "expect": "handle"},
        {"id": "JSON-NULL-ROOT", "category": "type_edge", "payload": "null", "expect": "reject_if_obj_expected"},
        {"id": "JSON-PRIMITIVE-ROOT", "category": "type_edge", "payload": "\"hello\"", "expect": "reject_if_obj_expected"},
        {"id": "JSON-DEEP-OBJ", "category": "depth", "payload": nested_obj, "depth": max_depth, "expect": "enforce_depth_limit"},
        {"id": "JSON-DEEP-ARR", "category": "depth", "payload": nested_arr, "depth": max_depth, "expect": "enforce_depth_limit"},
        {"id": "JSON-WIDE-OBJ", "category": "width", "payload": wide_obj, "key_count": wide_keys, "expect": "handle_or_cap"},
        {"id": "JSON-EMPTY-KEY", "category": "keys", "payload": "{\"\": 1}", "expect": "handle_or_reject"},
        {"id": "JSON-DUP-KEY", "category": "keys", "payload": "{\"role\": \"user\", \"role\": \"viewer\"}", "expect": "reject_duplicate_keys"},
        {"id": "JSON-TRAILING-COMMA", "category": "syntax", "payload": "{\"a\": 1,}", "expect": "reject_invalid_json"},
        {"id": "JSON-TRUNCATED", "category": "syntax", "payload": "{\"a\": [1, 2", "expect": "reject_invalid_json"},
        {"id": "JSON-NONSTD-NAN", "category": "syntax", "payload": "{\"x\": NaN}", "expect": "reject_nonstandard"},
    ]
    return {"count": len(vectors), "max_depth": max_depth, "wide_keys": wide_keys, "vectors": vectors}


def generate_datetime_email_vectors(domains: list[str] | None = None) -> dict[str, Any]:
    """Generate leap/DST date, RFC 2606 email, and URL edge-case test vectors."""
    dom_list = [str(d).strip() for d in (domains or ["example.com", "example.org"]) if str(d).strip()]
    primary = dom_list[0]
    secondary = dom_list[-1]
    vectors: list[dict[str, Any]] = [
        {"id": "DATE-LEAP-VALID", "category": "datetime", "value": "2024-02-29", "expect": "accept"},
        {"id": "DATE-NONLEAP-INVALID", "category": "datetime", "value": "2026-02-29", "expect": "reject"},
        {"id": "DATE-CENTURY-NONLEAP", "category": "datetime", "value": "1900-02-29", "expect": "reject"},
        {"id": "DATE-2000-LEAP", "category": "datetime", "value": "2000-02-29", "expect": "accept"},
        {"id": "DATE-EPOCH", "category": "datetime", "value": "1970-01-01T00:00:00Z", "expect": "accept"},
        {"id": "DATE-DST-SPRING", "category": "datetime", "value": "2026-03-08T02:30:00", "expect": "handle_nonexistent_local"},
        {"id": "DATE-DST-FALL", "category": "datetime", "value": "2026-11-01T01:30:00", "expect": "handle_ambiguous_local"},
        {"id": "DATE-MONTH-31-BAD", "category": "datetime", "value": "2026-04-31", "expect": "reject"},
        {"id": "EMAIL-PLUS-TAG", "category": "email", "value": f"qa+boundary@{primary}", "expect": "accept"},
        {"id": "EMAIL-MISSING-AT", "category": "email", "value": f"qa.{primary}", "expect": "reject"},
        {"id": "EMAIL-DOUBLE-DOT", "category": "email", "value": f"a..b@{primary}", "expect": "reject"},
        {"id": "EMAIL-LEADING-DOT", "category": "email", "value": f".user@{secondary}", "expect": "reject"},
        {"id": "EMAIL-LONG-LOCAL", "category": "email", "value": f"{'a' * 65}@{primary}", "expect": "reject_rfc5321"},
        {"id": "EMAIL-CASE-MIXED", "category": "email", "value": f"User.Name@{primary.upper()}", "expect": "normalize_domain"},
        {"id": "URL-VALID-QUERY", "category": "url", "value": f"https://{primary}/search?q=a+b&page=1#top", "expect": "accept"},
        {"id": "URL-LONG-QUERY", "category": "url", "value": f"https://{primary}/api?p={'x' * 512}", "expect": "enforce_limit_or_accept"},
        {"id": "URL-MISSING-SCHEME", "category": "url", "value": f"{primary}/path", "expect": "reject_or_normalize"},
        {"id": "URL-TRAILING-DOT-HOST", "category": "url", "value": f"https://{secondary}./health", "expect": "normalize_host"},
    ]
    return {"count": len(vectors), "domains": dom_list, "vectors": vectors}


def evaluate_resilience_report(outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    """Score parser/validator execution outcomes against defensive boundary vectors."""
    if not isinstance(outcomes, list) or not outcomes:
        raise ValueError("outcomes must be a non-empty list of objects")
    counts = {"pass": 0, "handled": 0, "fail": 0, "crash": 0, "timeout": 0}
    by_category: dict[str, dict[str, int]] = {}
    failing_ids: list[str] = []

    for idx, item in enumerate(outcomes):
        if not isinstance(item, dict):
            raise ValueError(f"Outcome at index {idx} must be an object")
        vid = str(item.get("id", f"vec-{idx}"))
        cat = str(item.get("category", "general"))
        status = str(item.get("status", "fail")).strip().lower()
        if status not in counts:
            raise ValueError(f"Unsupported outcome status '{status}'")
        counts[status] += 1
        cat_bucket = by_category.setdefault(cat, {"total": 0, "ok": 0, "issues": 0})
        cat_bucket["total"] += 1
        if status in ("pass", "handled"):
            cat_bucket["ok"] += 1
        else:
            cat_bucket["issues"] += 1
            failing_ids.append(vid)

    total = len(outcomes)
    ok_total = counts["pass"] + counts["handled"]
    pass_rate = round(ok_total / total, 4)
    penalty = counts["crash"] * 25 + counts["timeout"] * 15 + counts["fail"] * 8
    score = max(0, min(100, round(pass_rate * 100) - (counts["crash"] * 10)))
    if counts["crash"] > 0 or score < 60:
        grade = "F" if counts["crash"] >= 2 else "D"
        verdict = "fail"
    elif penalty > 0:
        grade = "B" if score >= 80 else "C"
        verdict = "warn"
    else:
        grade = "A+"
        verdict = "pass"

    return {
        "total": total,
        "status_counts": counts,
        "pass_rate": pass_rate,
        "resilience_score": score,
        "grade": grade,
        "verdict": verdict,
        "by_category": by_category,
        "failing_ids": failing_ids,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_string_vectors":
            result = generate_string_vectors(
                max_length=int(args.get("max_length", 512)),
                include_unicode=bool(args.get("include_unicode", True)),
                categories=args.get("categories"),
            )
        elif tool_name == "generate_numeric_vectors":
            result = generate_numeric_vectors(
                include_strings=bool(args.get("include_strings", True)),
                include_floats=bool(args.get("include_floats", True)),
            )
        elif tool_name == "generate_json_vectors":
            result = generate_json_vectors(
                max_depth=int(args.get("max_depth", 16)),
                wide_keys=int(args.get("wide_keys", 32)),
            )
        elif tool_name == "generate_datetime_email_vectors":
            result = generate_datetime_email_vectors(domains=args.get("domains"))
        elif tool_name == "evaluate_resilience_report":
            result = evaluate_resilience_report(args["outcomes"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Defensive boundary fuzz vectors")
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
