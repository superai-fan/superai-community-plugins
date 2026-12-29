"""Pure-stdlib cross-plugin MCP tool-name namespace collision and alias auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-alias-audit"

_SNAKE_RE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
_RESERVED_NAMES: frozenset[str] = frozenset({
    "run", "do", "tool", "call", "invoke", "execute", "help", "default", "test", "main", "init",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_tool_name_collisions",
        "description": "Detect exact and separator-normalized duplicate tool names across plugins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "find_similar_tool_names",
        "description": "Detect confusing near-duplicate tool names across plugins using Levenshtein distance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "max_distance": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "audit_naming_conventions",
        "description": "Check tool names for snake_case, length bounds, and reserved generic names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "max_length": {"type": "integer"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "generate_namespaced_aliases",
        "description": "Generate deterministic collision-free namespaced aliases for catalog tools.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "only_collisions": {"type": "boolean"},
                "separator": {"type": "string"},
            },
            "required": ["catalog"],
        },
    },
    {
        "name": "render_namespace_report",
        "description": "Render a Markdown namespace health report summarizing collisions and alias suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["catalog"],
        },
    },
]


def _extract_catalog(catalog: Any) -> list[tuple[str, list[str]]]:
    if not isinstance(catalog, list):
        raise ValueError("catalog must be a list of {'plugin_id': ..., 'tools': [...]}")
    out: list[tuple[str, list[str]]] = []
    for entry in catalog:
        if not isinstance(entry, dict):
            raise ValueError("Each catalog entry must be an object")
        pid = str(entry.get("plugin_id") or entry.get("id") or "").strip()
        if not pid:
            raise ValueError("Each catalog entry must define 'plugin_id'")
        raw_tools = entry.get("tools") or []
        if not isinstance(raw_tools, list):
            raise ValueError(f"tools for '{pid}' must be a list")
        names: list[str] = []
        for t in raw_tools:
            if isinstance(t, dict) and t.get("name"):
                names.append(str(t["name"]).strip())
            elif isinstance(t, str) and t.strip():
                names.append(t.strip())
        out.append((pid, names))
    return out


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def detect_tool_name_collisions(catalog: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect exact and separator-normalized duplicate tool names across plugins."""
    items = _extract_catalog(catalog)
    exact_owners: dict[str, list[str]] = {}
    norm_owners: dict[str, list[str]] = {}
    intra_dupes: list[dict[str, str]] = []
    total_tools = 0

    for pid, tools in items:
        seen_local: set[str] = set()
        for tname in tools:
            total_tools += 1
            if tname in seen_local:
                intra_dupes.append({"plugin_id": pid, "tool": tname})
            seen_local.add(tname)
            exact_owners.setdefault(tname, []).append(pid)
            norm_key = re.sub(r"[-_]+", "_", tname.lower())
            norm_owners.setdefault(norm_key, []).append(f"{pid}:{tname}")

    exact_collisions = [
        {"tool": t, "plugins": sorted(set(pids))}
        for t, pids in sorted(exact_owners.items())
        if len(set(pids)) > 1
    ]
    norm_collisions = [
        {"normalized": nk, "entries": sorted(set(refs))}
        for nk, refs in sorted(norm_owners.items())
        if len(set(r.split(":", 1)[1] for r in refs)) > 1
    ]

    return {
        "plugin_count": len(items),
        "total_tools": total_tools,
        "has_collisions": bool(exact_collisions or norm_collisions or intra_dupes),
        "exact_collisions": exact_collisions,
        "normalized_collisions": norm_collisions,
        "intra_plugin_duplicates": intra_dupes,
    }


def find_similar_tool_names(catalog: list[dict[str, Any]], max_distance: int = 2) -> dict[str, Any]:
    """Find near-duplicate tool names across distinct plugins."""
    items = _extract_catalog(catalog)
    limit = max(1, min(3, int(max_distance)))
    pairs_seen: list[tuple[str, str]] = []
    for pid, tools in items:
        for t in set(tools):
            pairs_seen.append((pid, t))
    pairs_seen.sort()

    similar: list[dict[str, Any]] = []
    for i in range(len(pairs_seen)):
        pa, ta = pairs_seen[i]
        for j in range(i + 1, len(pairs_seen)):
            pb, tb = pairs_seen[j]
            if pa == pb or ta == tb:
                continue
            if abs(len(ta) - len(tb)) > limit:
                continue
            d = _levenshtein(ta.lower(), tb.lower())
            if 0 < d <= limit:
                similar.append({
                    "plugin_a": pa,
                    "tool_a": ta,
                    "plugin_b": pb,
                    "tool_b": tb,
                    "distance": d,
                })

    similar.sort(key=lambda s: (s["distance"], s["tool_a"], s["tool_b"]))
    return {
        "max_distance": limit,
        "similar_pair_count": len(similar),
        "pairs": similar,
    }


