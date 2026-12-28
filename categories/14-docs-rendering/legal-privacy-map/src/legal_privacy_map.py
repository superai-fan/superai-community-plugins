"""Data Flow & Privacy Notice Checklist Kit (数据流向与隐私声明合规核对套件).

Pure Python 3.12 standard-library plugin providing:
- Declarative data-collection inventory auditing (purpose, legal basis, retention, deletion, encryption)
- Data-flow grouping by category, legal basis, and retention tier
- Bilingual EN/ZH privacy notice summary rendering in Markdown
- Zero-CDN self-contained HTML privacy summary rendering
"""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-legal-privacy-map"

_VALID_BASES = {"consent", "contract", "legal_obligation", "legitimate_interest", "public_task", "vital_interest"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_privacy_inventory",
        "description": "Audit a data-collection inventory for purpose, legal basis, retention, encryption, and deletion paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "max_retention_days": {"type": "integer", "default": 730},
            },
            "required": ["items"],
        },
    },
    {
        "name": "summarize_data_flows",
        "description": "Summarize inventory counts by category, legal basis, retention tier, and encryption.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_privacy_notice_markdown",
        "description": "Render a bilingual EN/ZH privacy summary table as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "app_name": {"type": "string", "default": "Application"},
                "contact_email": {"type": "string", "default": "privacy@example.com"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_privacy_notice_html",
        "description": "Render a zero-CDN self-contained HTML privacy notice summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "app_name": {"type": "string", "default": "Application"},
                "contact_email": {"type": "string", "default": "privacy@example.com"},
            },
            "required": ["items"],
        },
    },
]


def _retention_tier(days: int | None) -> str:
    if days is None:
        return "unspecified"
    if days <= 30:
        return "short (<=30d)"
    if days <= 365:
        return "medium (31-365d)"
    if days <= 730:
        return "long (1-2y)"
    return "extended (>2y)"


