"""Pure-stdlib plugin registry URL hygiene, canonical-path, and domain-inventory auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-catalog-link-audit"

_URL_FIELDS: tuple[str, ...] = ("homepage", "docs_url", "repo_url")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_registry_urls",
        "description": "Validate catalog URLs for HTTPS, domain allowlists, userinfo, and query bloat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "allowed_domains": {"type": "array", "items": {"type": "string"}},
                "max_query_params": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "check_canonical_homepage_paths",
        "description": "Verify each plugin's homepage matches '<expected_prefix>/<slug>'.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "expected_prefix": {"type": "string"},
            },
            "required": ["catalog", "expected_prefix"],
        },
    },
    {
        "name": "detect_duplicate_urls",
        "description": "Detect duplicate homepage, docs_url, or repo_url entries shared across plugins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "field": {"type": "string"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "summarize_domain_inventory",
        "description": "Summarize URL schemes and host counts across a plugin catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "render_link_audit_report",
        "description": "Render a Markdown link-hygiene audit summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "allowed_domains": {"type": "array", "items": {"type": "string"}},
                "expected_prefix": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["catalog"],
        },
    },
]


def _entry_id(entry: dict[str, Any]) -> str:
    return str(entry.get("id") or entry.get("slug") or "unknown")


def _domain_allowed(host: str, allowed: set[str]) -> bool:
    h = host.lower().strip(".")
    for pat in allowed:
        p = pat.lower().strip(".")
        if h == p or h.endswith("." + p):
            return True
    return False


def audit_registry_urls(
    catalog: list[dict[str, Any]],
    allowed_domains: list[str] | None = None,
    max_query_params: int = 2,
) -> dict[str, Any]:
    """Audit catalog URL fields for HTTPS, allowlists, userinfo, and query bloat."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    allow_set = {str(d).strip().lower() for d in allowed_domains} if allowed_domains else None
    issues: list[dict[str, str]] = []
    urls_checked = 0

    for entry in catalog:
        pid = _entry_id(entry)
        for field in _URL_FIELDS:
            raw = entry.get(field)
            if not raw:
                if field == "homepage":
                    issues.append({"plugin_id": pid, "field": field, "severity": "error", "kind": "missing_homepage", "detail": "Missing homepage URL"})
                continue
            urls_checked += 1
            url = str(raw).strip()
            parts = urlsplit(url)
            if parts.scheme.lower() != "https":
                issues.append({"plugin_id": pid, "field": field, "severity": "error", "kind": "non_https", "detail": f"Expected https, got '{parts.scheme}'"})
            if "@" in parts.netloc:
                issues.append({"plugin_id": pid, "field": field, "severity": "error", "kind": "embedded_userinfo", "detail": "URL netloc must not contain '@'"})
            host = (parts.hostname or "").lower()
            if not host:
                issues.append({"plugin_id": pid, "field": field, "severity": "error", "kind": "missing_host", "detail": f"Invalid URL: {url}"})
                continue
            if allow_set is not None and not _domain_allowed(host, allow_set):
                issues.append({"plugin_id": pid, "field": field, "severity": "error", "kind": "disallowed_domain", "detail": f"Host '{host}' not in allowlist"})
            if parts.query:
                q_count = len([seg for seg in parts.query.split("&") if seg])
                if q_count > max_query_params:
                    issues.append({"plugin_id": pid, "field": field, "severity": "warning", "kind": "query_bloat", "detail": f"{q_count} query params (> {max_query_params})"})
            if parts.fragment:
                issues.append({"plugin_id": pid, "field": field, "severity": "warning", "kind": "unexpected_fragment", "detail": f"Contains fragment '#{parts.fragment}'"})
            if parts.path.endswith("/") and len(parts.path) > 1:
                issues.append({"plugin_id": pid, "field": field, "severity": "warning", "kind": "trailing_slash", "detail": "Remove trailing slash for canonical path"})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "urls_checked": urls_checked,
        "error_count": err_count,
        "warning_count": len(issues) - err_count,
        "issues": issues,
    }


