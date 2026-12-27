"""Pure-stdlib SEO BreadcrumbList JSON-LD and accessible ARIA HTML breadcrumb builder."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-breadcrumb-jsonld"

_SCHEMA_CONTEXT = "https://schema.org"
_DEFAULT_BASE_URL = "https://example.com"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "derive_items_from_path",
        "description": "Convert a URL path into labeled breadcrumb items with optional label overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "home_label": {"type": "string", "default": "Home"},
                "label_overrides": {"type": "object", "default": {}},
            },
            "required": ["path"],
        },
    },
    {
        "name": "build_breadcrumb_jsonld",
        "description": "Build a valid BreadcrumbList JSON-LD dictionary from ordered breadcrumb items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "base_url": {"type": "string", "default": _DEFAULT_BASE_URL},
                "include_current_url": {"type": "boolean", "default": True},
            },
            "required": ["items"],
        },
    },
    {
        "name": "build_breadcrumb_bundle",
        "description": "Build synchronized accessible ARIA breadcrumb HTML and BreadcrumbList JSON-LD script.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "base_url": {"type": "string", "default": _DEFAULT_BASE_URL},
                "separator": {"type": "string", "default": "/"},
                "aria_label": {"type": "string", "default": "Breadcrumb"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "validate_breadcrumb_jsonld",
        "description": "Validate a BreadcrumbList JSON-LD payload for positions, names, and URLs.",
        "inputSchema": {
            "type": "object",
            "properties": {"jsonld": {"type": "object"}},
            "required": ["jsonld"],
        },
    },
]


def _normalize_base_url(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if not re.fullmatch(r"https?://[^\s/]+(?:/[^\s]*)?", base):
        raise ValueError(f"Invalid base_url: '{base_url}'")
    return base


def _join_url(base: str, path: str) -> str:
    p = path.strip()
    if p.startswith("http://") or p.startswith("https://"):
        return p
    if not p.startswith("/"):
        p = "/" + p
    return base + p


def _humanize_segment(segment: str) -> str:
    cleaned = segment.replace("-", " ").replace("_", " ").strip()
    return cleaned.title() if cleaned else segment


def derive_items_from_path(
    path: str,
    home_label: str = "Home",
    label_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Derive ordered breadcrumb items from a URL path."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError("path must be a non-empty string")
    clean_path = path.split("?", 1)[0].split("#", 1)[0].strip()
    segments = [seg for seg in clean_path.split("/") if seg]
    overrides = {str(k).lower(): str(v) for k, v in (label_overrides or {}).items()}

    items: list[dict[str, str]] = [{"name": home_label, "path": "/"}]
    acc = ""
    for seg in segments:
        acc += f"/{seg}"
        label = overrides.get(seg.lower()) or overrides.get(acc.lower()) or _humanize_segment(seg)
        items.append({"name": label, "path": acc})

    return {
        "path": clean_path or "/",
        "item_count": len(items),
        "items": items,
    }


def build_breadcrumb_jsonld(
    items: list[dict[str, Any]],
    base_url: str = _DEFAULT_BASE_URL,
    include_current_url: bool = True,
) -> dict[str, Any]:
    """Compile ordered breadcrumb items into a BreadcrumbList JSON-LD object."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    base = _normalize_base_url(base_url)
    list_elements: list[dict[str, Any]] = []

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict) or not str(item.get("name", "")).strip():
            raise ValueError(f"Breadcrumb item at position {idx} must include a non-empty 'name'")
        entry: dict[str, Any] = {
            "@type": "ListItem",
            "position": idx,
            "name": str(item["name"]).strip(),
        }
        is_last = idx == len(items)
        raw_path = str(item.get("path") or item.get("item") or "").strip()
        if raw_path and (include_current_url or not is_last):
            entry["item"] = _join_url(base, raw_path)
        list_elements.append(entry)

    payload = {
        "@context": _SCHEMA_CONTEXT,
        "@type": "BreadcrumbList",
        "itemListElement": list_elements,
    }
    return {
        "base_url": base,
        "item_count": len(list_elements),
        "jsonld": payload,
    }


