"""Pure-stdlib REST/RPC API design linter, maturity scorer, and OpenAPI 3.1 generator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-design-skill"

_HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
_ROUTE_RE = re.compile(r"^\s*([A-Za-z]+)\s+(\S+)(?:\s*(?:->|#|-)\s*(.+))?\s*$")
_VERSION_SEG_RE = re.compile(r"^v\d+$", re.IGNORECASE)
_BRACE_PARAM_RE = re.compile(r"^\{([A-Za-z_][A-Za-z0-9_]*)\}$")
_COLON_PARAM_RE = re.compile(r"^:([A-Za-z_][A-Za-z0-9_]*)$")
_RPC_SUFFIX_RE = re.compile(r"^([^:]+):([a-z][a-zA-Z0-9_-]*)$")

_VERB_PREFIXES = (
    "get", "list", "fetch", "find", "search", "load", "read",
    "create", "add", "insert", "new", "make", "post",
    "update", "edit", "modify", "set", "patch", "put",
    "delete", "remove", "drop", "destroy", "erase",
    "do", "run", "handle", "process", "perform",
)

_UNCOUNTABLE_OR_SPECIAL = {
    "health", "ready", "live", "status", "metrics", "info", "version",
    "auth", "login", "logout", "refresh", "me", "profile", "config",
    "settings", "metadata", "search", "export", "import", "feedback",
    "media", "data", "staff", "series", "news", "audit", "billing",
    "analytics", "stats", "schema", "docs", "openapi", "swagger",
}

_EXPECTED_STATUS: dict[str, set[int]] = {
    "GET": {200, 206, 304},
    "POST": {200, 201, 202, 204},
    "PUT": {200, 201, 204},
    "PATCH": {200, 204},
    "DELETE": {200, 202, 204},
    "HEAD": {200, 204, 304},
    "OPTIONS": {200, 204},
}

_PAGINATION_STYLES: dict[str, set[str]] = {
    "cursor": {"cursor", "page_token", "next_token", "after", "starting_after"},
    "page": {"page", "page_size", "per_page", "pagesize"},
    "offset": {"offset", "limit"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_paths",
        "description": "Lint endpoint paths for plural nouns, casing, depth, verb leaks, and versioning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array"},
                "max_depth": {"type": "integer"},
                "require_version": {"type": "boolean"},
                "allow_rpc_suffix": {"type": "boolean"},
                "preferred_casing": {"type": "string", "enum": ["kebab", "snake", "camel", "auto"]},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "validate_conventions",
        "description": "Validate HTTP status codes, pagination consistency, and error envelope schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array"},
                "error_envelope": {"type": "object"},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "score_maturity",
        "description": "Score Richardson REST maturity (Levels 0-3) and overall API design quality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array"},
                "uses_hateoas": {"type": "boolean"},
                "error_envelope": {"type": "object"},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "generate_openapi",
        "description": "Generate an OpenAPI 3.1.0 skeleton from concise route specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "version": {"type": "string"},
                "server_url": {"type": "string"},
                "routes": {"type": "array"},
                "error_style": {"type": "string", "enum": ["problem_details", "envelope"]},
                "pagination": {"type": "string", "enum": ["cursor", "page", "offset", "none"]},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "review_api_spec",
        "description": "Run combined path lint, convention audit, maturity score, and Markdown report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "routes": {"type": "array"},
                "error_envelope": {"type": "object"},
                "uses_hateoas": {"type": "boolean"},
                "preferred_casing": {"type": "string", "enum": ["kebab", "snake", "camel", "auto"]},
            },
            "required": ["routes"],
        },
    },
]


def _parse_route(entry: Any) -> dict[str, Any]:
    if isinstance(entry, dict):
        method = str(entry.get("method", "GET")).upper().strip()
        path = str(entry.get("path", "")).strip()
        summary = str(entry.get("summary", "")).strip()
        status_codes = entry.get("status_codes", entry.get("responses", []))
        if isinstance(status_codes, dict):
            codes = [int(k) for k in status_codes.keys() if str(k).isdigit()]
        elif isinstance(status_codes, list):
            codes = [int(c) for c in status_codes if str(c).isdigit()]
        else:
            codes = []
        query_params = [str(p).strip() for p in entry.get("query_params", []) if str(p).strip()]
        returns_error_in_200 = bool(entry.get("returns_error_in_200", False))
        return {
            "method": method,
            "path": path,
            "summary": summary,
            "status_codes": codes,
            "query_params": query_params,
            "returns_error_in_200": returns_error_in_200,
            "has_links": bool(entry.get("has_links", False)),
            "tags": [str(t) for t in entry.get("tags", []) if str(t).strip()],
        }

    text = str(entry).strip()
    match = _ROUTE_RE.match(text)
    if not match:
        if text.startswith("/"):
            return {
                "method": "GET",
                "path": text,
                "summary": "",
                "status_codes": [],
                "query_params": [],
                "returns_error_in_200": False,
                "has_links": False,
                "tags": [],
            }
        raise ValueError(f"Unparseable route specification: {text}")
    return {
        "method": match.group(1).upper(),
        "path": match.group(2),
        "summary": (match.group(3) or "").strip(),
        "status_codes": [],
        "query_params": [],
        "returns_error_in_200": False,
        "has_links": False,
        "tags": [],
    }


def _detect_casing(segment: str) -> str:
    if "-" in segment and "_" not in segment and segment == segment.lower():
        return "kebab"
    if "_" in segment and "-" not in segment and segment == segment.lower():
        return "snake"
    if re.search(r"[a-z][A-Z]", segment):
        return "camel"
    return "flat"


def _looks_like_verb_leak(segment: str) -> bool:
    tokens = re.split(r"[-_]", segment)
    first = tokens[0].lower()
    if first in _VERB_PREFIXES:
        return True
    if re.match(r"^(get|list|fetch|create|update|delete|remove|add|find|run)[A-Z]", segment):
        return True
    return False


def _looks_plural(segment: str) -> bool:
    lower = segment.lower()
    if lower in _UNCOUNTABLE_OR_SPECIAL:
        return True
    if lower.endswith(("ss", "us", "is")):
        return False
    return lower.endswith("s") or lower in ("people", "children", "men", "women", "data")


def _split_version_and_segments(path: str) -> tuple[str, list[str]]:
    clean = path.split("?", 1)[0]
    raw_parts = [p for p in clean.split("/") if p]
    version = ""
    start_idx = 0
    if raw_parts and raw_parts[0].lower() == "api" and len(raw_parts) > 1 and _VERSION_SEG_RE.match(raw_parts[1]):
        version = f"/api/{raw_parts[1].lower()}"
        start_idx = 2
    elif raw_parts and _VERSION_SEG_RE.match(raw_parts[0]):
        version = f"/{raw_parts[0].lower()}"
        start_idx = 1
    return version, raw_parts[start_idx:]


def lint_paths(
    routes: list[Any],
    max_depth: int = 4,
    require_version: bool = True,
    allow_rpc_suffix: bool = True,
    preferred_casing: str = "auto",
) -> dict[str, Any]:
    """Lint endpoint paths for REST naming, casing, depth, verb leaks, and versioning."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")
    casing_pref = preferred_casing.strip().lower()
    if casing_pref not in ("kebab", "snake", "camel", "auto"):
        raise ValueError("preferred_casing must be kebab, snake, camel, or auto")

    parsed_routes = [_parse_route(r) for r in routes]
    issues: list[dict[str, str]] = []
    versions_seen: set[str] = set()
    casings_seen: set[str] = set()
    param_styles: set[str] = set()

    for rt in parsed_routes:
        method, path = rt["method"], rt["path"]
        if method not in _HTTP_METHODS:
            issues.append({"route": f"{method} {path}", "rule": "invalid_method", "severity": "error", "detail": f"Unsupported HTTP method '{method}'."})
        if not path.startswith("/"):
            issues.append({"route": f"{method} {path}", "rule": "missing_leading_slash", "severity": "error", "detail": "Path must start with '/'."})
        if len(path) > 1 and path.endswith("/"):
            issues.append({"route": f"{method} {path}", "rule": "trailing_slash", "severity": "warning", "detail": "Remove trailing slash for canonical URIs."})

        version, segments = _split_version_and_segments(path)
        if version:
            versions_seen.add(version)
        elif require_version:
            issues.append({"route": f"{method} {path}", "rule": "missing_version_prefix", "severity": "warning", "detail": "Prefix public endpoints with a major version like /v1 or /api/v1."})

        if len(segments) > max_depth:
            issues.append({"route": f"{method} {path}", "rule": "excessive_nesting", "severity": "warning", "detail": f"Depth {len(segments)} exceeds max_depth={max_depth}."})

        resource_count = 0
        for idx, seg in enumerate(segments):
            if _BRACE_PARAM_RE.match(seg):
                param_styles.add("braces")
                continue
            if _COLON_PARAM_RE.match(seg):
                param_styles.add("colon")
                issues.append({"route": f"{method} {path}", "rule": "non_openapi_param_style", "severity": "info", "detail": f"Prefer {{{seg[1:]}}} over {seg} for OpenAPI compatibility."})
                continue

            rpc_match = _RPC_SUFFIX_RE.match(seg)
            base_seg = seg
            if rpc_match:
                base_seg = rpc_match.group(1)
                if not allow_rpc_suffix:
                    issues.append({"route": f"{method} {path}", "rule": "rpc_suffix_disallowed", "severity": "warning", "detail": f"Custom RPC suffix ':{rpc_match.group(2)}' is disallowed."})

            resource_count += 1
            style = _detect_casing(base_seg)
            if style != "flat":
                casings_seen.add(style)
                if casing_pref != "auto" and style != casing_pref:
                    issues.append({"route": f"{method} {path}", "rule": "casing_mismatch", "severity": "warning", "detail": f"Segment '{base_seg}' uses {style} instead of {casing_pref}."})

            if _looks_like_verb_leak(base_seg):
                issues.append({"route": f"{method} {path}", "rule": "verb_leak", "severity": "error", "detail": f"Avoid verb '{base_seg}' in resource path; express action with HTTP method or :action."})

            is_last_non_param = idx == len(segments) - 1
            next_is_param = idx + 1 < len(segments) and bool(_BRACE_PARAM_RE.match(segments[idx + 1]) or _COLON_PARAM_RE.match(segments[idx + 1]))
            if (is_last_non_param or next_is_param) and not _looks_plural(base_seg) and not _looks_like_verb_leak(base_seg) and base_seg.lower() not in _UNCOUNTABLE_OR_SPECIAL and not rpc_match:
                issues.append({"route": f"{method} {path}", "rule": "singular_resource", "severity": "warning", "detail": f"Collection segment '{base_seg}' looks singular; prefer plural nouns."})

        if resource_count == 0 and segments:
            issues.append({"route": f"{method} {path}", "rule": "param_only_path", "severity": "warning", "detail": "Path contains no resource noun segment."})

    if len(versions_seen) > 1:
        issues.append({"route": "*", "rule": "inconsistent_versions", "severity": "warning", "detail": f"Multiple version prefixes detected: {sorted(versions_seen)}."})
    if len(casings_seen) > 1:
        issues.append({"route": "*", "rule": "mixed_casing", "severity": "warning", "detail": f"Mixed segment casings detected: {sorted(casings_seen)}."})
    if len(param_styles) > 1:
        issues.append({"route": "*", "rule": "mixed_param_styles", "severity": "warning", "detail": f"Mixed parameter syntaxes detected: {sorted(param_styles)}."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - errors * 15 - warnings * 6)
    return {
        "total_routes": len(parsed_routes),
        "versions_detected": sorted(versions_seen),
        "casings_detected": sorted(casings_seen),
        "param_styles": sorted(param_styles),
        "error_count": errors,
        "warning_count": warnings,
        "naming_score": score,
        "issues": issues,
    }


def _check_error_envelope(envelope: dict[str, Any] | None) -> dict[str, Any]:
    if not envelope:
        return {"present": False, "style": "none", "issues": ["missing_error_envelope"]}
    keys = {str(k).lower() for k in envelope.keys()}
    if {"type", "title", "status"}.issubset(keys):
        missing = [k for k in ("detail", "instance") if k not in keys]
        return {"present": True, "style": "rfc9457_problem_details", "missing_optional": missing, "issues": []}
    if "error" in keys and isinstance(envelope.get("error"), dict):
        sub_keys = {str(k).lower() for k in envelope["error"].keys()}
        missing = [k for k in ("code", "message") if k not in sub_keys]
        issues = [f"error_envelope_missing:{k}" for k in missing]
        return {"present": True, "style": "nested_envelope", "missing_optional": ["request_id"] if "request_id" not in keys and "request_id" not in sub_keys else [], "issues": issues}
    if {"code", "message"}.issubset(keys):
        return {"present": True, "style": "flat_envelope", "missing_optional": ["request_id"] if "request_id" not in keys else [], "issues": []}
    return {"present": True, "style": "custom_nonstandard", "issues": ["nonstandard_error_envelope"]}


def validate_conventions(
    endpoints: list[Any],
    error_envelope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate status codes, pagination consistency, and error envelope conventions."""
    if not isinstance(endpoints, list) or not endpoints:
        raise ValueError("endpoints must be a non-empty list")
    parsed = [_parse_route(ep) for ep in endpoints]
    issues: list[dict[str, str]] = []
    pagination_styles_used: set[str] = set()

    for ep in parsed:
        method, path = ep["method"], ep["path"]
        label = f"{method} {path}"
        allowed = _EXPECTED_STATUS.get(method, set())
        if ep["returns_error_in_200"]:
            issues.append({"route": label, "rule": "error_in_200_ok", "severity": "error", "detail": "Do not wrap errors inside HTTP 200 responses; return 4xx/5xx status codes."})
        for code in ep["status_codes"]:
            if code in range(200, 300) and allowed and code not in allowed:
                issues.append({"route": label, "rule": "unexpected_success_status", "severity": "warning", "detail": f"Status {code} is unusual for {method}; typical: {sorted(allowed)}."})
            if method == "POST" and code == 200 and not path.split(":")[-1].isalpha():
                issues.append({"route": label, "rule": "post_prefers_201", "severity": "info", "detail": "Resource creation via POST should usually return 201 Created."})

        q_lower = {q.lower() for q in ep["query_params"]}
        for style, markers in _PAGINATION_STYLES.items():
            if q_lower & markers:
                pagination_styles_used.add(style)

    if len(pagination_styles_used) > 1:
        issues.append({"route": "*", "rule": "mixed_pagination_styles", "severity": "warning", "detail": f"Mixed pagination styles detected: {sorted(pagination_styles_used)}."})

    env_report = _check_error_envelope(error_envelope)
    for err_issue in env_report["issues"]:
        issues.append({"route": "*", "rule": err_issue, "severity": "warning", "detail": "Standardize error payloads using RFC 9457 Problem Details or structured code/message."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - errors * 20 - warnings * 8)
    return {
        "total_endpoints": len(parsed),
        "pagination_styles": sorted(pagination_styles_used),
        "error_envelope": env_report,
        "convention_score": score,
        "issues": issues,
    }


def _grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    return "D"


def score_maturity(
    routes: list[Any],
    uses_hateoas: bool = False,
    error_envelope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score Richardson Maturity Model (0-3) and overall API design quality."""
    lint = lint_paths(routes)
    conv = validate_conventions(routes, error_envelope=error_envelope)
    parsed = [_parse_route(r) for r in routes]

    methods_used = {r["method"] for r in parsed}
    verb_leaks = sum(1 for i in lint["issues"] if i["rule"] == "verb_leak")
    has_multiple_paths = len({r["path"] for r in parsed}) > 1
    has_rest_methods = len(methods_used & {"GET", "POST", "PUT", "PATCH", "DELETE"}) >= 2
    has_error_in_200 = any(i["rule"] == "error_in_200_ok" for i in conv["issues"])
    hateoas = uses_hateoas or any(r["has_links"] for r in parsed)

    if not has_multiple_paths and verb_leaks > 0:
        rmm_level = 0
        rmm_label = "Level 0 — Swamp of POX (RPC tunnel)"
    elif not has_rest_methods or verb_leaks > len(parsed) // 2 or has_error_in_200:
        rmm_level = 1
        rmm_label = "Level 1 — Resources"
    elif hateoas:
        rmm_level = 3
        rmm_label = "Level 3 — Hypermedia Controls (HATEOAS)"
    else:
        rmm_level = 2
        rmm_label = "Level 2 — HTTP Verbs & Status Codes"

    overall = round(lint["naming_score"] * 0.45 + conv["convention_score"] * 0.35 + (rmm_level / 3.0) * 100 * 0.20)
    recommendations: list[str] = []
    if verb_leaks:
        recommendations.append("Replace verb-based paths with plural nouns and standard HTTP methods.")
    if not lint["versions_detected"]:
        recommendations.append("Add a major version prefix such as /v1 to public endpoints.")
    if len(conv["pagination_styles"]) > 1:
        recommendations.append("Unify list pagination onto one convention (cursor or page/page_size).")
    if not conv["error_envelope"]["present"]:
        recommendations.append("Adopt RFC 9457 Problem Details or a consistent error envelope schema.")
    if rmm_level < 3:
        recommendations.append("Consider adding hypermedia links (_links) for discoverability on key resources.")

    return {
        "richardson_level": rmm_level,
        "richardson_label": rmm_label,
        "naming_score": lint["naming_score"],
        "convention_score": conv["convention_score"],
        "overall_score": overall,
        "grade": _grade(overall),
        "recommendations": recommendations,
    }


def _operation_id(method: str, path: str) -> str:
    _, segments = _split_version_and_segments(path)
    parts: list[str] = [method.lower()]
    for seg in segments:
        if _BRACE_PARAM_RE.match(seg):
            parts.append("by_" + _BRACE_PARAM_RE.match(seg).group(1))
        elif ":" in seg:
            base, act = seg.split(":", 1)
            parts.extend([base.replace("-", "_"), act.replace("-", "_")])
        else:
            parts.append(seg.replace("-", "_"))
    return "_".join(parts)


def generate_openapi(
    routes: list[Any],
    title: str = "Service API",
    version: str = "1.0.0",
    server_url: str = "https://api.example.com",
    error_style: str = "problem_details",
    pagination: str = "cursor",
) -> dict[str, Any]:
    """Generate an OpenAPI 3.1.0 skeleton from concise route specs."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")
    if error_style not in ("problem_details", "envelope"):
        raise ValueError("error_style must be 'problem_details' or 'envelope'")
    if pagination not in ("cursor", "page", "offset", "none"):
        raise ValueError("pagination must be cursor, page, offset, or none")

    error_ref = "#/components/schemas/ProblemDetails" if error_style == "problem_details" else "#/components/schemas/ErrorEnvelope"
    paths: dict[str, dict[str, Any]] = {}

    for entry in routes:
        rt = _parse_route(entry)
        method_lower = rt["method"].lower()
        path = rt["path"]
        _, segments = _split_version_and_segments(path)
        tag = segments[0].split(":", 1)[0] if segments else "default"
        if _BRACE_PARAM_RE.match(tag):
            tag = "default"

        params: list[dict[str, Any]] = []
        for match in re.finditer(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", path):
            params.append({
                "name": match.group(1),
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
            })

        is_collection_get = rt["method"] == "GET" and not path.rstrip("/").endswith("}")
        if is_collection_get and pagination == "cursor":
            params.extend([
                {"name": "cursor", "in": "query", "required": False, "schema": {"type": "string"}},
                {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}},
            ])
        elif is_collection_get and pagination == "page":
            params.extend([
                {"name": "page", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 1, "default": 1}},
                {"name": "page_size", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}},
            ])
        elif is_collection_get and pagination == "offset":
            params.extend([
                {"name": "offset", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 0, "default": 0}},
                {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}},
            ])

        ok_code = "201" if rt["method"] == "POST" and ":" not in path else ("204" if rt["method"] == "DELETE" else "200")
        ok_resp: dict[str, Any] = {"description": "No Content" if ok_code == "204" else "Successful response"}
        if ok_code != "204":
            ok_resp["content"] = {"application/json": {"schema": {"type": "object"}}}

        err_media = "application/problem+json" if error_style == "problem_details" else "application/json"
        responses: dict[str, Any] = {
            ok_code: ok_resp,
            "400": {"description": "Bad Request", "content": {err_media: {"schema": {"$ref": error_ref}}}},
            "401": {"description": "Unauthorized", "content": {err_media: {"schema": {"$ref": error_ref}}}},
            "404": {"description": "Not Found", "content": {err_media: {"schema": {"$ref": error_ref}}}},
            "500": {"description": "Internal Server Error", "content": {err_media: {"schema": {"$ref": error_ref}}}},
        }

        op: dict[str, Any] = {
            "operationId": _operation_id(rt["method"], path),
            "summary": rt["summary"] or f"{rt['method']} {path}",
            "tags": rt["tags"] or [tag],
            "responses": responses,
        }
        if params:
            op["parameters"] = params
        if rt["method"] in ("POST", "PUT", "PATCH"):
            op["requestBody"] = {
                "required": True,
                "content": {"application/json": {"schema": {"type": "object"}}},
            }
        paths.setdefault(path, {})[method_lower] = op

    schemas: dict[str, Any] = {
        "ProblemDetails": {
            "type": "object",
            "required": ["type", "title", "status"],
            "properties": {
                "type": {"type": "string", "format": "uri"},
                "title": {"type": "string"},
                "status": {"type": "integer"},
                "detail": {"type": "string"},
                "instance": {"type": "string"},
            },
        },
        "ErrorEnvelope": {
            "type": "object",
            "required": ["error"],
            "properties": {
                "request_id": {"type": "string"},
                "error": {
                    "type": "object",
                    "required": ["code", "message"],
                    "properties": {
                        "code": {"type": "string"},
                        "message": {"type": "string"},
                    },
                },
            },
        },
    }

    spec = {
        "openapi": "3.1.0",
        "info": {"title": title, "version": version},
        "servers": [{"url": server_url}],
        "paths": paths,
        "components": {"schemas": schemas},
    }
    return {
        "openapi_version": "3.1.0",
        "path_count": len(paths),
        "operation_count": sum(len(ops) for ops in paths.values()),
        "openapi": spec,
    }


def review_api_spec(
    routes: list[Any],
    title: str = "API Design Review",
    error_envelope: dict[str, Any] | None = None,
    uses_hateoas: bool = False,
    preferred_casing: str = "auto",
) -> dict[str, Any]:
    """Run full API review combining lint, conventions, maturity, and Markdown output."""
    lint = lint_paths(routes, preferred_casing=preferred_casing)
    conv = validate_conventions(routes, error_envelope=error_envelope)
    maturity = score_maturity(routes, uses_hateoas=uses_hateoas, error_envelope=error_envelope)

    lines = [
        f"# {title}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Routes Reviewed | {lint['total_routes']} |",
        f"| Overall Score | **{maturity['overall_score']}/100 (Grade {maturity['grade']})** |",
        f"| Richardson Maturity | {maturity['richardson_label']} |",
        f"| Naming Score | {lint['naming_score']}/100 |",
        f"| Convention Score | {conv['convention_score']}/100 |",
        "",
        "## Findings",
    ]
    all_issues = lint["issues"] + conv["issues"]
    if all_issues:
        for item in all_issues:
            lines.append(f"- **[{item['severity'].upper()}]** `{item['rule']}` on `{item['route']}` — {item['detail']}")
    else:
        lines.append("- No lint or convention issues found.")

    if maturity["recommendations"]:
        lines.extend(["", "## Recommendations"])
        for rec in maturity["recommendations"]:
            lines.append(f"- {rec}")

    return {
        "lint": lint,
        "conventions": conv,
        "maturity": maturity,
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "lint_paths":
            result = lint_paths(
                routes=payload["routes"],
                max_depth=int(payload.get("max_depth", 4)),
                require_version=bool(payload.get("require_version", True)),
                allow_rpc_suffix=bool(payload.get("allow_rpc_suffix", True)),
                preferred_casing=str(payload.get("preferred_casing", "auto")),
            )
        elif name == "validate_conventions":
            result = validate_conventions(
                endpoints=payload["endpoints"],
                error_envelope=payload.get("error_envelope"),
            )
        elif name == "score_maturity":
            result = score_maturity(
                routes=payload["routes"],
                uses_hateoas=bool(payload.get("uses_hateoas", False)),
                error_envelope=payload.get("error_envelope"),
            )
        elif name == "generate_openapi":
            result = generate_openapi(
                routes=payload["routes"],
                title=str(payload.get("title", "Service API")),
                version=str(payload.get("version", "1.0.0")),
                server_url=str(payload.get("server_url", "https://api.example.com")),
                error_style=str(payload.get("error_style", "problem_details")),
                pagination=str(payload.get("pagination", "cursor")),
            )
        elif name == "review_api_spec":
            result = review_api_spec(
                routes=payload["routes"],
                title=str(payload.get("title", "API Design Review")),
                error_envelope=payload.get("error_envelope"),
                uses_hateoas=bool(payload.get("uses_hateoas", False)),
                preferred_casing=str(payload.get("preferred_casing", "auto")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="REST/RPC API design reviewer and OpenAPI 3.1 generator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
