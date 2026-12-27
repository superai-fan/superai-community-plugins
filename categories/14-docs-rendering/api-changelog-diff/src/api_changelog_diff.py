"""REST Endpoint & Response Diff Doc Builder (REST 接口响应差异与迁移指南生成器).

Pure Python 3.12 standard-library plugin providing:
- REST endpoint and response-field contract diffing
- Breaking vs additive classification and SemVer bump recommendation
- Bilingual EN/ZH customer migration guide rendering in Markdown
- Zero-CDN self-contained HTML migration guide rendering
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-api-changelog-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_api_catalogs",
        "description": "Compare two REST endpoint contract catalogs for breaking and additive changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_endpoints": {"type": "array", "items": {"type": "object"}},
                "new_endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["old_endpoints", "new_endpoints"],
        },
    },
    {
        "name": "classify_semver_bump",
        "description": "Recommend a major, minor, or patch SemVer bump from API catalog diffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_endpoints": {"type": "array", "items": {"type": "object"}},
                "new_endpoints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["old_endpoints", "new_endpoints"],
        },
    },
    {
        "name": "render_migration_guide_markdown",
        "description": "Render a bilingual customer migration guide as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_endpoints": {"type": "array", "items": {"type": "object"}},
                "new_endpoints": {"type": "array", "items": {"type": "object"}},
                "from_version": {"type": "string", "default": "1.0.0"},
                "to_version": {"type": "string", "default": "2.0.0"},
            },
            "required": ["old_endpoints", "new_endpoints"],
        },
    },
    {
        "name": "render_migration_guide_html",
        "description": "Render a zero-CDN self-contained HTML migration guide page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_endpoints": {"type": "array", "items": {"type": "object"}},
                "new_endpoints": {"type": "array", "items": {"type": "object"}},
                "from_version": {"type": "string", "default": "1.0.0"},
                "to_version": {"type": "string", "default": "2.0.0"},
            },
            "required": ["old_endpoints", "new_endpoints"],
        },
    },
]


def _ep_key(ep: dict[str, Any]) -> str:
    method = str(ep.get("method", "GET")).strip().upper()
    path = str(ep.get("path", "/")).strip()
    return f"{method} {path}"


def diff_api_catalogs(
    old_endpoints: list[dict[str, Any]],
    new_endpoints: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare baseline and target REST endpoint catalogs for breaking/additive changes."""
    if not isinstance(old_endpoints, list) or not isinstance(new_endpoints, list):
        raise ValueError("old_endpoints and new_endpoints must be lists")

    old_map = {_ep_key(ep): ep for ep in old_endpoints}
    new_map = {_ep_key(ep): ep for ep in new_endpoints}
    breaking: list[dict[str, str]] = []
    additive: list[dict[str, str]] = []
    deprecations: list[dict[str, str]] = []

    for key in sorted(old_map):
        if key not in new_map:
            breaking.append({"endpoint": key, "code": "ENDPOINT_REMOVED", "detail": "Endpoint was removed.", "action": "Switch callers to its replacement or remove integration."})
            continue
        o_ep = old_map[key]
        n_ep = new_map[key]

        if not o_ep.get("deprecated") and n_ep.get("deprecated"):
            deprecations.append({"endpoint": key, "code": "ENDPOINT_DEPRECATED", "detail": "Endpoint marked deprecated.", "action": "Plan migration before sunset date."})

        o_resp = {str(k): str(v) for k, v in (o_ep.get("response_fields") or {}).items()}
        n_resp = {str(k): str(v) for k, v in (n_ep.get("response_fields") or {}).items()}
        for f, otype in sorted(o_resp.items()):
            if f not in n_resp:
                breaking.append({"endpoint": key, "code": "RESPONSE_FIELD_REMOVED", "detail": f"Response field '{f}' removed.", "action": f"Stop reading '{f}' from response payload."})
            elif n_resp[f] != otype:
                breaking.append({"endpoint": key, "code": "RESPONSE_FIELD_TYPE_CHANGED", "detail": f"Response field '{f}' changed type {otype} -> {n_resp[f]}.", "action": f"Update parser for '{f}' to expect '{n_resp[f]}'."})
        for f in sorted(n_resp):
            if f not in o_resp:
                additive.append({"endpoint": key, "code": "RESPONSE_FIELD_ADDED", "detail": f"Response field '{f}' ({n_resp[f]}) added."})

        o_req = set(str(x) for x in (o_ep.get("required_params") or []))
        n_req = set(str(x) for x in (n_ep.get("required_params") or []))
        for p in sorted(n_req - o_req):
            breaking.append({"endpoint": key, "code": "REQUIRED_PARAM_ADDED", "detail": f"Required parameter '{p}' added.", "action": f"Pass '{p}' on every call to {key}."})
        for p in sorted(o_req - n_req):
            additive.append({"endpoint": key, "code": "REQUIRED_PARAM_RELAXED", "detail": f"Parameter '{p}' is now optional."})

        o_codes = {int(c) for c in (o_ep.get("status_codes") or [])}
        n_codes = {int(c) for c in (n_ep.get("status_codes") or [])}
        if o_codes and n_codes:
            for c in sorted(o_codes - n_codes):
                breaking.append({"endpoint": key, "code": "STATUS_CODE_REMOVED", "detail": f"HTTP status {c} removed.", "action": f"Update status handling away from {c}."})
            for c in sorted(n_codes - o_codes):
                additive.append({"endpoint": key, "code": "STATUS_CODE_ADDED", "detail": f"HTTP status {c} added."})

    for key in sorted(new_map):
        if key not in old_map:
            additive.append({"endpoint": key, "code": "ENDPOINT_ADDED", "detail": "New endpoint introduced."})

    return {
        "has_breaking": len(breaking) > 0,
        "breaking_count": len(breaking),
        "additive_count": len(additive),
        "deprecation_count": len(deprecations),
        "breaking_changes": breaking,
        "additive_changes": additive,
        "deprecations": deprecations,
    }


