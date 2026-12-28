"""MCP tool catalog contract differ, compatibility checker, rename detector, and report renderer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-contract-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_tool_catalogs",
        "description": "Diff two MCP tool catalog snapshots detecting added, removed, and breaking inputSchema changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog_v1": {"type": "array", "items": {"type": "object"}},
                "catalog_v2": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["catalog_v1", "catalog_v2"],
        },
    },
    {
        "name": "check_tool_compatibility",
        "description": "Check backward compatibility between two revisions of a single MCP tool definition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool_v1": {"type": "object"},
                "tool_v2": {"type": "object"},
            },
            "required": ["tool_v1", "tool_v2"],
        },
    },
    {
        "name": "detect_possible_renames",
        "description": "Detect removed/added tool pairs with high parameter-name overlap suggesting a rename.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog_v1": {"type": "array", "items": {"type": "object"}},
                "catalog_v2": {"type": "array", "items": {"type": "object"}},
                "min_similarity": {"type": "number", "default": 0.5},
            },
            "required": ["catalog_v1", "catalog_v2"],
        },
    },
    {
        "name": "render_contract_report_md",
        "description": "Render a Markdown contract-diff summary and SemVer release advice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog_v1": {"type": "array", "items": {"type": "object"}},
                "catalog_v2": {"type": "array", "items": {"type": "object"}},
                "label_v1": {"type": "string", "default": "v1"},
                "label_v2": {"type": "string", "default": "v2"},
            },
            "required": ["catalog_v1", "catalog_v2"],
        },
    },
]


def _index_catalog(catalog: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(catalog, list):
        raise ValueError(f"{label} must be a list of tool objects")
    out: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(catalog):
        if not isinstance(raw, dict):
            raise ValueError(f"{label}[{idx}] must be an object")
        name = str(raw.get("name", "")).strip()
        if not name:
            raise ValueError(f"{label}[{idx}] missing non-empty 'name'")
        out[name] = raw
    return out


def _compare_schemas(s1: dict[str, Any], s2: dict[str, Any]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    p1 = s1.get("properties", {}) if isinstance(s1.get("properties"), dict) else {}
    p2 = s2.get("properties", {}) if isinstance(s2.get("properties"), dict) else {}
    r1 = set(str(x) for x in s1.get("required", [])) if isinstance(s1.get("required"), list) else set()
    r2 = set(str(x) for x in s2.get("required", [])) if isinstance(s2.get("required"), list) else set()

    breaking: list[dict[str, str]] = []
    additive: list[dict[str, str]] = []

    for key in sorted(set(p1) - set(p2)):
        breaking.append({"param": key, "kind": "param_removed", "detail": "parameter dropped"})
    for key in sorted(set(p2) - set(p1)):
        if key in r2:
            breaking.append({"param": key, "kind": "new_required_param", "detail": "added as required"})
        else:
            additive.append({"param": key, "kind": "param_added_optional", "detail": "added as optional"})

    for key in sorted(set(p1) & set(p2)):
        a = p1[key] if isinstance(p1[key], dict) else {}
        b = p2[key] if isinstance(p2[key], dict) else {}
        if a.get("type") != b.get("type"):
            breaking.append({"param": key, "kind": "type_changed", "detail": f"{a.get('type')} -> {b.get('type')}"})
        if key not in r1 and key in r2:
            breaking.append({"param": key, "kind": "became_required", "detail": "optional -> required"})
        elif key in r1 and key not in r2:
            additive.append({"param": key, "kind": "became_optional", "detail": "required -> optional"})

        e1 = a.get("enum")
        e2 = b.get("enum")
        if isinstance(e1, list) and isinstance(e2, list):
            removed_e = [v for v in e1 if v not in e2]
            added_e = [v for v in e2 if v not in e1]
            if removed_e:
                breaking.append({"param": key, "kind": "enum_removed", "detail": str(removed_e)})
            if added_e:
                additive.append({"param": key, "kind": "enum_added", "detail": str(added_e)})

        for bound, mode in (("minimum", "gt"), ("minLength", "gt"), ("maximum", "lt"), ("maxLength", "lt")):
            if bound in a and bound in b:
                va, vb = float(a[bound]), float(b[bound])
                if (mode == "gt" and vb > va) or (mode == "lt" and vb < va):
                    breaking.append({"param": key, "kind": "bound_tightened", "detail": f"{bound}: {va} -> {vb}"})

    if not s1.get("additionalProperties", True) and s2.get("additionalProperties", True):
        additive.append({"param": "*", "kind": "additional_props_relaxed", "detail": "false -> true"})
    elif s1.get("additionalProperties", True) and s2.get("additionalProperties") is False:
        breaking.append({"param": "*", "kind": "additional_props_restricted", "detail": "true -> false"})
    return breaking, additive


def check_tool_compatibility(tool_v1: dict[str, Any], tool_v2: dict[str, Any]) -> dict[str, Any]:
    """Compare two versions of a single MCP tool contract."""
    if not isinstance(tool_v1, dict) or not isinstance(tool_v2, dict):
        raise ValueError("tool_v1 and tool_v2 must be JSON objects")
    s1 = tool_v1.get("inputSchema", {}) if isinstance(tool_v1.get("inputSchema"), dict) else {}
    s2 = tool_v2.get("inputSchema", {}) if isinstance(tool_v2.get("inputSchema"), dict) else {}
    breaking, additive = _compare_schemas(s1, s2)
    desc_changed = str(tool_v1.get("description", "")) != str(tool_v2.get("description", ""))
    if breaking:
        bump = "major"
    elif additive:
        bump = "minor"
    else:
        bump = "patch"
    return {
        "plugin_id": PLUGIN_ID,
        "name": str(tool_v2.get("name", tool_v1.get("name", ""))),
        "compatible": len(breaking) == 0,
        "semver_bump": bump,
        "description_changed": desc_changed,
        "breaking_changes": breaking,
        "additive_changes": additive,
    }


def diff_tool_catalogs(
    catalog_v1: list[dict[str, Any]],
    catalog_v2: list[dict[str, Any]],
) -> dict[str, Any]:
    """Diff two complete MCP tool catalogs."""
    m1 = _index_catalog(catalog_v1, "catalog_v1")
    m2 = _index_catalog(catalog_v2, "catalog_v2")
    removed = sorted(set(m1) - set(m2))
    added = sorted(set(m2) - set(m1))
    modified: list[dict[str, Any]] = []
    breaking_total = len(removed)
    additive_total = len(added)

    for name in sorted(set(m1) & set(m2)):
        comp = check_tool_compatibility(m1[name], m2[name])
        if comp["breaking_changes"] or comp["additive_changes"] or comp["description_changed"]:
            modified.append(comp)
            breaking_total += len(comp["breaking_changes"])
            additive_total += len(comp["additive_changes"])

    semver = "major" if breaking_total > 0 else ("minor" if additive_total > 0 else "patch")
    return {
        "plugin_id": PLUGIN_ID,
        "v1_count": len(m1),
        "v2_count": len(m2),
        "semver_bump": semver,
        "backward_compatible": breaking_total == 0,
        "added_tools": added,
        "removed_tools": removed,
        "breaking_count": breaking_total,
        "additive_count": additive_total,
        "modified_tools": modified,
    }


def detect_possible_renames(
    catalog_v1: list[dict[str, Any]],
    catalog_v2: list[dict[str, Any]],
    min_similarity: float = 0.5,
) -> dict[str, Any]:
    """Match removed tools with newly added tools sharing similar input parameters."""
    m1 = _index_catalog(catalog_v1, "catalog_v1")
    m2 = _index_catalog(catalog_v2, "catalog_v2")
    removed = sorted(set(m1) - set(m2))
    added = sorted(set(m2) - set(m1))
    thresh = max(0.1, min(1.0, float(min_similarity)))
    matches: list[dict[str, Any]] = []

    for old_name in removed:
        p_old = set((m1[old_name].get("inputSchema") or {}).get("properties", {}).keys())
        for new_name in added:
            p_new = set((m2[new_name].get("inputSchema") or {}).get("properties", {}).keys())
            union = p_old | p_new
            sim = (len(p_old & p_new) / len(union)) if union else 0.0
            if sim >= thresh:
                matches.append({
                    "old_name": old_name,
                    "new_name": new_name,
                    "param_similarity": round(sim, 4),
                    "shared_params": sorted(p_old & p_new),
                })

    matches.sort(key=lambda r: (-r["param_similarity"], r["old_name"], r["new_name"]))
    return {
        "plugin_id": PLUGIN_ID,
        "candidate_count": len(matches),
        "candidates": matches,
    }


def render_contract_report_md(
    catalog_v1: list[dict[str, Any]],
    catalog_v2: list[dict[str, Any]],
    label_v1: str = "v1",
    label_v2: str = "v2",
) -> dict[str, Any]:
    """Render a concise Markdown diff report for an MCP catalog transition."""
    diff = diff_tool_catalogs(catalog_v1, catalog_v2)
    lines = [
        f"## MCP Contract Diff ({label_v1} -> {label_v2})",
        "",
        f"- Recommended SemVer bump: **{diff['semver_bump'].upper()}**",
        f"- Tools: {diff['v1_count']} -> {diff['v2_count']} (+{len(diff['added_tools'])} / -{len(diff['removed_tools'])})",
        f"- Breaking findings: {diff['breaking_count']} | Additive findings: {diff['additive_count']}",
    ]
    if diff["removed_tools"]:
        lines.append(f"- Removed tools: {', '.join(f'`{t}`' for t in diff['removed_tools'])}")
    if diff["added_tools"]:
        lines.append(f"- Added tools: {', '.join(f'`{t}`' for t in diff['added_tools'])}")
    return {
        "plugin_id": PLUGIN_ID,
        "semver_bump": diff["semver_bump"],
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "diff_tool_catalogs":
        return diff_tool_catalogs(catalog_v1=args["catalog_v1"], catalog_v2=args["catalog_v2"])
    if name == "check_tool_compatibility":
        return check_tool_compatibility(tool_v1=args["tool_v1"], tool_v2=args["tool_v2"])
    if name == "detect_possible_renames":
        return detect_possible_renames(
            catalog_v1=args["catalog_v1"],
            catalog_v2=args["catalog_v2"],
            min_similarity=float(args.get("min_similarity", 0.5)),
        )
    if name == "render_contract_report_md":
        return render_contract_report_md(
            catalog_v1=args["catalog_v1"],
            catalog_v2=args["catalog_v2"],
            label_v1=str(args.get("label_v1", "v1")),
            label_v2=str(args.get("label_v2", "v2")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="MCP Tool Contract Diff & Compatibility QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