def audit_privacy_inventory(
    items: list[dict[str, Any]],
    max_retention_days: int = 730,
) -> dict[str, Any]:
    """Audit data-collection entries for privacy notice completeness and risk gaps."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")

    findings: list[dict[str, str]] = []
    seen_types: set[str] = set()
    encrypted_count = 0
    sensitive_count = 0

    for idx, item in enumerate(items, start=1):
        dtype = str(item.get("data_type", "")).strip() or f"Item-{idx}"
        dk = dtype.lower()
        if dk in seen_types:
            findings.append({"item": dtype, "severity": "warning", "code": "DUPLICATE_ITEM", "message": f"Duplicate data_type '{dtype}'."})
        seen_types.add(dk)

        purpose = str(item.get("purpose", "")).strip()
        if not purpose:
            findings.append({"item": dtype, "severity": "error", "code": "MISSING_PURPOSE", "message": f"'{dtype}' is missing collection purpose."})

        basis = str(item.get("legal_basis", "")).strip().lower()
        if not basis:
            findings.append({"item": dtype, "severity": "error", "code": "MISSING_LEGAL_BASIS", "message": f"'{dtype}' is missing legal_basis."})
        elif basis not in _VALID_BASES:
            findings.append({"item": dtype, "severity": "warning", "code": "UNKNOWN_LEGAL_BASIS", "message": f"'{dtype}' uses unrecognized legal_basis '{basis}'."})

        ret_raw = item.get("retention_days")
        if ret_raw is None:
            findings.append({"item": dtype, "severity": "error", "code": "MISSING_RETENTION", "message": f"'{dtype}' lacks explicit retention_days."})
        else:
            ret_days = int(ret_raw)
            if ret_days < 0:
                findings.append({"item": dtype, "severity": "error", "code": "INVALID_RETENTION", "message": f"'{dtype}' has negative retention_days."})
            elif ret_days > max_retention_days and basis != "legal_obligation":
                findings.append({"item": dtype, "severity": "warning", "code": "EXCESSIVE_RETENTION", "message": f"'{dtype}' retention ({ret_days}d) exceeds {max_retention_days}d limit."})

        del_path = str(item.get("deletion_path", "")).strip()
        if not del_path:
            findings.append({"item": dtype, "severity": "warning", "code": "MISSING_DELETION_PATH", "message": f"'{dtype}' lacks user deletion_path."})

        sensitive = bool(item.get("sensitive", False))
        if sensitive:
            sensitive_count += 1

        encrypted = bool(item.get("encrypted", False))
        if encrypted:
            encrypted_count += 1
        elif sensitive:
            findings.append({"item": dtype, "severity": "error", "code": "UNENCRYPTED_SENSITIVE", "message": f"Sensitive item '{dtype}' is not marked encrypted."})

        if item.get("third_party_shared") and not str(item.get("recipient", "")).strip():
            findings.append({"item": dtype, "severity": "warning", "code": "MISSING_RECIPIENT", "message": f"Shared item '{dtype}' lacks disclosed recipient."})

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    score = max(0, 100 - errors * 15 - warnings * 6)
    return {
        "compliant": errors == 0,
        "score": score,
        "item_count": len(items),
        "sensitive_count": sensitive_count,
        "encrypted_pct": round((encrypted_count / len(items)) * 100.0, 1),
        "error_count": errors,
        "warning_count": warnings,
        "findings": findings,
    }


def summarize_data_flows(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize data-collection inventory by category, basis, and retention tier."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")

    by_category: Counter[str] = Counter()
    by_basis: Counter[str] = Counter()
    by_retention: Counter[str] = Counter()
    shared_count = 0
    encrypted_count = 0

    for item in items:
        by_category[str(item.get("category", "general")).strip()] += 1
        by_basis[str(item.get("legal_basis", "unspecified")).strip().lower()] += 1
        ret = int(item["retention_days"]) if item.get("retention_days") is not None else None
        by_retention[_retention_tier(ret)] += 1
        if item.get("third_party_shared"):
            shared_count += 1
        if item.get("encrypted"):
            encrypted_count += 1

    return {
        "item_count": len(items),
        "third_party_shared_count": shared_count,
        "encrypted_count": encrypted_count,
        "by_category": dict(by_category),
        "by_legal_basis": dict(by_basis),
        "by_retention_tier": dict(by_retention),
    }


def render_privacy_notice_markdown(
    items: list[dict[str, Any]],
    app_name: str = "Application",
    contact_email: str = "privacy@example.com",
) -> dict[str, Any]:
    """Render a bilingual EN/ZH privacy summary table as Markdown."""
    audit = audit_privacy_inventory(items)
    lines = [
        f"# Privacy Data Summary / 隐私数据说明 — {app_name}",
        "",
        f"- **Compliance Score / 合规评分:** `{audit['score']}/100` | **Encrypted / 加密覆盖率:** `{audit['encrypted_pct']}%`",
        f"- **Privacy Contact / 隐私联系:** `{contact_email}`",
        "",
        "| Data Type / 数据项 | Purpose / 目的 | Legal Basis / 依据 | Retention / 留存 | Third-Party / 共享 | Deletion Path / 删除方式 | Encrypted |",
        "| --- | --- | --- | ---: | --- | --- | --- |",
    ]
    for it in items:
        ret = f"{it['retention_days']}d" if it.get("retention_days") is not None else "TBD"
        shared = str(it.get("recipient") or "Yes") if it.get("third_party_shared") else "No"
        enc = "Yes" if it.get("encrypted") else "No"
        lines.append(
            f"| **{it.get('data_type', '-')}** | {str(it.get('purpose', '-')).replace('|', '/')} | "
            f"`{it.get('legal_basis', '-')}` | {ret} | {shared} | {str(it.get('deletion_path', '-')).replace('|', '/')} | `{enc}` |"
        )
    return {"score": audit["score"], "compliant": audit["compliant"], "markdown": "\n".join(lines)}


def render_privacy_notice_html(
    items: list[dict[str, Any]],
    app_name: str = "Application",
    contact_email: str = "privacy@example.com",
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML privacy notice summary table."""
    audit = audit_privacy_inventory(items)
    title = f"Privacy Summary — {app_name}"
    safe_title = html.escape(title)
    rows_html: list[str] = []
    for it in items:
        ret = f"{it['retention_days']}d" if it.get("retention_days") is not None else "TBD"
        shared = html.escape(str(it.get("recipient") or "Yes")) if it.get("third_party_shared") else "No"
        enc_cls = "ok" if it.get("encrypted") else "warn"
        enc_txt = "YES" if it.get("encrypted") else "NO"
        rows_html.append(
            "<tr>"
            f"<td><strong>{html.escape(str(it.get('data_type', '-')))}</strong></td>"
            f"<td>{html.escape(str(it.get('purpose', '-')))}</td>"
            f"<td><code>{html.escape(str(it.get('legal_basis', '-')))}</code></td>"
            f'<td class="num">{html.escape(ret)}</td>'
            f"<td>{shared}</td>"
            f"<td>{html.escape(str(it.get('deletion_path', '-')))}</td>"
            f'<td><span class="badge {enc_cls}">{enc_txt}</span></td>'
            "</tr>"
        )

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 1020px; margin: 0 auto; }
    h1 { margin: 0 0 8px 0; font-size: 1.55rem; color: #163a5f; }
    .meta { color: #475569; font-size: 0.9rem; margin-bottom: 16px; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.88rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }
    th { background: #163a5f; color: #ffffff; }
    .num { text-align: right; }
    .badge { display: inline-block; padding: 2px 6px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; color: #ffffff; }
    .badge.ok { background: #15803d; }
    .badge.warn { background: #b45309; }
    @media print { body { background: #ffffff; padding: 0; } }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        f'<div class="meta">Compliance Score: <strong>{audit["score"]}/100</strong> &middot; Encrypted: <strong>{audit["encrypted_pct"]}%</strong> &middot; Contact: <code>{html.escape(contact_email)}</code></div>'
        "<table><thead><tr><th>Data Type</th><th>Purpose</th><th>Legal Basis</th><th class=\"num\">Retention</th><th>Third-Party</th><th>Deletion Path</th><th>Encrypted</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></div></body></html>"
    )
    return {"score": audit["score"], "compliant": audit["compliant"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "audit_privacy_inventory":
        return audit_privacy_inventory(items=args.get("items", []), max_retention_days=int(args.get("max_retention_days", 730)))
    if name == "summarize_data_flows":
        return summarize_data_flows(items=args.get("items", []))
    if name == "render_privacy_notice_markdown":
        return render_privacy_notice_markdown(
            items=args.get("items", []),
            app_name=args.get("app_name", "Application"),
            contact_email=args.get("contact_email", "privacy@example.com"),
        )
    if name == "render_privacy_notice_html":
        return render_privacy_notice_html(
            items=args.get("items", []),
            app_name=args.get("app_name", "Application"),
            contact_email=args.get("contact_email", "privacy@example.com"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Data Flow & Privacy Notice Checklist Kit CLI")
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
