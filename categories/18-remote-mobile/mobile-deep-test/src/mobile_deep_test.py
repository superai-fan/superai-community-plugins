"""Cross-OS Route-Pattern Matcher & Fuzzer - stdlib only.

Generates deterministic edge-case URL test suites for mobile route patterns,
detects multi-match precedence ambiguity, runs assertion suites, and validates
captured parameter constraints.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-deep-test"

_DEFAULT_ORIGIN = "https://app.example.com"
_PARAM_CHECKS: dict[str, str] = {
    "int": r"^\d+$",
    "uuid": r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
    "slug": r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    "alpha": r"^[A-Za-z]+$",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_edge_urls",
        "description": "Generate deterministic edge-case URLs for fuzz-testing a declarative mobile route pattern.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Route pattern (e.g. /orders/:id)."},
                "base_origin": {"type": "string", "description": "Origin URL (default https://app.example.com)."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "run_route_test_suite",
        "description": "Execute a list of {url, expect_screen, expect_params} assertions against a route table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "description": "Ordered route table [{pattern, screen}]."},
                "cases": {"type": "array", "description": "Test cases [{url, expect_matched, expect_screen, expect_params}]."},
            },
            "required": ["routes", "cases"],
        },
    },
    {
        "name": "find_ambiguous_matches",
        "description": "Probe a route table with generated edge URLs and explicit URLs to flag ambiguous multi-pattern hits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "description": "Route table [{pattern, screen}]."},
                "extra_urls": {"type": "array", "items": {"type": "string"}, "description": "Additional URLs to probe."},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "validate_param_constraints",
        "description": "Validate extracted route parameter values against int/uuid/slug/alpha/regex/enum constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "params": {"type": "object", "description": "Captured route parameter dict."},
                "rules": {"type": "object", "description": "Param name -> {type, min_len, max_len, enum} rules."},
            },
            "required": ["params", "rules"],
        },
    },
]


def _extract_path(url: str) -> str:
    text = str(url or "").strip()
    if "://" in text:
        _, rest = text.split("://", 1)
        path = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
    else:
        path = text if text.startswith("/") else "/" + text
    return path.split("#", 1)[0].split("?", 1)[0]


def _raw_segments(path: str) -> list[str]:
    if not path or path == "/":
        return []
    text = path[1:] if path.startswith("/") else path
    if text.endswith("/"):
        text = text[:-1]
    if not text:
        return []
    return text.split("/")


def _has_bad_encoding(path: str) -> bool:
    i = 0
    n = len(path)
    while i < n:
        if path[i] == "%":
            if i + 2 >= n or not all(c in "0123456789abcdefABCDEF" for c in path[i + 1 : i + 3]):
                return True
            i += 3
        else:
            i += 1
    return False


def _match_route(pattern: str, path: str) -> tuple[bool, dict[str, str]]:
    p_segs = [s for s in _raw_segments(pattern) if s]
    u_segs = _raw_segments(path)
    if any(s == "" for s in u_segs):
        return False, {}
    params: dict[str, str] = {}
    for idx, ps in enumerate(p_segs):
        if ps in ("*", "**"):
            params["wildcard"] = "/".join(u_segs[idx:])
            return True, params
        if idx >= len(u_segs):
            return False, {}
        seg = u_segs[idx]
        if ps.startswith(":"):
            params[ps[1:]] = seg
        elif ps != seg:
            return False, {}
    if len(p_segs) != len(u_segs):
        return False, {}
    return True, params


def generate_edge_urls(
    pattern: str,
    base_origin: str = _DEFAULT_ORIGIN,
) -> dict[str, Any]:
    """Generate deterministic edge-case URLs for a route pattern."""
    pat = str(pattern or "").strip()
    if not pat.startswith("/"):
        raise ValueError("pattern must start with '/'")
    origin = str(base_origin or _DEFAULT_ORIGIN).rstrip("/")

    segs = [s for s in _raw_segments(pat) if s]
    happy_segs = ["sample-42" if s.startswith(":") else ("a/b" if s in ("*", "**") else s) for s in segs]
    happy_path = "/" + "/".join(happy_segs)

    cases: list[dict[str, str]] = [
        {"kind": "happy", "url": f"{origin}{happy_path}"},
        {"kind": "trailing_slash", "url": f"{origin}{happy_path}/"},
        {"kind": "upper_case", "url": f"{origin}{happy_path.upper()}"},
        {"kind": "double_slash", "url": f"{origin}//{ '/'.join(happy_segs) }"},
        {"kind": "query_and_frag", "url": f"{origin}{happy_path}?tab=info#top"},
        {"kind": "encoded_valid", "url": f"{origin}{happy_path}%20item"},
        {"kind": "encoded_broken", "url": f"{origin}{happy_path}%ZZ"},
        {"kind": "dot_traversal", "url": f"{origin}{happy_path}/../admin"},
        {"kind": "long_segment", "url": f"{origin}{happy_path}/" + ("a" * 160)},
    ]
    return {
        "pattern": pat,
        "case_count": len(cases),
        "cases": cases,
    }


def run_route_test_suite(
    routes: list[dict[str, Any]],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Execute assertion-based route matching tests."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")

    results: list[dict[str, Any]] = []
    passed = 0
    for idx, tc in enumerate(cases, start=1):
        url = str(tc.get("url") or "")
        path = _extract_path(url)
        bad_enc = _has_bad_encoding(path)

        matched_screen = ""
        matched_params: dict[str, str] = {}
        matched = False
        if not bad_enc:
            for r in routes:
                ok, params = _match_route(str(r.get("pattern") or ""), path)
                if ok:
                    matched = True
                    matched_screen = str(r.get("screen") or "")
                    matched_params = params
                    break

        exp_matched = bool(tc.get("expect_matched", True))
        exp_screen = tc.get("expect_screen")
        exp_params = tc.get("expect_params")

        ok_flag = matched == exp_matched
        if ok_flag and exp_screen is not None:
            ok_flag = matched_screen == str(exp_screen)
        if ok_flag and isinstance(exp_params, dict):
            ok_flag = all(matched_params.get(k) == str(v) for k, v in exp_params.items())

        if ok_flag:
            passed += 1
        results.append(
            {
                "case": idx,
                "url": url,
                "passed": ok_flag,
                "matched": matched,
                "bad_encoding": bad_enc,
                "screen": matched_screen,
                "params": matched_params,
            }
        )

    return {
        "all_passed": passed == len(cases),
        "total": len(cases),
        "passed_count": passed,
        "failed_count": len(cases) - passed,
        "results": results,
    }


def find_ambiguous_matches(
    routes: list[dict[str, Any]],
    extra_urls: list[str] | None = None,
) -> dict[str, Any]:
    """Detect URLs matching multiple competing route patterns."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")

    probe_urls: list[str] = list(extra_urls or [])
    for r in routes:
        gen = generate_edge_urls(str(r.get("pattern") or "/"))
        for c in gen["cases"][:3]:
            probe_urls.append(c["url"])

    seen_u: set[str] = set()
    ambiguities: list[dict[str, Any]] = []
    for url in probe_urls:
        if url in seen_u:
            continue
        seen_u.add(url)
        path = _extract_path(url)
        if _has_bad_encoding(path):
            continue
        hits: list[dict[str, str]] = []
        for r in routes:
            ok, _ = _match_route(str(r.get("pattern") or ""), path)
            if ok:
                hits.append({"pattern": str(r.get("pattern")), "screen": str(r.get("screen") or "")})
        if len(hits) > 1:
            ambiguities.append({"url": url, "path": path, "matches": hits})

    return {
        "probed_urls": len(seen_u),
        "ambiguous_count": len(ambiguities),
        "clean": len(ambiguities) == 0,
        "ambiguities": ambiguities,
    }


