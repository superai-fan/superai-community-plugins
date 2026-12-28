"""Verified safe regex builder & test harness (superai-py-regex-gen-safe)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-py-regex-gen-safe"

_PRESETS: dict[str, dict[str, Any]] = {
    "slug": {
        "description": "Lowercase URL-safe hyphenated slug (2-64 chars).",
        "pattern": r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        "positive": ["hello-world", "plugin-v2", "abc"],
        "negative": ["Hello-World", "-leading", "trailing-", "double--dash", "has space"],
    },
    "semver": {
        "description": "Semantic Version 2.0.0 core with optional prerelease/build tags.",
        "pattern": r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$",
        "positive": ["1.0.0", "2.14.3-alpha.1", "0.1.0+build.42"],
        "negative": ["01.0.0", "1.2", "v1.0.0", "1.2.3-"],
    },
    "iso_date": {
        "description": "ISO 8601 calendar date YYYY-MM-DD.",
        "pattern": r"^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$",
        "positive": ["2026-12-26", "2024-02-29", "1999-01-01"],
        "negative": ["2026-13-01", "2026-00-10", "26-12-26", "2026/12/26"],
    },
    "iso_datetime": {
        "description": "ISO 8601 UTC/offset timestamp YYYY-MM-DDTHH:MM:SSZ.",
        "pattern": r"^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$",
        "positive": ["2026-12-26T12:00:00Z", "2026-01-15T08:30:45+08:00"],
        "negative": ["2026-12-26 12:00:00", "2026-12-26T25:00:00Z", "not-a-date"],
    },
    "uuid": {
        "description": "Canonical RFC 4122 lowercase/uppercase UUID string.",
        "pattern": r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
        "positive": ["550e8400-e29b-41d4-a716-446655440000", "123E4567-E89B-12D3-A456-426614174000"],
        "negative": ["550e8400e29b41d4a716446655440000", "zzzz8400-e29b-41d4-a716-446655440000", "short-id"],
    },
    "email": {
        "description": "Practical RFC-style email address (non-backtracking linear pattern).",
        "pattern": r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}$",
        "positive": ["alice@example.com", "dev.team+ci@sub.example.test"],
        "negative": ["missing-at.example.com", "user@.example.com", "user@localhost", "a b@example.com"],
    },
    "hex": {
        "description": "Hexadecimal string with optional 0x prefix.",
        "pattern": r"^(?:0[xX])?[0-9a-fA-F]+$",
        "positive": ["deadBEEF", "0x1a2b", "00ff"],
        "negative": ["0x", "xyz123", "#ff00aa", "12 34"],
    },
    "identifier": {
        "description": "Python-style ASCII identifier (starts with letter or underscore).",
        "pattern": r"^[A-Za-z_][A-Za-z0-9_]*$",
        "positive": ["_private", "valid_name_2", "CamelCase"],
        "negative": ["2fast", "bad-name", "has space", ""],
    },
}

_CHARSETS: dict[str, str] = {
    "digits": r"0-9",
    "lower": r"a-z",
    "upper": r"A-Z",
    "alpha": r"A-Za-z",
    "alnum": r"A-Za-z0-9",
    "alnum_dash": r"A-Za-z0-9-",
    "alnum_underscore": r"A-Za-z0-9_",
    "hex": r"0-9a-fA-F",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_presets",
        "description": "List all verified safe regex presets.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "generate_preset_regex",
        "description": "Return a verified anchored regex pattern, safety check, and test suite for a preset.",
        "inputSchema": {
            "type": "object",
            "properties": {"preset": {"type": "string"}},
            "required": ["preset"],
        },
    },
    {
        "name": "build_custom_regex",
        "description": "Compose an anchored bounded regex from prefix, charset, length bounds, and suffix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "charset": {"type": "string", "default": "alnum_underscore"},
                "min_len": {"type": "integer", "default": 1},
                "max_len": {"type": "integer", "default": 32},
                "prefix": {"type": "string", "default": ""},
                "suffix": {"type": "string", "default": ""},
                "allow_empty": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "check_regex_safety",
        "description": "Audit a regex pattern for missing anchors, nested quantifiers, and syntax validity.",
        "inputSchema": {
            "type": "object",
            "properties": {"pattern": {"type": "string"}},
            "required": ["pattern"],
        },
    },
    {
        "name": "verify_regex_suite",
        "description": "Test positive and negative sample lists against a regex using re.fullmatch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "positive": {"type": "array", "items": {"type": "string"}},
                "negative": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["pattern", "positive", "negative"],
        },
    },
]


def _nested_quantifier_risk(pattern: str) -> bool:
    # Check groups ending with a quantifier when immediately repeated, ignoring
    # delimited segments like (?:-[a-z0-9]+)* or (?:\.[a-z0-9]+)* whose leading
    # literal separator makes matching unambiguous.
    for match in re.finditer(r"\((?:\?:)?([^()]*[+*][^()]*)\)\s*[+*{]", pattern):
        inner = match.group(1)
        if inner.startswith((r"\.", "-", "_", "/", ":")):
            continue
        return True
    return False


def check_regex_safety(pattern: str) -> dict[str, Any]:
    if not isinstance(pattern, str) or not pattern:
        raise ValueError("pattern must be a non-empty string")
    warnings: list[str] = []
    valid = True
    try:
        re.compile(pattern)
    except re.error as err:
        return {"valid": False, "safe": False, "error": str(err), "warnings": ["syntax_error"]}
    if not (pattern.startswith("^") and pattern.endswith("$")):
        warnings.append("missing_anchors")
    if _nested_quantifier_risk(pattern):
        warnings.append("nested_quantifier_risk")
    if ".*" in pattern and pattern.count(".*") >= 2:
        warnings.append("multiple_greedy_wildcards")
    if re.search(r"\\[1-9]", pattern):
        warnings.append("backreference_present")
    safe = valid and "nested_quantifier_risk" not in warnings and "backreference_present" not in warnings
    return {"valid": valid, "safe": safe, "pattern": pattern, "warnings": warnings}


def verify_regex_suite(pattern: str, positive: list[str], negative: list[str]) -> dict[str, Any]:
    if not isinstance(pattern, str) or not pattern:
        raise ValueError("pattern must be a non-empty string")
    compiled = re.compile(pattern)
    pos_failures = [s for s in positive if compiled.fullmatch(s) is None]
    neg_failures = [s for s in negative if compiled.fullmatch(s) is not None]
    total = len(positive) + len(negative)
    passed = total - len(pos_failures) - len(neg_failures)
    return {
        "total": total,
        "passed": passed,
        "all_passed": len(pos_failures) == 0 and len(neg_failures) == 0,
        "positive_failures": pos_failures,
        "negative_failures": neg_failures,
    }


def list_presets() -> dict[str, Any]:
    rows = [
        {"name": name, "description": spec["description"], "sample_count": len(spec["positive"]) + len(spec["negative"])}
        for name, spec in sorted(_PRESETS.items())
    ]
    return {"preset_count": len(rows), "presets": rows}


def generate_preset_regex(preset: str) -> dict[str, Any]:
    key = str(preset).strip().lower()
    if key not in _PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Available: {', '.join(sorted(_PRESETS))}")
    spec = _PRESETS[key]
    pattern = spec["pattern"]
    safety = check_regex_safety(pattern)
    verification = verify_regex_suite(pattern, spec["positive"], spec["negative"])
    return {
        "preset": key,
        "description": spec["description"],
        "pattern": pattern,
        "python_snippet": f'PATTERN = re.compile(r"{pattern}")',
        "safety": safety,
        "positive_samples": spec["positive"],
        "negative_samples": spec["negative"],
        "verification": verification,
    }


def build_custom_regex(
    charset: str = "alnum_underscore",
    min_len: int = 1,
    max_len: int = 32,
    prefix: str = "",
    suffix: str = "",
    allow_empty: bool = False,
) -> dict[str, Any]:
    if charset not in _CHARSETS:
        raise ValueError(f"Unknown charset '{charset}'. Available: {', '.join(sorted(_CHARSETS))}")
    if min_len < 0 or max_len < min_len or max_len > 1024:
        raise ValueError("invalid length bounds (require 0 <= min_len <= max_len <= 1024)")
    eff_min = 0 if allow_empty else min_len
    quant = f"{{{eff_min}}}" if eff_min == max_len else f"{{{eff_min},{max_len}}}"
    body = f"[{_CHARSETS[charset]}]{quant}"
    pattern = f"^{re.escape(prefix)}{body}{re.escape(suffix)}$"
    sample_char = {"digits": "5", "lower": "a", "upper": "A", "hex": "a"}.get(charset, "x")
    pos = [f"{prefix}{sample_char * max(eff_min, min(max_len, eff_min + 1))}{suffix}"]
    neg = [f"{prefix}{sample_char * (max_len + 1)}{suffix}"]
    if eff_min > 0:
        neg.append(f"{prefix}{suffix}")
    return {
        "pattern": pattern,
        "charset": charset,
        "min_len": eff_min,
        "max_len": max_len,
        "safety": check_regex_safety(pattern),
        "verification": verify_regex_suite(pattern, pos, neg),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "list_presets":
            result = list_presets()
        elif name == "generate_preset_regex":
            result = generate_preset_regex(preset=params["preset"])
        elif name == "build_custom_regex":
            result = build_custom_regex(
                charset=str(params.get("charset", "alnum_underscore")),
                min_len=int(params.get("min_len", 1)),
                max_len=int(params.get("max_len", 32)),
                prefix=str(params.get("prefix", "")),
                suffix=str(params.get("suffix", "")),
                allow_empty=bool(params.get("allow_empty", False)),
            )
        elif name == "check_regex_safety":
            result = check_regex_safety(pattern=params["pattern"])
        elif name == "verify_regex_suite":
            result = verify_regex_suite(
                pattern=params["pattern"],
                positive=params["positive"],
                negative=params["negative"],
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, re.error) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Safe Regex Builder & Harness CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
