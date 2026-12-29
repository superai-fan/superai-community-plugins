"""Cross-registry MCP TOOL_SPEC schema complexity and hygiene analyzer.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-schema-stats"

_SNAKE_RE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_tool_schema",
        "description": "Compute nesting depth, required ratio, enum counts, and token footprint for one tool spec.",
        "inputSchema": {
            "type": "object",
            "required": ["tool"],
            "properties": {
                "tool": {"type": "object"},
            },
        },
    },
    {
        "name": "audit_registry_schemas",
        "description": "Audit a batch of MCP tool specs across plugins for complexity hotspots and hygiene gaps.",
        "inputSchema": {
            "type": "object",
            "required": ["tools"],
            "properties": {
                "tools": {"type": "array"},
                "max_depth_warn": {"type": "integer"},
                "max_props_warn": {"type": "integer"},
                "max_tokens_warn": {"type": "integer"},
            },
        },
    },
    {
        "name": "estimate_context_budget",
        "description": "Estimate total LLM context-window token footprint of loading tool schemas.",
        "inputSchema": {
            "type": "object",
            "required": ["tools", "token_budget"],
            "properties": {
                "tools": {"type": "array"},
                "token_budget": {"type": "integer"},
            },
        },
    },
    {
        "name": "check_naming_conventions",
        "description": "Check tool names for snake_case compliance, duplicates, length, and verb prefixes.",
        "inputSchema": {
            "type": "object",
            "required": ["tools"],
            "properties": {
                "tools": {"type": "array"},
                "max_name_len": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_schema_stats_report",
        "description": "Render a Markdown schema complexity, naming, and context-budget report.",
        "inputSchema": {
            "type": "object",
            "required": ["tools"],
            "properties": {
                "tools": {"type": "array"},
                "token_budget": {"type": "integer"},
                "title": {"type": "string"},
            },
        },
    },
]


def _estimate_tokens(obj: Any) -> int:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return max(1, int(math.ceil(len(raw) / 4.0)))


def _walk_schema(node: Any, depth: int = 0) -> dict[str, int]:
    stats = {"max_depth": depth, "properties": 0, "enums": 0, "enum_values": 0, "untyped": 0, "missing_prop_desc": 0}
    if not isinstance(node, dict):
        return stats
    if "type" not in node and "anyOf" not in node and "oneOf" not in node and "allOf" not in node:
        stats["untyped"] += 1
    enum_vals = node.get("enum")
    if isinstance(enum_vals, list):
        stats["enums"] += 1
        stats["enum_values"] += len(enum_vals)
    props = node.get("properties")
    if isinstance(props, dict):
        for prop_schema in props.values():
            stats["properties"] += 1
            if isinstance(prop_schema, dict) and not str(prop_schema.get("description") or "").strip():
                stats["missing_prop_desc"] += 1
            sub = _walk_schema(prop_schema, depth + 1)
            stats["max_depth"] = max(stats["max_depth"], sub["max_depth"])
            for key in ("properties", "enums", "enum_values", "untyped", "missing_prop_desc"):
                stats[key] += sub[key]
    items = node.get("items")
    if isinstance(items, dict):
        sub = _walk_schema(items, depth + 1)
        stats["max_depth"] = max(stats["max_depth"], sub["max_depth"])
        for key in ("properties", "enums", "enum_values", "untyped", "missing_prop_desc"):
            stats[key] += sub[key]
    for comb in ("anyOf", "oneOf", "allOf"):
        branches = node.get(comb)
        if isinstance(branches, list):
            for branch in branches:
                sub = _walk_schema(branch, depth + 1)
                stats["max_depth"] = max(stats["max_depth"], sub["max_depth"])
                for key in ("properties", "enums", "enum_values", "untyped", "missing_prop_desc"):
                    stats[key] += sub[key]
    return stats


def _analyze_one(tool: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(tool, dict):
        raise ValueError("Each tool spec must be an object.")
    name = str(tool.get("name") or "").strip()
    if not name:
        raise ValueError("Tool spec requires a non-empty 'name'.")
    desc = str(tool.get("description") or "").strip()
    schema = tool.get("inputSchema")
    if schema is None:
        schema = tool.get("parameters", {})
    if not isinstance(schema, dict):
        raise ValueError(f"Tool {name!r} schema must be an object.")

    top_props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    req_list = schema.get("required") if isinstance(schema.get("required"), list) else []
    req_ratio = round(len(req_list) / len(top_props), 3) if top_props else 0.0
    walk = _walk_schema(schema, 0)
    tokens = _estimate_tokens(tool)

    warnings: list[str] = []
    if not desc:
        warnings.append("missing_description")
    elif len(desc) < 12:
        warnings.append("short_description")
    if not _SNAKE_RE.match(name):
        warnings.append("non_snake_case_name")
    if walk["untyped"] > 0:
        warnings.append("untyped_nodes")

    complexity_score = round(
        walk["max_depth"] * 12.0 + walk["properties"] * 2.5 + walk["enums"] * 4.0 + tokens * 0.08,
        2,
    )
    return {
        "name": name,
        "plugin_id": str(tool.get("plugin_id") or "").strip() or None,
        "description_len": len(desc),
        "top_level_props": len(top_props),
        "required_count": len(req_list),
        "required_ratio": req_ratio,
        "max_depth": walk["max_depth"],
        "total_properties": walk["properties"],
        "enum_count": walk["enums"],
        "enum_value_count": walk["enum_values"],
        "approx_tokens": tokens,
        "complexity_score": complexity_score,
        "warnings": warnings,
    }


def _tool_analyze_tool_schema(args: dict[str, Any]) -> dict[str, Any]:
    if "tool" not in args:
        raise ValueError("Missing required argument: 'tool'.")
    return _analyze_one(args["tool"])


def _tool_audit_registry_schemas(args: dict[str, Any]) -> dict[str, Any]:
    tools = args.get("tools")
    if not isinstance(tools, list):
        raise ValueError("'tools' must be a list.")
    max_depth_warn = max(1, int(args.get("max_depth_warn", 4)))
    max_props_warn = max(1, int(args.get("max_props_warn", 12)))
    max_tokens_warn = max(20, int(args.get("max_tokens_warn", 280)))

    analyzed = [_analyze_one(t) for t in tools]
    hotspots: list[dict[str, Any]] = []
    for item in analyzed:
        flags: list[str] = []
        if item["max_depth"] >= max_depth_warn:
            flags.append(f"deep_schema:{item['max_depth']}")
        if item["total_properties"] >= max_props_warn:
            flags.append(f"many_properties:{item['total_properties']}")
        if item["approx_tokens"] >= max_tokens_warn:
            flags.append(f"heavy_tokens:{item['approx_tokens']}")
        if flags:
            hotspots.append({"name": item["name"], "flags": flags, "complexity_score": item["complexity_score"]})

    hotspots.sort(key=lambda h: (-h["complexity_score"], h["name"]))
    count = max(1, len(analyzed))
    total_tokens = sum(i["approx_tokens"] for i in analyzed)
    return {
        "tools": analyzed,
        "hotspots": hotspots,
        "summary": {
            "tool_count": len(analyzed),
            "hotspot_count": len(hotspots),
            "total_tokens": total_tokens,
            "avg_tokens": round(total_tokens / count, 1),
            "max_depth": max((i["max_depth"] for i in analyzed), default=0),
            "avg_required_ratio": round(sum(i["required_ratio"] for i in analyzed) / count, 3),
        },
    }


def _tool_estimate_context_budget(args: dict[str, Any]) -> dict[str, Any]:
    tools = args.get("tools")
    if not isinstance(tools, list):
        raise ValueError("'tools' must be a list.")
    budget = int(args.get("token_budget", 0))
    if budget <= 0:
        raise ValueError("'token_budget' must be > 0.")

    analyzed = sorted((_analyze_one(t) for t in tools), key=lambda x: (-x["approx_tokens"], x["name"]))
    total_tokens = sum(i["approx_tokens"] for i in analyzed)
    utilization = round(100.0 * total_tokens / budget, 2)
    prune_candidates: list[dict[str, Any]] = []
    running = total_tokens
    if running > budget:
        for item in analyzed:
            if running <= budget:
                break
            prune_candidates.append({"name": item["name"], "approx_tokens": item["approx_tokens"]})
            running -= item["approx_tokens"]

    return {
        "token_budget": budget,
        "total_tokens": total_tokens,
        "headroom_tokens": budget - total_tokens,
        "utilization_pct": utilization,
        "over_budget": total_tokens > budget,
        "prune_candidates": prune_candidates,
    }


def _tool_check_naming_conventions(args: dict[str, Any]) -> dict[str, Any]:
    tools = args.get("tools")
    if not isinstance(tools, list):
        raise ValueError("'tools' must be a list.")
    max_len = max(8, int(args.get("max_name_len", 40)))
    names = [str(t.get("name") or "").strip() if isinstance(t, dict) else str(t).strip() for t in tools]
    counts = Counter(names)
    duplicates = sorted(name for name, cnt in counts.items() if name and cnt > 1)
    violations: list[dict[str, Any]] = []
    verb_prefixes: Counter[str] = Counter()

    for name in names:
        if not name:
            violations.append({"name": name, "issue": "empty_name"})
            continue
        if not _SNAKE_RE.match(name):
            violations.append({"name": name, "issue": "not_snake_case"})
        if len(name) > max_len:
            violations.append({"name": name, "issue": f"exceeds_max_len:{len(name)}"})
        if "_" in name:
            verb_prefixes[name.split("_", 1)[0]] += 1

    return {
        "duplicate_names": duplicates,
        "violations": violations,
        "top_prefixes": dict(verb_prefixes.most_common(10)),
        "summary": {
            "total_names": len(names),
            "unique_names": len(counts),
            "duplicate_count": len(duplicates),
            "violation_count": len(violations),
        },
    }


def _tool_render_schema_stats_report(args: dict[str, Any]) -> dict[str, Any]:
    audit = _tool_audit_registry_schemas({"tools": args.get("tools")})
    naming = _tool_check_naming_conventions({"tools": args.get("tools")})
    budget = int(args.get("token_budget", 4000))
    ctx = _tool_estimate_context_budget({"tools": args.get("tools"), "token_budget": budget})
    title = str(args.get("title") or "MCP Tool Schema Stats Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Tools analyzed: **{audit['summary']['tool_count']}** | Total tokens: **{audit['summary']['total_tokens']}** (budget `{budget}`, **{ctx['utilization_pct']}%**)",
        f"- Max depth: **{audit['summary']['max_depth']}** | Avg required ratio: **{audit['summary']['avg_required_ratio']}**",
        f"- Hotspots: **{audit['summary']['hotspot_count']}** | Naming violations: **{naming['summary']['violation_count']}**",
        "",
        "## Complexity Hotspots",
        "",
    ]
    if audit["hotspots"]:
        for hs in audit["hotspots"][:10]:
            lines.append(f"- `{hs['name']}` (score `{hs['complexity_score']}`): {', '.join(hs['flags'])}")
    else:
        lines.append("- No tool schemas exceeded complexity thresholds.")
    return {
        "markdown": "\n".join(lines) + "\n",
        "summary": audit["summary"],
        "over_budget": ctx["over_budget"],
    }


_DISPATCH = {
    "analyze_tool_schema": _tool_analyze_tool_schema,
    "audit_registry_schemas": _tool_audit_registry_schemas,
    "estimate_context_budget": _tool_estimate_context_budget,
    "check_naming_conventions": _tool_check_naming_conventions,
    "render_schema_stats_report": _tool_render_schema_stats_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="tool-schema-stats")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