def build_breadcrumb_bundle(
    items: list[dict[str, Any]],
    base_url: str = _DEFAULT_BASE_URL,
    separator: str = "/",
    aria_label: str = "Breadcrumb",
) -> dict[str, Any]:
    """Build synchronized accessible ARIA HTML and XSS-safe JSON-LD script block."""
    built = build_breadcrumb_jsonld(items, base_url=base_url, include_current_url=True)
    jsonld = built["jsonld"]
    sep_html = f'<span aria-hidden="true" class="bc-sep">{html.escape(separator)}</span>'
    lis: list[str] = []

    for idx, item in enumerate(items):
        name = html.escape(str(item["name"]).strip())
        is_last = idx == len(items) - 1
        raw_path = str(item.get("path") or item.get("item") or "/").strip()
        if idx > 0:
            lis.append(sep_html)
        if is_last:
            lis.append(f'<li aria-current="page"><span>{name}</span></li>')
        else:
            href = html.escape(raw_path, quote=True)
            lis.append(f'<li><a href="{href}">{name}</a></li>')

    nav_html = (
        f'<nav class="bc" aria-label="{html.escape(aria_label, quote=True)}">'
        f'<ol>{"".join(lis)}</ol></nav>'
    )
    # Escape closing script sequences inside inline JSON-LD
    json_str = json.dumps(jsonld, ensure_ascii=False, indent=2).replace("</", "<\\/")
    script_html = f'<script type="application/ld+json">\n{json_str}\n</script>'
    return {
        "item_count": built["item_count"],
        "nav_html": nav_html,
        "script_html": script_html,
        "jsonld": jsonld,
    }


def validate_breadcrumb_jsonld(jsonld: dict[str, Any]) -> dict[str, Any]:
    """Validate a BreadcrumbList JSON-LD object."""
    if not isinstance(jsonld, dict):
        raise ValueError("jsonld must be a JSON object")
    issues: list[dict[str, str]] = []

    ctx = str(jsonld.get("@context", ""))
    if "schema.org" not in ctx:
        issues.append({"severity": "error", "rule": "invalid-context", "message": "@context must reference schema.org."})
    if jsonld.get("@type") != "BreadcrumbList":
        issues.append({"severity": "error", "rule": "invalid-type", "message": "@type must be 'BreadcrumbList'."})

    elements = jsonld.get("itemListElement")
    if not isinstance(elements, list) or not elements:
        issues.append({"severity": "error", "rule": "empty-list", "message": "itemListElement must be a non-empty list."})
        return {"valid": False, "score": 0, "issue_count": len(issues), "issues": issues}

    seen_pos: set[int] = set()
    for idx, elem in enumerate(elements, start=1):
        if not isinstance(elem, dict):
            issues.append({"severity": "error", "rule": "invalid-item", "message": f"Element {idx} must be an object."})
            continue
        if elem.get("@type") != "ListItem":
            issues.append({"severity": "warning", "rule": "item-type", "message": f"Element {idx} should have @type 'ListItem'."})
        pos = elem.get("position")
        if pos != idx:
            issues.append({"severity": "error", "rule": "non-sequential-position", "message": f"Element {idx} has position={pos!r}, expected {idx}."})
        if isinstance(pos, int):
            if pos in seen_pos:
                issues.append({"severity": "error", "rule": "duplicate-position", "message": f"Duplicate position {pos}."})
            seen_pos.add(pos)
        if not str(elem.get("name", "")).strip():
            issues.append({"severity": "error", "rule": "missing-name", "message": f"Element {idx} lacks a non-empty 'name'."})
        url = elem.get("item")
        if url is not None:
            if not re.fullmatch(r"https?://[^\s]+", str(url)):
                issues.append({"severity": "error", "rule": "invalid-url", "message": f"Element {idx} item URL '{url}' is not an absolute HTTP(S) URL."})
        elif idx < len(elements):
            issues.append({"severity": "error", "rule": "missing-item-url", "message": f"Non-final element {idx} must include an 'item' URL."})

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "item_count": len(elements),
        "score": max(0, 100 - penalty),
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-breadcrumb-jsonld."""
    args = arguments or {}
    if name == "derive_items_from_path":
        if "path" not in args:
            raise ValueError("Missing required argument: path")
        return derive_items_from_path(
            str(args["path"]),
            home_label=str(args.get("home_label", "Home")),
            label_overrides=args.get("label_overrides"),
        )
    if name == "build_breadcrumb_jsonld":
        if "items" not in args:
            raise ValueError("Missing required argument: items")
        return build_breadcrumb_jsonld(
            args["items"],
            base_url=str(args.get("base_url", _DEFAULT_BASE_URL)),
            include_current_url=bool(args.get("include_current_url", True)),
        )
    if name == "build_breadcrumb_bundle":
        if "items" not in args:
            raise ValueError("Missing required argument: items")
        return build_breadcrumb_bundle(
            args["items"],
            base_url=str(args.get("base_url", _DEFAULT_BASE_URL)),
            separator=str(args.get("separator", "/")),
            aria_label=str(args.get("aria_label", "Breadcrumb")),
        )
    if name == "validate_breadcrumb_jsonld":
        if "jsonld" not in args:
            raise ValueError("Missing required argument: jsonld")
        return validate_breadcrumb_jsonld(args["jsonld"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SEO BreadcrumbList JSON-LD & HTML Builder")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
