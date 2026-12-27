"""REST list-endpoint pagination, sorting, and filtering contract auditor."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-api-pagination-qa"

_VALID_MODES = frozenset({"cursor", "offset", "page", "none"})
_VALID_FILTER_TYPES = frozenset({"string", "integer", "number", "boolean", "date", "datetime", "enum", "uuid"})
_UNIQUE_TIE_BREAKERS = frozenset({"id", "uuid", "pk", "key", "seq"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_list_endpoints",
        "description": "Audit REST list-endpoint specs for pagination bounds, stable sorts, and filter typing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
                "max_allowed_limit": {"type": "integer"},
            },
            "required": ["endpoints"],
        },
    },
    {
        "name": "check_pagination_consistency",
        "description": "Check cross-endpoint pagination mode and parameter naming consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {"endpoints": {"type": "array", "items": {"type": "object"}}},
            "required": ["endpoints"],
        },
    },
    {
        "name": "recommend_cursor_contract",
        "description": "Generate a standardized cursor-pagination query and response JSON contract.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resource": {"type": "string"},
                "default_limit": {"type": "integer"},
                "max_limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_pagination_qa_markdown",
        "description": "Render a Markdown QA report combining endpoint findings and API-wide consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "endpoints": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["endpoints"],
        },
    },
]


def _normalize_endpoints(endpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(endpoints, list) or not endpoints:
        raise ValueError("endpoints must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, ep in enumerate(endpoints):
        if not isinstance(ep, dict):
            raise ValueError(f"endpoint at index {idx} must be a dict")
        path = str(ep.get("path") or f"/items-{idx + 1}").strip()
        pag = ep.get("pagination") or {}
        if not isinstance(pag, dict):
            pag = {}
        out.append(
            {
                "path": path,
                "pagination": pag,
                "sort": ep.get("sort") or {},
                "filters": ep.get("filters") or [],
                "response_fields": [str(f).strip() for f in (ep.get("response_fields") or []) if str(f).strip()],
            }
        )
    return out


def audit_list_endpoints(
    endpoints: list[dict[str, Any]],
    max_allowed_limit: int = 200,
) -> dict[str, Any]:
    """Validate individual list endpoints for pagination, sorting, and filter quality."""
    if max_allowed_limit <= 0:
        raise ValueError("max_allowed_limit must be positive")
    norm = _normalize_endpoints(endpoints)
    issues: list[dict[str, str]] = []

    for ep in norm:
        path = ep["path"]
        pag = ep["pagination"]
        mode = str(pag.get("mode") or "none").strip().lower()
        if mode not in _VALID_MODES:
            issues.append({"path": path, "severity": "error", "code": "invalid_mode", "message": f"Unsupported pagination mode '{mode}'"})
        elif mode == "none":
            issues.append({"path": path, "severity": "warning", "code": "unbounded_list", "message": "List endpoint defines no pagination"})
        else:
            default_lim = pag.get("default_limit")
            max_lim = pag.get("max_limit")
            if default_lim is None or int(default_lim) <= 0:
                issues.append({"path": path, "severity": "warning", "code": "missing_default_limit", "message": "Pagination missing positive default_limit"})
            if max_lim is None or int(max_lim) <= 0:
                issues.append({"path": path, "severity": "error", "code": "missing_max_limit", "message": "Pagination missing max_limit ceiling"})
            elif int(max_lim) > max_allowed_limit:
                issues.append({"path": path, "severity": "warning", "code": "excessive_max_limit", "message": f"max_limit {max_lim} exceeds recommended {max_allowed_limit}"})
            if default_lim is not None and max_lim is not None and int(default_lim) > int(max_lim):
                issues.append({"path": path, "severity": "error", "code": "default_gt_max", "message": f"default_limit ({default_lim}) > max_limit ({max_lim})"})
            rfields = set(ep["response_fields"])
            if mode == "cursor" and rfields and "next_cursor" not in rfields:
                issues.append({"path": path, "severity": "error", "code": "missing_next_cursor", "message": "Cursor endpoint response lacks 'next_cursor'"})
            if mode == "offset" and rfields and "total" not in rfields:
                issues.append({"path": path, "severity": "warning", "code": "missing_total", "message": "Offset endpoint response lacks 'total' count"})

        sort = ep["sort"] if isinstance(ep["sort"], dict) else {}
        sort_fields = [str(f).strip() for f in (sort.get("fields") or []) if str(f).strip()]
        tie_breaker = str(sort.get("tie_breaker") or "").strip().lower()
        if not sort_fields and not tie_breaker:
            issues.append({"path": path, "severity": "warning", "code": "missing_sort_spec", "message": "No default sort or tie_breaker specified"})
        elif tie_breaker and tie_breaker not in _UNIQUE_TIE_BREAKERS and not tie_breaker.endswith("_id"):
            issues.append({"path": path, "severity": "warning", "code": "weak_tie_breaker", "message": f"Sort tie_breaker '{tie_breaker}' may not be unique"})
        elif not tie_breaker:
            issues.append({"path": path, "severity": "warning", "code": "missing_tie_breaker", "message": "Sort spec missing unique tie_breaker (e.g. 'id')"})

        for flt in ep["filters"]:
            if not isinstance(flt, dict):
                continue
            fname = str(flt.get("name") or "unnamed").strip()
            ftype = str(flt.get("type") or "").strip().lower()
            if not ftype or ftype not in _VALID_FILTER_TYPES:
                issues.append({"path": path, "severity": "warning", "code": "invalid_filter_type", "message": f"Filter '{fname}' has missing/unrecognized type '{ftype}'"})
            if ftype == "enum" and not (flt.get("values") or []):
                issues.append({"path": path, "severity": "error", "code": "empty_enum_filter", "message": f"Enum filter '{fname}' missing allowed 'values'"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    penalty = errors * 15.0 + (len(issues) - errors) * 5.0
    score = round(max(0.0, 100.0 - penalty), 1)
    return {
        "valid": errors == 0,
        "endpoint_count": len(norm),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "score": score,
        "issues": issues,
    }


def check_pagination_consistency(endpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit consistency of pagination mode and query param names across endpoints."""
    norm = _normalize_endpoints(endpoints)
    modes: Counter[str] = Counter()
    limit_params: Counter[str] = Counter()
    for ep in norm:
        pag = ep["pagination"]
        mode = str(pag.get("mode") or "none").strip().lower()
        modes[mode] += 1
        lp = str(pag.get("limit_param") or "").strip()
        if lp:
            limit_params[lp] += 1

    warnings: list[str] = []
    paginated_modes = {m for m in modes if m != "none"}
    if len(paginated_modes) > 1:
        warnings.append(f"Mixed pagination modes across API: {', '.join(sorted(paginated_modes))}")
    if len(limit_params) > 1:
        warnings.append(f"Inconsistent limit parameter names: {', '.join(sorted(limit_params))}")
    consistent = len(paginated_modes) <= 1 and len(limit_params) <= 1
    return {
        "consistent": consistent,
        "endpoint_count": len(norm),
        "modes": dict(modes),
        "limit_params": dict(limit_params),
        "warnings": warnings,
    }