def classify_semver_bump(
    old_endpoints: list[dict[str, Any]],
    new_endpoints: list[dict[str, Any]],
) -> dict[str, Any]:
    """Recommend major, minor, or patch SemVer bump from API catalog diff."""
    diff = diff_api_catalogs(old_endpoints, new_endpoints)
    if diff["breaking_count"] > 0:
        bump = "major"
        reason = f"Detected {diff['breaking_count']} breaking contract change(s)."
    elif diff["additive_count"] > 0 or diff["deprecation_count"] > 0:
        bump = "minor"
        reason = f"Detected {diff['additive_count']} additive change(s) and {diff['deprecation_count']} deprecation(s)."
    else:
        bump = "patch"
        reason = "No contract surface changes detected."
    return {"bump": bump, "reason": reason, "diff_summary": {"breaking": diff["breaking_count"], "additive": diff["additive_count"], "deprecations": diff["deprecation_count"]}}


def render_migration_guide_markdown(
    old_endpoints: list[dict[str, Any]],
    new_endpoints: list[dict[str, Any]],
    from_version: str = "1.0.0",
    to_version: str = "2.0.0",
) -> dict[str, Any]:
    """Render a bilingual EN/ZH customer migration guide as Markdown."""
    diff = diff_api_catalogs(old_endpoints, new_endpoints)
    semver = classify_semver_bump(old_endpoints, new_endpoints)
    lines = [
        f"# API Migration Guide / 接口迁移指南 ({from_version} -> {to_version})",
        "",
        f"- **Recommended SemVer Bump:** `{semver['bump'].upper()}`",
        f"- **Summary:** Breaking `{diff['breaking_count']}` | Additive `{diff['additive_count']}` | Deprecated `{diff['deprecation_count']}`",
        "",
    ]
    if diff["breaking_changes"]:
        lines.extend(["## Breaking Changes / 破坏性变更", "", "| Endpoint | Code | Detail | Required Action |", "| --- | --- | --- | --- |"])
        for ch in diff["breaking_changes"]:
            lines.append(f"| `{ch['endpoint']}` | `{ch['code']}` | {ch['detail']} | {ch['action']} |")
        lines.append("")
    if diff["deprecations"]:
        lines.extend(["## Deprecations / 废弃预告", ""])
        for dp in diff["deprecations"]:
            lines.append(f"- `{dp['endpoint']}` — {dp['detail']} {dp['action']}")
        lines.append("")
    if diff["additive_changes"]:
        lines.extend(["## Additive Changes / 兼容新增", ""])
        for ad in diff["additive_changes"]:
            lines.append(f"- `{ad['endpoint']}` (`{ad['code']}`): {ad['detail']}")
    return {"bump": semver["bump"], "breaking_count": diff["breaking_count"], "markdown": "\n".join(lines).strip()}


