"""OpenAPI HTTP status vs error-code coverage matrix and envelope auditor."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-api-error-matrix"

_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")
_RETRYABLE_STATUSES = frozenset({"408", "425", "429", "500", "502", "503", "504"})
_DEFAULT_EXPECTED_ERRORS = ("400", "401", "429", "500")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_error_coverage",
        "description": "Audit OpenAPI operations for 4xx/5xx response documentation and envelope consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "required_statuses": {"type": "array", "items": {"type": "string"}},
                "required_envelope_fields": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "build_status_matrix",
        "description": "Build an operation-by-HTTP-status coverage matrix from an OpenAPI spec.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "classify_retryability",
        "description": "Classify documented HTTP error statuses into retryable vs non-retryable policies.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "render_error_matrix_markdown",
        "description": "Render a Markdown HTTP status coverage matrix and error-envelope audit report.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}, "title": {"type": "string"}},
            "required": ["spec"],
        },
    },
]


def _resolve_ref(spec: dict[str, Any], schema: dict[str, Any], depth: int = 0) -> dict[str, Any]:
    if not isinstance(schema, dict) or depth > 8:
        return {}
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/"):
        node: Any = spec
        for part in ref[2:].split("/"):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return {}
        if isinstance(node, dict):
            return _resolve_ref(spec, node, depth + 1)
    return schema


def _iter_ops(spec: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    ops: list[dict[str, Any]] = []
    for route, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method in _METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            responses = op.get("responses") or {}
            ops.append(
                {
                    "id": f"{method.upper()} {route}",
                    "method": method.upper(),
                    "path": str(route),
                    "responses": responses if isinstance(responses, dict) else {},
                    "secured": bool(op.get("security", spec.get("security"))),
                }
            )
    return ops


def _extract_error_schema_fields(spec: dict[str, Any], resp: dict[str, Any]) -> set[str]:
    if not isinstance(resp, dict):
        return set()
    content = resp.get("content") or {}
    for mtype, media in content.items():
        if "json" in str(mtype).lower() and isinstance(media, dict):
            schema = _resolve_ref(spec, media.get("schema") or {})
            props = schema.get("properties") or {}
            if isinstance(props, dict):
                return {str(k) for k in props.keys()}
    return set()


def audit_error_coverage(
    spec: dict[str, Any],
    required_statuses: list[str] | None = None,
    required_envelope_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Check each endpoint for required error statuses and consistent error envelopes."""
    ops = _iter_ops(spec)
    expected = [str(s).strip() for s in (required_statuses or _DEFAULT_EXPECTED_ERRORS)]
    env_fields = [str(f).strip() for f in (required_envelope_fields or ("code", "message"))]
    issues: list[dict[str, str]] = []
    covered_slots = 0
    total_slots = 0

    for op in ops:
        codes = {str(c).strip() for c in op["responses"].keys()}
        for req_code in expected:
            if req_code == "401" and not op["secured"]:
                continue
            total_slots += 1
            if req_code in codes:
                covered_slots += 1
            else:
                sev = "error" if req_code in ("500", "401") else "warning"
                issues.append(
                    {
                        "operation": op["id"],
                        "severity": sev,
                        "code": "missing_error_status",
                        "message": f"Missing documented HTTP {req_code} response",
                    }
                )
        for code, resp in op["responses"].items():
            cstr = str(code).strip()
            if not (cstr.startswith(("4", "5")) or cstr == "default"):
                continue
            fields = _extract_error_schema_fields(spec, resp)
            if not fields:
                issues.append(
                    {
                        "operation": op["id"],
                        "severity": "warning",
                        "code": "missing_error_schema",
                        "message": f"HTTP {cstr} response lacks JSON error schema properties",
                    }
                )
                continue
            missing_env = [f for f in env_fields if f not in fields]
            if missing_env:
                issues.append(
                    {
                        "operation": op["id"],
                        "severity": "warning",
                        "code": "incomplete_envelope",
                        "message": f"HTTP {cstr} missing envelope fields: {', '.join(missing_env)}",
                    }
                )

    cov_pct = round((covered_slots / total_slots) * 100.0, 1) if total_slots else 100.0
    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "operation_count": len(ops),
        "coverage_pct": cov_pct,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def build_status_matrix(spec: dict[str, Any]) -> dict[str, Any]:
    """Construct an operation-by-HTTP-status presence matrix."""
    ops = _iter_ops(spec)
    all_codes = sorted({str(c).strip() for op in ops for c in op["responses"].keys()})
    matrix: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for op in ops:
        codes = {str(c).strip() for c in op["responses"].keys()}
        row = {code: (code in codes) for code in all_codes}
        for c in codes:
            counts[c] += 1
        matrix.append({"operation": op["id"], "statuses": row})
    return {
        "operation_count": len(ops),
        "status_codes": all_codes,
        "status_counts": dict(counts),
        "matrix": matrix,
    }


def classify_retryability(spec: dict[str, Any]) -> dict[str, Any]:
    """Classify documented 4xx/5xx error statuses by retry policy."""
    ops = _iter_ops(spec)
    documented_err_codes = sorted(
        {str(c).strip() for op in ops for c in op["responses"].keys() if str(c).strip().startswith(("4", "5"))}
    )
    entries: list[dict[str, Any]] = []
    for code in documented_err_codes:
        retryable = code in _RETRYABLE_STATUSES
        policy = "exponential_backoff" if code in ("429", "502", "503", "504") else ("single_retry" if retryable else "do_not_retry")
        entries.append({"status": code, "retryable": retryable, "policy": policy})
    return {
        "error_status_count": len(entries),
        "retryable_count": sum(1 for e in entries if e["retryable"]),
        "classifications": entries,
    }


def render_error_matrix_markdown(spec: dict[str, Any], title: str = "HTTP Error Coverage Matrix") -> dict[str, Any]:
    """Render a Markdown status matrix and coverage audit summary."""
    mat = build_status_matrix(spec)
    audit = audit_error_coverage(spec)
    codes = mat["status_codes"]
    lines = [
        f"# {title}",
        "",
        f"- **Operations:** {mat['operation_count']} | **Coverage:** {audit['coverage_pct']:.1f}% | **Errors:** {audit['error_count']} | **Warnings:** {audit['warning_count']}",
    ]
    if codes:
        lines.extend(["", "| Operation | " + " | ".join(codes) + " |", "| --- | " + " | ".join(":---:" for _ in codes) + " |"])
        for row in mat["matrix"]:
            marks = ["YES" if row["statuses"][c] else "-" for c in codes]
            lines.append(f"| `{row['operation']}` | " + " | ".join(marks) + " |")
    if audit["issues"]:
        lines.extend(["", "## Audit Findings", ""])
        for iss in audit["issues"]:
            lines.append(f"- `{iss['operation']}` [{iss['severity']}/{iss['code']}]: {iss['message']}")
    return {
        "coverage_pct": audit["coverage_pct"],
        "valid": audit["valid"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "audit_error_coverage":
        return audit_error_coverage(
            args.get("spec"),
            required_statuses=args.get("required_statuses"),
            required_envelope_fields=args.get("required_envelope_fields"),
        )
    if name == "build_status_matrix":
        return build_status_matrix(args.get("spec"))
    if name == "classify_retryability":
        return classify_retryability(args.get("spec"))
    if name == "render_error_matrix_markdown":
        return render_error_matrix_markdown(args.get("spec"), title=str(args.get("title", "HTTP Error Coverage Matrix")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HTTP status vs error-code matrix CLI")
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
