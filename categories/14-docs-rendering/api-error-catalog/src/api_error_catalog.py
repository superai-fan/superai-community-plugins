"""Structured API Error Code & Doc Generator (接口错误码规范与文档生成器).

Pure Python 3.12 standard-library plugin providing:
- RFC 9457 Problem Details error catalog validation and collision detection
- RFC 9457 JSON example payload synthesis with safe RFC 2606 URIs
- Bilingual EN/ZH troubleshooting Markdown documentation rendering
- Zero-CDN self-contained HTML error code reference portal rendering
"""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-error-catalog"

_DEFAULT_TYPE_BASE = "https://api.example.com/errors"
_VALID_STATUS_RANGE = range(400, 600)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_error_catalog",
        "description": "Validate an API error catalog for RFC 9457 fields, statuses, and code collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "errors": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["errors"],
        },
    },
    {
        "name": "build_problem_details",
        "description": "Generate an RFC 9457 application/problem+json sample payload for an error entry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "error": {"type": "object"},
                "instance": {"type": "string", "default": "/v1/resources/demo"},
                "detail": {"type": "string", "default": ""},
                "type_base_url": {"type": "string", "default": _DEFAULT_TYPE_BASE},
            },
            "required": ["error"],
        },
    },
    {
        "name": "render_catalog_markdown",
        "description": "Render bilingual EN/ZH API error troubleshooting tables as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "errors": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "API Error Code Catalog"},
                "type_base_url": {"type": "string", "default": _DEFAULT_TYPE_BASE},
            },
            "required": ["errors"],
        },
    },
    {
        "name": "render_catalog_html",
        "description": "Render a zero-CDN self-contained HTML error code reference page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "errors": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "API Error Code Catalog"},
                "type_base_url": {"type": "string", "default": _DEFAULT_TYPE_BASE},
            },
            "required": ["errors"],
        },
    },
]