def render_migration_guide_html(
    old_endpoints: list[dict[str, Any]],
    new_endpoints: list[dict[str, Any]],
    from_version: str = "1.0.0",
    to_version: str = "2.0.0",
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML migration guide page."""
    diff = diff_api_catalogs(old_endpoints, new_endpoints)
    semver = classify_semver_bump(old_endpoints, new_endpoints)
    title = f"API Migration Guide ({from_version} -> {to_version})"
    safe_title = html.escape(title)

    b_rows = "".join(
        f"<tr><td><code>{html.escape(c['endpoint'])}</code></td><td><span class=\"badge br\">{html.escape(c['code'])}</span></td>"
        f"<td>{html.escape(c['detail'])}</td><td>{html.escape(c['action'])}</td></tr>"
        for c in diff["breaking_changes"]
    )
    a_items = "".join(
        f"<li><code>{html.escape(a['endpoint'])}</code> — {html.escape(a['detail'])}</li>"
        for a in diff["additive_changes"]
    )
    breaking_sec = (
        f'<section><h2>Breaking Changes / 破坏性变更</h2><table><thead><tr><th>Endpoint</th><th>Type</th><th>Detail</th><th>Action</th></tr></thead><tbody>{b_rows}</tbody></table></section>'
        if b_rows
        else '<section><p class="ok">No breaking changes detected.</p></section>'
    )
    additive_sec = f"<section><h2>Additive Changes / 兼容新增</h2><ul>{a_items}</ul></section>" if a_items else ""

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 960px; margin: 0 auto; }
    h1 { margin: 0 0 12px 0; font-size: 1.55rem; }
    h2 { margin: 22px 0 10px 0; color: #163a5f; font-size: 1.15rem; }
    .kpis { display: flex; gap: 12px; margin-bottom: 16px; }
    .kpi { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 14px; font-size: 0.9rem; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.88rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
    th { background: #163a5f; color: #ffffff; }
    .badge.br { background: #b91c1c; color: #ffffff; padding: 2px 6px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; }
    .ok { background: #f0fdf4; border: 1px solid #86efac; padding: 12px; border-radius: 6px; color: #166534; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        '<div class="kpis">'
        f'<div class="kpi">Bump: <strong>{semver["bump"].upper()}</strong></div>'
        f'<div class="kpi">Breaking: <strong>{diff["breaking_count"]}</strong></div>'
        f'<div class="kpi">Additive: <strong>{diff["additive_count"]}</strong></div>'
        f'<div class="kpi">Deprecated: <strong>{diff["deprecation_count"]}</strong></div>'
        f"</div>{breaking_sec}{additive_sec}</div></body></html>"
    )
    return {"bump": semver["bump"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "diff_api_catalogs":
        return diff_api_catalogs(old_endpoints=args.get("old_endpoints", []), new_endpoints=args.get("new_endpoints", []))
    if name == "classify_semver_bump":
        return classify_semver_bump(old_endpoints=args.get("old_endpoints", []), new_endpoints=args.get("new_endpoints", []))
    if name == "render_migration_guide_markdown":
        return render_migration_guide_markdown(
            old_endpoints=args.get("old_endpoints", []),
            new_endpoints=args.get("new_endpoints", []),
            from_version=args.get("from_version", "1.0.0"),
            to_version=args.get("to_version", "2.0.0"),
        )
    if name == "render_migration_guide_html":
        return render_migration_guide_html(
            old_endpoints=args.get("old_endpoints", []),
            new_endpoints=args.get("new_endpoints", []),
            from_version=args.get("from_version", "1.0.0"),
            to_version=args.get("to_version", "2.0.0"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="REST Endpoint & Response Diff Doc Builder CLI")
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
