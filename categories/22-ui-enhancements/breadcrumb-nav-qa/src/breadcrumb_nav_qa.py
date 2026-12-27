"""Pure-stdlib site navigation tree auditor, breadcrumb trail resolver, and ARIA HTML renderer."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-breadcrumb-nav-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_nav_tree",
        "description": "Audit a hierarchical site route tree for depth, orphan, duplicate, and cycle issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "max_depth": {"type": "integer", "minimum": 1, "default": 4},
            },
            "required": ["routes"],
        },
    },
    {
        "name": "resolve_breadcrumb_trail",
        "description": "Resolve the root-to-page breadcrumb trail for a route id or path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "target": {"type": "string", "description": "Route id or path."},
            },
            "required": ["routes", "target"],
        },
    },
    {
        "name": "render_breadcrumb_html",
        "description": "Render accessible zero-CDN ARIA breadcrumb HTML for a target route.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
                "target": {"type": "string"},
                "separator": {"type": "string", "default": "/"},
                "aria_label": {"type": "string", "default": "Breadcrumb"},
                "standalone": {"type": "boolean", "default": False},
            },
            "required": ["routes", "target"],
        },
    },
    {
        "name": "compute_nav_metrics",
        "description": "Compute click-depth histogram, branching factor, and leaf ratio for a route tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "routes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["routes"],
        },
    },
]


def _index_routes(routes: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
    if not isinstance(routes, list) or not routes:
        raise ValueError("routes must be a non-empty list")
    by_id: dict[str, dict[str, Any]] = {}
    dup_ids: list[str] = []
    seen_paths: dict[str, str] = {}
    dup_paths: list[str] = []

    for idx, node in enumerate(routes):
        if not isinstance(node, dict) or "id" not in node or "path" not in node:
            raise ValueError(f"Route at index {idx} must include 'id' and 'path'")
        rid = str(node["id"]).strip()
        path = str(node["path"]).strip()
        if not rid or not path:
            raise ValueError(f"Route at index {idx} has empty id or path")
        if rid in by_id:
            dup_ids.append(rid)
        by_id[rid] = {
            "id": rid,
            "label": str(node.get("label") or rid),
            "path": path,
            "parent_id": str(node["parent_id"]).strip() if node.get("parent_id") else None,
        }
        norm_path = path.rstrip("/") or "/"
        if norm_path in seen_paths:
            dup_paths.append(norm_path)
        else:
            seen_paths[norm_path] = rid
    return by_id, dup_ids, dup_paths


def _walk_ancestors(rid: str, by_id: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], bool, str | None]:
    """Return (root-to-node trail, has_cycle, missing_parent_id)."""
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    cur: str | None = rid
    while cur is not None:
        if cur in seen:
            return list(reversed(chain)), True, None
        if cur not in by_id:
            return list(reversed(chain)), False, cur
        seen.add(cur)
        node = by_id[cur]
        chain.append(node)
        cur = node["parent_id"]
    return list(reversed(chain)), False, None


def audit_nav_tree(routes: list[dict[str, Any]], max_depth: int = 4) -> dict[str, Any]:
    """Audit navigation tree structure for depth, duplicate, orphan, and cycle defects."""
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")
    by_id, dup_ids, dup_paths = _index_routes(routes)
    issues: list[dict[str, str]] = []

    for did in dup_ids:
        issues.append({"severity": "error", "rule": "duplicate-id", "target": did, "message": f"Duplicate route id '{did}'."})
    for dpath in dup_paths:
        issues.append({"severity": "error", "rule": "duplicate-path", "target": dpath, "message": f"Duplicate normalized path '{dpath}'."})

    cycles_found: set[str] = set()
    orphans: list[str] = []
    deep_routes: list[str] = []

    for rid, node in by_id.items():
        path = node["path"]
        if not path.startswith("/"):
            issues.append({"severity": "warning", "rule": "relative-path", "target": rid, "message": f"Route path '{path}' should start with '/'."})
        elif path != "/" and path.endswith("/"):
            issues.append({"severity": "info", "rule": "trailing-slash", "target": rid, "message": f"Consider removing trailing slash on '{path}'."})
        if re.search(r"[A-Z\s]", path):
            issues.append({"severity": "warning", "rule": "non-slug-path", "target": rid, "message": f"Path '{path}' contains uppercase letters or spaces."})

        trail, has_cycle, missing_parent = _walk_ancestors(rid, by_id)
        if has_cycle and rid not in cycles_found:
            cycles_found.add(rid)
            issues.append({"severity": "error", "rule": "circular-parent", "target": rid, "message": f"Circular parent reference involving '{rid}'."})
        elif missing_parent is not None:
            orphans.append(rid)
            issues.append({"severity": "error", "rule": "orphan-route", "target": rid, "message": f"Parent id '{missing_parent}' does not exist."})
        else:
            depth = len(trail) - 1
            if depth > max_depth:
                deep_routes.append(rid)
                issues.append({"severity": "warning", "rule": "depth-exceeded", "target": rid, "message": f"Route depth {depth} exceeds max_depth={max_depth}."})

    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 3) for i in issues)
    score = max(0, 100 - penalty)
    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "score": score,
        "route_count": len(by_id),
        "orphan_routes": orphans,
        "deep_routes": deep_routes,
        "issue_count": len(issues),
        "issues": issues,
    }


def resolve_breadcrumb_trail(routes: list[dict[str, Any]], target: str) -> dict[str, Any]:
    """Resolve the ordered root-to-target breadcrumb trail."""
    by_id, _, _ = _index_routes(routes)
    target_id = target.strip()
    if target_id not in by_id:
        norm = target_id.rstrip("/") or "/"
        match = next((rid for rid, node in by_id.items() if (node["path"].rstrip("/") or "/") == norm), None)
        if match is None:
            raise ValueError(f"Target route '{target}' not found")
        target_id = match

    trail, has_cycle, missing_parent = _walk_ancestors(target_id, by_id)
    if has_cycle:
        raise ValueError(f"Cannot resolve breadcrumb for '{target_id}': circular parent reference")
    if missing_parent is not None:
        raise ValueError(f"Cannot resolve breadcrumb for '{target_id}': missing parent '{missing_parent}'")

    items = [
        {
            "id": node["id"],
            "label": node["label"],
            "path": node["path"],
            "position": idx + 1,
            "is_current": idx == len(trail) - 1,
        }
        for idx, node in enumerate(trail)
    ]
    return {
        "target_id": target_id,
        "depth": len(items) - 1,
        "trail": items,
    }


def render_breadcrumb_html(
    routes: list[dict[str, Any]],
    target: str,
    separator: str = "/",
    aria_label: str = "Breadcrumb",
    standalone: bool = False,
) -> dict[str, Any]:
    """Render semantic zero-CDN ARIA breadcrumb HTML."""
    resolved = resolve_breadcrumb_trail(routes, target)
    sep_html = f'<span class="bc-sep" aria-hidden="true">{html.escape(separator)}</span>'
    parts: list[str] = []
    for idx, item in enumerate(resolved["trail"]):
        safe_lbl = html.escape(item["label"])
        safe_href = html.escape(item["path"], quote=True)
        if idx > 0:
            parts.append(sep_html)
        if item["is_current"]:
            parts.append(f'<li aria-current="page"><span>{safe_lbl}</span></li>')
        else:
            parts.append(f'<li><a href="{safe_href}">{safe_lbl}</a></li>')

    nav = (
        f'<nav class="bc" aria-label="{html.escape(aria_label, quote=True)}">'
        f'<ol>{"".join(parts)}</ol></nav>'
    )
    if not standalone:
        return {"target_id": resolved["target_id"], "depth": resolved["depth"], "html": nav}

    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(aria_label)}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;padding:24px;background:#f8fafc;color:#0f172a}"
        ".bc ol{display:flex;flex-wrap:wrap;align-items:center;list-style:none;margin:0;padding:0;gap:6px;font-size:14px}"
        ".bc a{color:#1d4ed8;text-decoration:none}.bc a:hover{text-decoration:underline}"
        ".bc-sep{color:#64748b}"
        ".bc [aria-current=page]{font-weight:600;color:#0f172a}"
        "</style></head><body>"
        f"{nav}</body></html>"
    )
    return {"target_id": resolved["target_id"], "depth": resolved["depth"], "html": page}


def compute_nav_metrics(routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute click-depth distribution, branching factor, and leaf ratio."""
    by_id, _, _ = _index_routes(routes)
    children_count: dict[str, int] = {rid: 0 for rid in by_id}
    roots: list[str] = []
    for rid, node in by_id.items():
        pid = node["parent_id"]
        if pid is None:
            roots.append(rid)
        elif pid in children_count:
            children_count[pid] += 1

    depth_hist: dict[str, int] = {}
    depths: list[int] = []
    for rid in by_id:
        trail, has_cycle, missing = _walk_ancestors(rid, by_id)
        if not has_cycle and missing is None:
            d = len(trail) - 1
            depths.append(d)
            depth_hist[str(d)] = depth_hist.get(str(d), 0) + 1

    leaf_count = sum(1 for c in children_count.values() if c == 0)
    non_leaf_counts = [c for c in children_count.values() if c > 0]
    return {
        "route_count": len(by_id),
        "root_count": len(roots),
        "leaf_count": leaf_count,
        "leaf_ratio": round(leaf_count / len(by_id), 2),
        "max_depth": max(depths) if depths else 0,
        "avg_click_depth": round(sum(depths) / len(depths), 2) if depths else 0.0,
        "max_branching_factor": max(non_leaf_counts) if non_leaf_counts else 0,
        "avg_branching_factor": round(sum(non_leaf_counts) / len(non_leaf_counts), 2) if non_leaf_counts else 0.0,
        "depth_histogram": dict(sorted(depth_hist.items(), key=lambda kv: int(kv[0]))),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-breadcrumb-nav-qa."""
    args = arguments or {}
    if name == "audit_nav_tree":
        if "routes" not in args:
            raise ValueError("Missing required argument: routes")
        return audit_nav_tree(args["routes"], max_depth=int(args.get("max_depth", 4)))
    if name == "resolve_breadcrumb_trail":
        if "routes" not in args or "target" not in args:
            raise ValueError("Missing required arguments: routes, target")
        return resolve_breadcrumb_trail(args["routes"], str(args["target"]))
    if name == "render_breadcrumb_html":
        if "routes" not in args or "target" not in args:
            raise ValueError("Missing required arguments: routes, target")
        return render_breadcrumb_html(
            args["routes"],
            str(args["target"]),
            separator=str(args.get("separator", "/")),
            aria_label=str(args.get("aria_label", "Breadcrumb")),
            standalone=bool(args.get("standalone", False)),
        )
    if name == "compute_nav_metrics":
        if "routes" not in args:
            raise ValueError("Missing required argument: routes")
        return compute_nav_metrics(args["routes"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Site Navigation Tree & Breadcrumb Auditor")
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