def check_canonical_homepage_paths(
    catalog: list[dict[str, Any]],
    expected_prefix: str,
) -> dict[str, Any]:
    """Verify each plugin's homepage equals '<expected_prefix>/<slug>'."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    prefix = str(expected_prefix).strip().rstrip("/")
    if not prefix.startswith("https://"):
        raise ValueError("expected_prefix must start with 'https://'")

    mismatches: list[dict[str, str]] = []
    matched = 0
    for entry in catalog:
        slug = str(entry.get("slug", "")).strip()
        hp = str(entry.get("homepage", "")).strip()
        expected = f"{prefix}/{slug}" if slug else prefix
        if hp == expected:
            matched += 1
        else:
            mismatches.append({"slug": slug or "unknown", "actual": hp, "expected": expected})

    return {
        "valid": len(mismatches) == 0,
        "checked": len(catalog),
        "matched": matched,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


def detect_duplicate_urls(catalog: list[dict[str, Any]], field: str = "homepage") -> dict[str, Any]:
    """Find duplicate URL values across distinct plugins."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    owners: dict[str, list[str]] = {}
    for entry in catalog:
        val = str(entry.get(field) or "").strip()
        if not val:
            continue
        norm = val.rstrip("/").lower()
        owners.setdefault(norm, []).append(_entry_id(entry))

    dupes = [
        {"url": url, "plugins": sorted(set(pids))}
        for url, pids in sorted(owners.items())
        if len(set(pids)) > 1
    ]
    return {
        "field": field,
        "has_duplicates": len(dupes) > 0,
        "duplicate_count": len(dupes),
        "duplicates": dupes,
    }


def summarize_domain_inventory(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate URL scheme and domain counts."""
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of plugin dicts")
    schemes: dict[str, int] = {}
    hosts: dict[str, int] = {}
    for entry in catalog:
        for field in _URL_FIELDS:
            raw = entry.get(field)
            if not raw:
                continue
            parts = urlsplit(str(raw).strip())
            sc = (parts.scheme or "missing").lower()
            schemes[sc] = schemes.get(sc, 0) + 1
            host = (parts.hostname or "invalid").lower()
            hosts[host] = hosts.get(host, 0) + 1

    return {
        "total_urls": sum(schemes.values()),
        "unique_domains": len(hosts),
        "schemes": dict(sorted(schemes.items())),
        "domains": dict(sorted(hosts.items(), key=lambda kv: (-kv[1], kv[0]))),
    }


def render_link_audit_report(
    catalog: list[dict[str, Any]],
    allowed_domains: list[str] | None = None,
    expected_prefix: str | None = None,
    title: str = "Catalog Link Hygiene Report",
) -> dict[str, Any]:
    """Render Markdown link-hygiene report."""
    audit = audit_registry_urls(catalog, allowed_domains=allowed_domains)
    dupes = detect_duplicate_urls(catalog, field="homepage")
    inv = summarize_domain_inventory(catalog)
    canon = check_canonical_homepage_paths(catalog, expected_prefix) if expected_prefix else None

    lines = [
        f"# {title}",
        "",
        f"- URLs Checked: {audit['urls_checked']} | Errors: {audit['error_count']} | Warnings: {audit['warning_count']} | Duplicate Homepages: {dupes['duplicate_count']}",
        f"- Unique Domains: {inv['unique_domains']} | Schemes: {inv['schemes']}",
    ]
    if canon is not None:
        lines.append(f"- Canonical Path Matches: {canon['matched']}/{canon['checked']}")
    if audit["issues"]:
        lines.append("")
        lines.append("## Issues")
        for iss in audit["issues"]:
            lines.append(f"- **`{iss['plugin_id']}`** `{iss['field']}` ({iss['kind']}): {iss['detail']}")

    return {
        "title": title,
        "valid": audit["valid"] and not dupes["has_duplicates"] and (canon["valid"] if canon else True),
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_registry_urls":
            res = audit_registry_urls(
                args["catalog"],
                allowed_domains=args.get("allowed_domains"),
                max_query_params=int(args.get("max_query_params", 2)),
            )
        elif tool_name == "check_canonical_homepage_paths":
            res = check_canonical_homepage_paths(args["catalog"], str(args["expected_prefix"]))
        elif tool_name == "detect_duplicate_urls":
            res = detect_duplicate_urls(args["catalog"], field=str(args.get("field", "homepage")))
        elif tool_name == "summarize_domain_inventory":
            res = summarize_domain_inventory(args["catalog"])
        elif tool_name == "render_link_audit_report":
            res = render_link_audit_report(
                args["catalog"],
                allowed_domains=args.get("allowed_domains"),
                expected_prefix=args.get("expected_prefix"),
                title=str(args.get("title", "Catalog Link Hygiene Report")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin registry URL hygiene auditor")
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