def audit_naming_conventions(catalog: list[dict[str, Any]], max_length: int = 40) -> dict[str, Any]:
    """Validate snake_case, length bounds, and reserved names."""
    items = _extract_catalog(catalog)
    violations: list[dict[str, str]] = []
    checked = 0

    for pid, tools in items:
        for tname in tools:
            checked += 1
            if not _SNAKE_RE.match(tname):
                violations.append({"plugin_id": pid, "tool": tname, "kind": "not_snake_case"})
            if len(tname) > max_length:
                violations.append({"plugin_id": pid, "tool": tname, "kind": f"too_long(>{max_length})"})
            if tname.lower() in _RESERVED_NAMES:
                violations.append({"plugin_id": pid, "tool": tname, "kind": "reserved_generic_name"})
            if len(tname) < 3:
                violations.append({"plugin_id": pid, "tool": tname, "kind": "too_short(<3)"})

    return {
        "valid": len(violations) == 0,
        "checked_tools": checked,
        "violation_count": len(violations),
        "violations": violations,
    }


def _short_prefix(plugin_id: str) -> str:
    clean = re.sub(r"^superai[-_]", "", plugin_id.lower())
    clean = re.sub(r"[^a-z0-9]+", "_", clean).strip("_")
    return clean or "plugin"


def generate_namespaced_aliases(
    catalog: list[dict[str, Any]],
    only_collisions: bool = True,
    separator: str = "__",
) -> dict[str, Any]:
    """Generate deterministic collision-free namespaced alias map."""
    items = _extract_catalog(catalog)
    collisions = detect_tool_name_collisions(catalog)
    colliding_tools = {c["tool"] for c in collisions["exact_collisions"]}
    sep = str(separator) or "__"

    alias_map: dict[str, str] = {}
    used_aliases: set[str] = set()
    for pid, tools in sorted(items):
        prefix = _short_prefix(pid)
        for tname in sorted(set(tools)):
            fq = f"{pid}:{tname}"
            if only_collisions and tname not in colliding_tools:
                alias_map[fq] = tname
                used_aliases.add(tname)
                continue
            candidate = f"{prefix}{sep}{tname}"
            suffix = 2
            while candidate in used_aliases:
                candidate = f"{prefix}_{suffix}{sep}{tname}"
                suffix += 1
            used_aliases.add(candidate)
            alias_map[fq] = candidate

    return {
        "only_collisions": bool(only_collisions),
        "alias_count": len(alias_map),
        "colliding_tool_count": len(colliding_tools),
        "alias_map": alias_map,
    }


def render_namespace_report(
    catalog: list[dict[str, Any]],
    title: str = "MCP Namespace Audit Report",
) -> dict[str, Any]:
    """Render Markdown summary of namespace collisions, naming checks, and aliases."""
    coll = detect_tool_name_collisions(catalog)
    conv = audit_naming_conventions(catalog)
    aliases = generate_namespaced_aliases(catalog, only_collisions=True)
    lines = [
        f"# {title}",
        "",
        f"- Plugins: {coll['plugin_count']} | Tools: {coll['total_tools']} | Collisions: {len(coll['exact_collisions'])} | Naming Violations: {conv['violation_count']}",
        "",
    ]
    if coll["exact_collisions"]:
        lines.append("## Exact Collisions")
        for c in coll["exact_collisions"]:
            lines.append(f"- `{c['tool']}` shared by: {', '.join(f'`{p}`' for p in c['plugins'])}")
        lines.append("")
        lines.append("## Recommended Aliases")
        for fq, alias in sorted(aliases["alias_map"].items()):
            if fq.split(":", 1)[1] != alias:
                lines.append(f"- `{fq}` -> `{alias}`")
    else:
        lines.append("_No exact cross-plugin tool collisions detected._")

    return {
        "title": title,
        "has_collisions": coll["has_collisions"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "detect_tool_name_collisions":
            res = detect_tool_name_collisions(args["catalog"])
        elif tool_name == "find_similar_tool_names":
            res = find_similar_tool_names(args["catalog"], max_distance=int(args.get("max_distance", 2)))
        elif tool_name == "audit_naming_conventions":
            res = audit_naming_conventions(args["catalog"], max_length=int(args.get("max_length", 40)))
        elif tool_name == "generate_namespaced_aliases":
            res = generate_namespaced_aliases(
                args["catalog"],
                only_collisions=bool(args.get("only_collisions", True)),
                separator=str(args.get("separator", "__")),
            )
        elif tool_name == "render_namespace_report":
            res = render_namespace_report(args["catalog"], title=str(args.get("title", "MCP Namespace Audit Report")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Cross-plugin MCP tool namespace auditor")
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
