"""API Mock Sandbox — offline declarative HTTP mock route matcher & simulator.

Pure Python 3.12 stdlib. Zero sockets, zero HTTP clients, zero sleeping.
Latency is simulated strictly as metadata in the returned response envelope.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import random
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-mock-sandbox"

ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "*", "ANY"})
TOKEN_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")
CURLY_PARAM_RE = re.compile(r"^\{([a-zA-Z_][a-zA-Z0-9_]*)\}$")
COLON_PARAM_RE = re.compile(r"^:([a-zA-Z_][a-zA-Z0-9_]*)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_mock_route",
        "description": "Match an offline HTTP request descriptor against declarative mock routes, extract path params, evaluate status/latency rules, and render the fixture body.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "request": {"type": "object"},
                "seed": {"type": "integer", "description": "Optional seed for deterministic jitter/failure simulation."},
            },
            "required": ["routes", "request"],
        },
    },
    {
        "name": "simulate_mock_scenario",
        "description": "Execute a batch of simulated HTTP requests against a mock route table and return per-request responses plus aggregate metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "requests": {"type": "array", "items": {"type": "object"}},
                "seed": {"type": "integer"},
            },
            "required": ["routes", "requests"],
        },
    },
    {
        "name": "validate_mock_routes",
        "description": "Validate mock route definitions for invalid methods, duplicate patterns, and malformed status codes or latency bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
]


def _split_path(path: str) -> list[str]:
    clean = path.split("?", 1)[0].strip()
    if not clean.startswith("/"):
        clean = "/" + clean
    parts = [p for p in clean.split("/") if p]
    return parts


def _parse_query_string(raw_path: str, explicit_query: dict[str, Any] | None) -> dict[str, str]:
    merged: dict[str, str] = {}
    if "?" in raw_path:
        qs = raw_path.split("?", 1)[1]
        for pair in qs.split("&"):
            if not pair:
                continue
            if "=" in pair:
                k, v = pair.split("=", 1)
                merged[k.strip()] = v.strip()
            else:
                merged[pair.strip()] = ""
    if isinstance(explicit_query, dict):
        for k, v in explicit_query.items():
            merged[str(k)] = "" if v is None else str(v)
    return merged


def _match_path_pattern(pattern: str, req_path: str) -> tuple[bool, dict[str, str], tuple[int, int, int]]:
    pat_segs = _split_path(pattern)
    req_segs = _split_path(req_path)
    params: dict[str, str] = {}
    exact_count = 0
    param_count = 0
    wildcard = 0

    for idx, p_seg in enumerate(pat_segs):
        if p_seg == "*":
            wildcard = 1
            params["wildcard"] = "/".join(req_segs[idx:])
            return True, params, (exact_count, -param_count, -wildcard)
        if idx >= len(req_segs):
            return False, {}, (0, 0, 0)
        r_seg = req_segs[idx]
        m_curly = CURLY_PARAM_RE.match(p_seg)
        m_colon = COLON_PARAM_RE.match(p_seg)
        if m_curly:
            params[m_curly.group(1)] = r_seg
            param_count += 1
        elif m_colon:
            params[m_colon.group(1)] = r_seg
            param_count += 1
        elif p_seg == r_seg:
            exact_count += 1
        else:
            return False, {}, (0, 0, 0)

    if len(req_segs) != len(pat_segs):
        return False, {}, (0, 0, 0)
    return True, params, (exact_count, -param_count, 0)


def _norm_headers(headers: dict[str, Any] | None) -> dict[str, str]:
    if not isinstance(headers, dict):
        return {}
    return {str(k).strip().lower(): str(v) for k, v in headers.items()}


def _lookup_context(ctx: dict[str, Any], expr: str) -> str:
    parts = expr.split(".")
    cur: Any = ctx
    for part in parts:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return f"{{{{{expr}}}}}"
    return "" if cur is None else str(cur)


def _render_template(obj: Any, ctx: dict[str, Any]) -> Any:
    if isinstance(obj, str):
        exact = TOKEN_RE.fullmatch(obj)
        if exact:
            expr = exact.group(1)
            parts = expr.split(".")
            cur: Any = ctx
            for part in parts:
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    return obj
            return cur
        return TOKEN_RE.sub(lambda m: _lookup_context(ctx, m.group(1)), obj)
    if isinstance(obj, list):
        return [_render_template(item, ctx) for item in obj]
    if isinstance(obj, dict):
        return {str(k): _render_template(v, ctx) for k, v in obj.items()}
    return obj


def _rule_matches(
    when: dict[str, Any],
    headers: dict[str, str],
    query: dict[str, str],
    params: dict[str, str],
    body: Any,
) -> bool:
    if not isinstance(when, dict):
        return False
    if "header" in when and isinstance(when["header"], dict):
        for k, v in when["header"].items():
            if headers.get(str(k).strip().lower()) != str(v):
                return False
    if "query" in when and isinstance(when["query"], dict):
        for k, v in when["query"].items():
            if query.get(str(k)) != str(v):
                return False
    if "path_param" in when and isinstance(when["path_param"], dict):
        for k, v in when["path_param"].items():
            if params.get(str(k)) != str(v):
                return False
    if "body_contains" in when:
        body_str = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        if str(when["body_contains"]) not in body_str:
            return False
    return True


def _compute_latency(route: dict[str, Any], rule: dict[str, Any] | None, rng: random.Random) -> int:
    source = rule if (rule and ("delay_ms" in rule or "latency_ms" in rule)) else route
    if "delay_ms" in source:
        return max(0, int(source["delay_ms"]))
    lat = source.get("latency_ms")
    if isinstance(lat, (int, float)):
        return max(0, int(lat))
    if isinstance(lat, list) and len(lat) == 2:
        lo, hi = int(lat[0]), int(lat[1])
        if hi < lo:
            lo, hi = hi, lo
        return max(0, rng.randint(lo, hi))
    if isinstance(lat, dict):
        lo = int(lat.get("min", 0))
        hi = int(lat.get("max", lo))
        if hi < lo:
            lo, hi = hi, lo
        return max(0, rng.randint(lo, hi))
    return 0


def validate_routes(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate declarative mock routes for syntax and conflict errors."""
    if not isinstance(routes, list):
        raise ValueError("'routes' must be a list of route objects")
    issues: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for idx, route in enumerate(routes):
        if not isinstance(route, dict):
            issues.append({"index": idx, "severity": "error", "detail": "Route entry must be an object."})
            continue
        method = str(route.get("method", "GET")).strip().upper()
        if method not in ALLOWED_METHODS:
            issues.append({"index": idx, "severity": "error", "detail": f"Invalid HTTP method: {method!r}"})
        path = str(route.get("path", "")).strip()
        if not path.startswith("/"):
            issues.append({"index": idx, "severity": "error", "detail": f"Route path must start with '/': {path!r}"})
        norm_key = (method, "/" + "/".join(_split_path(path)))
        if norm_key in seen:
            issues.append({"index": idx, "severity": "warning", "detail": f"Duplicate route definition: {method} {norm_key[1]}"})
        seen.add(norm_key)
        status = route.get("status", 200)
        if isinstance(status, bool) or not isinstance(status, int) or not (100 <= status <= 599):
            issues.append({"index": idx, "severity": "error", "detail": f"Invalid HTTP status code: {status!r}"})
        fail_rate = route.get("failure_rate")
        if fail_rate is not None and not (0.0 <= float(fail_rate) <= 1.0):
            issues.append({"index": idx, "severity": "error", "detail": "failure_rate must be between 0.0 and 1.0"})
    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "route_count": len(routes),
        "issue_count": len(issues),
        "issues": issues,
    }