def recommend_cursor_contract(
    resource: str = "items",
    default_limit: int = 25,
    max_limit: int = 100,
) -> dict[str, Any]:
    """Return a recommended standard cursor-pagination contract."""
    if default_limit <= 0 or max_limit < default_limit:
        raise ValueError("Require 0 < default_limit <= max_limit")
    slug = str(resource).strip().lower() or "items"
    return {
        "resource": slug,
        "query_params": [
            {"name": "limit", "type": "integer", "default": default_limit, "minimum": 1, "maximum": max_limit},
            {"name": "cursor", "type": "string", "nullable": True},
            {"name": "sort", "type": "string", "default": "-created_at,id"},
        ],
        "response_shape": {
            "data": [f"<{slug}-item>"],
            "page_info": {
                "next_cursor": "<opaque-token-or-null>",
                "has_more": False,
                "limit": default_limit,
            },
        },
        "example_url": f"https://api.example.com/v1/{slug}?limit={default_limit}",
    }


def render_pagination_qa_markdown(
    endpoints: list[dict[str, Any]],
    title: str = "REST Pagination Contract QA",
) -> dict[str, Any]:
    """Format endpoint audit findings and consistency checks as Markdown."""
    audit = audit_list_endpoints(endpoints)
    cons = check_pagination_consistency(endpoints)
    lines = [
        f"# {title}",
        "",
        f"- **Score:** {audit['score']:.1f}/100 | **Valid:** {audit['valid']} | **Consistent:** {cons['consistent']} | **Endpoints:** {audit['endpoint_count']}",
    ]
    if cons["warnings"]:
        lines.extend(["", "## Consistency Warnings", ""])
        for w in cons["warnings"]:
            lines.append(f"- {w}")
    if audit["issues"]:
        lines.extend(["", "| Path | Severity | Code | Message |", "| --- | :---: | --- | --- |"])
        for iss in audit["issues"]:
            lines.append(f"| `{iss['path']}` | {iss['severity']} | `{iss['code']}` | {iss['message']} |")
    return {"score": audit["score"], "valid": audit["valid"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "audit_list_endpoints":
        return audit_list_endpoints(
            args.get("endpoints", []),
            max_allowed_limit=int(args.get("max_allowed_limit", 200)),
        )
    if name == "check_pagination_consistency":
        return check_pagination_consistency(args.get("endpoints", []))
    if name == "recommend_cursor_contract":
        return recommend_cursor_contract(
            resource=str(args.get("resource", "items")),
            default_limit=int(args.get("default_limit", 25)),
            max_limit=int(args.get("max_limit", 100)),
        )
    if name == "render_pagination_qa_markdown":
        return render_pagination_qa_markdown(
            args.get("endpoints", []),
            title=str(args.get("title", "REST Pagination Contract QA")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="REST pagination contract QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