def _slug(code: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", code.strip().lower()).strip("-") or "error"


def _status_bucket(status: int) -> str:
    if 400 <= status < 500:
        return "4xx Client Errors"
    if 500 <= status < 600:
        return "5xx Server Errors"
    return "Other"


def validate_error_catalog(errors: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate RFC 9457 error catalog entries and detect code/status collisions."""
    if not isinstance(errors, list) or not errors:
        raise ValueError("errors must be a non-empty list")

    issues: list[dict[str, str]] = []
    seen_codes: set[str] = set()
    seen_numeric: set[str] = set()
    seen_titles_per_status: dict[tuple[int, str], str] = {}
    status_counts: Counter[int] = Counter()
    retryable_count = 0

    for idx, entry in enumerate(errors, start=1):
        code = str(entry.get("code", "")).strip()
        if not code:
            issues.append({"severity": "error", "code": "MISSING_CODE", "message": f"Entry #{idx} is missing 'code'."})
            continue
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{2,63}", code):
            issues.append({"severity": "warning", "code": "CODE_STYLE", "message": f"Error code '{code}' should use UPPER_SNAKE_CASE."})
        ck = code.upper()
        if ck in seen_codes:
            issues.append({"severity": "error", "code": "DUPLICATE_CODE", "message": f"Duplicate error code '{code}'."})
        seen_codes.add(ck)

        num_code = entry.get("numeric_code")
        if num_code is not None and str(num_code).strip():
            nk = str(num_code).strip()
            if nk in seen_numeric:
                issues.append({"severity": "error", "code": "DUPLICATE_NUMERIC_CODE", "message": f"Duplicate numeric_code '{nk}' on '{code}'."})
            seen_numeric.add(nk)

        raw_status = entry.get("http_status")
        if not isinstance(raw_status, int) or raw_status not in _VALID_STATUS_RANGE:
            issues.append({"severity": "error", "code": "INVALID_HTTP_STATUS", "message": f"Code '{code}' has invalid HTTP error status '{raw_status}' (expected 400-599)."})
        else:
            status_counts[raw_status] += 1

        title_en = str(entry.get("title_en") or entry.get("title") or "").strip()
        title_zh = str(entry.get("title_zh", "")).strip()
        if not title_en:
            issues.append({"severity": "error", "code": "MISSING_TITLE_EN", "message": f"Code '{code}' is missing 'title_en'."})
        if not title_zh:
            issues.append({"severity": "warning", "code": "MISSING_TITLE_ZH", "message": f"Code '{code}' is missing 'title_zh'."})

        if isinstance(raw_status, int) and title_en:
            tkey = (raw_status, title_en.lower())
            if tkey in seen_titles_per_status and seen_titles_per_status[tkey] != ck:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "TITLE_COLLISION",
                        "message": f"Codes '{seen_titles_per_status[tkey]}' and '{ck}' share status {raw_status} and title '{title_en}'.",
                    }
                )
            seen_titles_per_status[tkey] = ck

        if not str(entry.get("remediation_en") or entry.get("remediation") or "").strip():
            issues.append({"severity": "info", "code": "MISSING_REMEDIATION", "message": f"Code '{code}' lacks remediation guidance."})

        retryable = entry.get("retryable")
        if retryable is True:
            retryable_count += 1
        if isinstance(raw_status, int) and raw_status in (400, 401, 403, 404, 422) and retryable is True:
            issues.append({"severity": "warning", "code": "SUSPECT_RETRYABLE", "message": f"Client error '{code}' ({raw_status}) is marked retryable=true."})

    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "entry_count": len(errors),
        "retryable_count": retryable_count,
        "status_counts": {str(k): v for k, v in sorted(status_counts.items())},
        "error_count": sum(1 for i in issues if i["severity"] == "error"),
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "issues": issues,
    }


def build_problem_details(
    error: dict[str, Any],
    instance: str = "/v1/resources/demo",
    detail: str = "",
    type_base_url: str = _DEFAULT_TYPE_BASE,
) -> dict[str, Any]:
    """Synthesize an RFC 9457 Problem Details JSON response object."""
    if not isinstance(error, dict):
        raise ValueError("error must be a dict")
    code = str(error.get("code", "INTERNAL_ERROR")).strip()
    status = int(error.get("http_status", 500))
    title = str(error.get("title_en") or error.get("title") or code).strip()
    base = type_base_url.rstrip("/") if type_base_url.startswith(("https://", "http://")) else _DEFAULT_TYPE_BASE
    type_uri = str(error.get("type_uri") or f"{base}/{_slug(code)}")
    eff_detail = detail or str(error.get("description_en") or error.get("remediation_en") or title)

    payload: dict[str, Any] = {
        "type": type_uri,
        "title": title,
        "status": status,
        "detail": eff_detail,
        "instance": instance,
        "code": code,
        "retryable": bool(error.get("retryable", False)),
    }
    if error.get("numeric_code") is not None:
        payload["numeric_code"] = error["numeric_code"]
    return {
        "content_type": "application/problem+json",
        "http_status": status,
        "problem": payload,
    }


def render_catalog_markdown(
    errors: list[dict[str, Any]],
    title: str = "API Error Code Catalog",
    type_base_url: str = _DEFAULT_TYPE_BASE,
) -> dict[str, Any]:
    """Render bilingual EN/ZH troubleshooting documentation tables as Markdown."""
    validation = validate_error_catalog(errors)
    buckets: dict[str, list[dict[str, Any]]] = {"4xx Client Errors": [], "5xx Server Errors": [], "Other": []}
    for entry in sorted(errors, key=lambda e: (int(e.get("http_status", 999)), str(e.get("code", "")))):
        st = int(entry.get("http_status", 0)) if isinstance(entry.get("http_status"), int) else 0
        buckets[_status_bucket(st)].append(entry)

    lines = [
        f"# {title}",
        "",
        f"Total codes: **{validation['entry_count']}** | Retryable: **{validation['retryable_count']}** | Validation: **{'PASS' if validation['valid'] else 'ISSUES'}**",
        "",
    ]
    base = type_base_url.rstrip("/") if type_base_url.startswith(("https://", "http://")) else _DEFAULT_TYPE_BASE

    for bname, items in buckets.items():
        if not items:
            continue
        lines.extend([
            f"## {bname}",
            "",
            "| Code | HTTP | Retryable | Title (EN / ZH) | Remediation (EN / ZH) | Type URI |",
            "| --- | --- | --- | --- | --- | --- |",
        ])
        for e in items:
            code = str(e.get("code", ""))
            st = str(e.get("http_status", "-"))
            rt = "Yes" if e.get("retryable") else "No"
            ten = str(e.get("title_en") or e.get("title") or "-").replace("|", "/")
            tzh = str(e.get("title_zh") or "-").replace("|", "/")
            ren = str(e.get("remediation_en") or e.get("remediation") or "-").replace("|", "/")
            rzh = str(e.get("remediation_zh") or "-").replace("|", "/")
            turi = str(e.get("type_uri") or f"{base}/{_slug(code)}")
            lines.append(f"| `{code}` | `{st}` | {rt} | {ten} / {tzh} | {ren} / {rzh} | `{turi}` |")
        lines.append("")

    return {"valid": validation["valid"], "entry_count": validation["entry_count"], "markdown": "\n".join(lines).strip()}


def render_catalog_html(
    errors: list[dict[str, Any]],
    title: str = "API Error Code Catalog",
    type_base_url: str = _DEFAULT_TYPE_BASE,
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML error code reference page."""
    validation = validate_error_catalog(errors)
    safe_title = html.escape(title)
    base = type_base_url.rstrip("/") if type_base_url.startswith(("https://", "http://")) else _DEFAULT_TYPE_BASE

    rows: list[str] = []
    for e in sorted(errors, key=lambda x: (int(x.get("http_status", 999)), str(x.get("code", "")))):
        code = str(e.get("code", ""))
        st = int(e.get("http_status", 0)) if isinstance(e.get("http_status"), int) else 0
        st_cls = "s5" if st >= 500 else "s4"
        rt = "RETRYABLE" if e.get("retryable") else "FINAL"
        rt_cls = "rt-yes" if e.get("retryable") else "rt-no"
        turi = str(e.get("type_uri") or f"{base}/{_slug(code)}")
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(code)}</code></td>"
            f'<td><span class="badge {st_cls}">{st}</span></td>'
            f'<td><span class="badge {rt_cls}">{rt}</span></td>'
            f"<td><strong>{html.escape(str(e.get('title_en') or e.get('title') or '-'))}</strong><div class=\"sub\">{html.escape(str(e.get('title_zh') or ''))}</div></td>"
            f"<td>{html.escape(str(e.get('remediation_en') or e.get('remediation') or '-'))}<div class=\"sub\">{html.escape(str(e.get('remediation_zh') or ''))}</div></td>"
            f"<td class=\"uri\"><code>{html.escape(turi)}</code></td>"
            "</tr>"
        )

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    h1 { margin: 0 0 8px 0; font-size: 1.6rem; color: #0f172a; }
    .meta { color: #475569; margin-bottom: 18px; font-size: 0.92rem; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.9rem; }
    th, td { border: 1px solid #cbd5e1; padding: 9px 11px; text-align: left; vertical-align: top; }
    th { background: #163a5f; color: #ffffff; }
    .sub { color: #64748b; font-size: 0.84rem; margin-top: 2px; }
    .badge { display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 0.74rem; font-weight: 700; color: #ffffff; }
    .s4 { background: #b45309; }
    .s5 { background: #b91c1c; }
    .rt-yes { background: #0f766e; }
    .rt-no { background: #64748b; }
    .uri code { font-size: 0.78rem; color: #334155; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><h1>{safe_title}</h1>"
        f'<div class="meta">Entries: {validation["entry_count"]} &middot; Retryable: {validation["retryable_count"]} &middot; RFC 9457 Problem Details</div>'
        "<table><thead><tr><th>Code</th><th>HTTP</th><th>Retry</th><th>Title (EN / ZH)</th><th>Remediation (EN / ZH)</th><th>Type URI</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></body></html>"
    )
    return {"valid": validation["valid"], "entry_count": validation["entry_count"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "validate_error_catalog":
        return validate_error_catalog(errors=args.get("errors", []))
    if name == "build_problem_details":
        return build_problem_details(
            error=args.get("error", {}),
            instance=args.get("instance", "/v1/resources/demo"),
            detail=args.get("detail", ""),
            type_base_url=args.get("type_base_url", _DEFAULT_TYPE_BASE),
        )
    if name == "render_catalog_markdown":
        return render_catalog_markdown(
            errors=args.get("errors", []),
            title=args.get("title", "API Error Code Catalog"),
            type_base_url=args.get("type_base_url", _DEFAULT_TYPE_BASE),
        )
    if name == "render_catalog_html":
        return render_catalog_html(
            errors=args.get("errors", []),
            title=args.get("title", "API Error Code Catalog"),
            type_base_url=args.get("type_base_url", _DEFAULT_TYPE_BASE),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Structured API Error Code & Doc Generator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