def match_request(
    routes: list[dict[str, Any]],
    request: dict[str, Any],
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Match a single offline request descriptor and render its simulated response."""
    if not isinstance(routes, list):
        raise ValueError("'routes' must be a list")
    if not isinstance(request, dict):
        raise ValueError("'request' must be an object")
    active_rng = rng if rng is not None else random.Random(0)
    method = str(request.get("method", "GET")).strip().upper()
    raw_path = str(request.get("path", "/")).strip() or "/"
    query = _parse_query_string(raw_path, request.get("query"))
    headers = _norm_headers(request.get("headers"))
    body = request.get("body")

    candidates: list[tuple[tuple[int, int, int, int], int, dict[str, Any], dict[str, str]]] = []
    for idx, route in enumerate(routes):
        if not isinstance(route, dict):
            continue
        r_method = str(route.get("method", "GET")).strip().upper()
        if r_method not in {method, "*", "ANY"}:
            continue
        r_path = str(route.get("path", "/"))
        matched, params, path_score = _match_path_pattern(r_path, raw_path)
        if not matched:
            continue
        req_query = route.get("match_query")
        if isinstance(req_query, dict) and any(query.get(str(k)) != str(v) for k, v in req_query.items()):
            continue
        req_headers = _norm_headers(route.get("match_headers"))
        if any(headers.get(k) != v for k, v in req_headers.items()):
            continue
        method_exact = 1 if r_method == method else 0
        rank = (method_exact, path_score[0], path_score[1], path_score[2])
        candidates.append((rank, -idx, route, params))

    if not candidates:
        return {
            "matched": False,
            "route": None,
            "path_params": {},
            "rule_applied": None,
            "response": {
                "status": 404,
                "headers": {"content-type": "application/json"},
                "body": {"error": "No matching mock route", "method": method, "path": raw_path.split("?", 1)[0]},
                "simulated_latency_ms": 0,
            },
        }

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    _, _, route, params = candidates[0]

    applied_rule: dict[str, Any] | None = None
    rule_name: str | None = None
    for r_idx, rule in enumerate(route.get("rules") or []):
        if isinstance(rule, dict) and _rule_matches(rule.get("when", {}), headers, query, params, body):
            applied_rule = rule
            rule_name = str(rule.get("name", f"rule-{r_idx}"))
            break

    status = int(applied_rule["status"]) if (applied_rule and "status" in applied_rule) else int(route.get("status", 200))
    resp_headers = {"content-type": "application/json"}
    if isinstance(route.get("headers"), dict):
        resp_headers.update({str(k).lower(): str(v) for k, v in route["headers"].items()})
    if applied_rule and isinstance(applied_rule.get("headers"), dict):
        resp_headers.update({str(k).lower(): str(v) for k, v in applied_rule["headers"].items()})

    template_body = applied_rule["body"] if (applied_rule and "body" in applied_rule) else route.get("body", {})
    fail_rate = float(route.get("failure_rate", 0.0))
    if applied_rule is None and fail_rate > 0.0 and active_rng.random() < fail_rate:
        status = int(route.get("failure_status", 503))
        template_body = route.get("failure_body", {"error": "Simulated transient failure"})
        rule_name = "simulated_failure_rate"

    ctx = {
        "path": params,
        "query": query,
        "header": headers,
        "body": body if isinstance(body, dict) else {},
        "method": method,
        "route": str(route.get("path", "/")),
    }
    rendered_body = _render_template(template_body, ctx)
    latency_ms = _compute_latency(route, applied_rule, active_rng)

    return {
        "matched": True,
        "route": {"method": str(route.get("method", "GET")).upper(), "path": str(route.get("path", "/"))},
        "path_params": params,
        "rule_applied": rule_name,
        "response": {
            "status": status,
            "headers": resp_headers,
            "body": rendered_body,
            "simulated_latency_ms": latency_ms,
        },
    }


def simulate_scenario(
    routes: list[dict[str, Any]],
    requests: list[dict[str, Any]],
    seed: int | None = None,
) -> dict[str, Any]:
    """Run a batch of mock requests and aggregate status and latency telemetry."""
    if not isinstance(requests, list):
        raise ValueError("'requests' must be a list")
    rng = random.Random(seed if seed is not None else 42)
    results = [match_request(routes, req, rng=rng) for req in requests]
    status_counts: Counter[str] = Counter(str(r["response"]["status"]) for r in results)
    total_latency = sum(r["response"]["simulated_latency_ms"] for r in results)
    matched_count = sum(1 for r in results if r["matched"])
    return {
        "total_requests": len(results),
        "matched_count": matched_count,
        "unmatched_count": len(results) - matched_count,
        "status_counts": dict(status_counts),
        "total_simulated_latency_ms": total_latency,
        "avg_simulated_latency_ms": round(total_latency / len(results), 2) if results else 0.0,
        "results": results,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured response."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "match_mock_route":
            if "routes" not in args or "request" not in args:
                return {"ok": False, "error": "Missing required arguments: routes, request"}
            seed = args.get("seed")
            rng = random.Random(int(seed)) if seed is not None else random.Random(42)
            return {"ok": True, "result": match_request(args["routes"], args["request"], rng=rng)}
        if tool_name == "simulate_mock_scenario":
            if "routes" not in args or "requests" not in args:
                return {"ok": False, "error": "Missing required arguments: routes, requests"}
            seed = int(args["seed"]) if args.get("seed") is not None else None
            return {"ok": True, "result": simulate_scenario(args["routes"], args["requests"], seed=seed)}
        if tool_name == "validate_mock_routes":
            if "routes" not in args:
                return {"ok": False, "error": "Missing required argument: routes"}
            return {"ok": True, "result": validate_routes(args["routes"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="API Mock Sandbox CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 2
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