def validate_param_constraints(
    params: dict[str, Any],
    rules: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Validate captured route params against type, length, and enum rules."""
    if not isinstance(params, dict) or not isinstance(rules, dict):
        raise ValueError("params and rules must be JSON objects")

    errors: list[dict[str, str]] = []
    for pname, rule in sorted(rules.items()):
        if not isinstance(rule, dict):
            continue
        if pname not in params or params[pname] in (None, ""):
            if rule.get("required", True):
                errors.append({"param": pname, "error": "missing required parameter"})
            continue
        val = str(params[pname])
        rtype = str(rule.get("type") or "").strip().lower()
        if rtype in _PARAM_CHECKS and not re.match(_PARAM_CHECKS[rtype], val):
            errors.append({"param": pname, "error": f"value '{val}' does not match type '{rtype}'"})
        if "min_len" in rule and len(val) < int(rule["min_len"]):
            errors.append({"param": pname, "error": f"length {len(val)} < min_len {rule['min_len']}"})
        if "max_len" in rule and len(val) > int(rule["max_len"]):
            errors.append({"param": pname, "error": f"length {len(val)} > max_len {rule['max_len']}"})
        if isinstance(rule.get("enum"), list) and val not in [str(x) for x in rule["enum"]]:
            errors.append({"param": pname, "error": f"value '{val}' not in allowed enum"})

    return {
        "valid": len(errors) == 0,
        "checked_count": len(rules),
        "error_count": len(errors),
        "errors": errors,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "generate_edge_urls":
        return generate_edge_urls(
            pattern=args["pattern"],
            base_origin=args.get("base_origin", _DEFAULT_ORIGIN),
        )
    if name == "run_route_test_suite":
        return run_route_test_suite(routes=args["routes"], cases=args["cases"])
    if name == "find_ambiguous_matches":
        return find_ambiguous_matches(routes=args["routes"], extra_urls=args.get("extra_urls"))
    if name == "validate_param_constraints":
        return validate_param_constraints(params=args["params"], rules=args["rules"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Route-Pattern Matcher & Fuzzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
