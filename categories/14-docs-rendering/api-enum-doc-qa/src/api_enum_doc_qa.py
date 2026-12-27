"""OpenAPI enum extraction, coverage/consistency auditor, differ, and doc generator."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-enum-doc-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_enums",
        "description": "Recursively extract all enum schema definitions from an OpenAPI spec or JSON Schema.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "audit_enum_quality",
        "description": "Audit enums for duplicates, case collisions, mixed casing, and undocumented values.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "diff_enum_versions",
        "description": "Compare enums across two OpenAPI specs flagging removed (breaking) and added values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"type": "object"},
                "new_spec": {"type": "object"},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "render_enum_docs_markdown",
        "description": "Render a Markdown enum reference table covering all discovered enums and descriptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["spec"],
        },
    },
]


def _classify_token_case(val: str) -> str:
    if re.match(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$", val):
        return "snake_lower"
    if re.match(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*$", val):
        return "screaming_snake"
    if re.match(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)+$", val):
        return "kebab_lower"
    if re.match(r"^[a-z][a-zA-Z0-9]*$", val):
        return "camel"
    if re.match(r"^[A-Z][a-zA-Z0-9]*$", val):
        return "pascal"
    return "mixed"


def _walk_enums(node: Any, path: str, found: list[dict[str, Any]], depth: int = 0) -> None:
    if depth > 12 or not isinstance(node, dict):
        return
    if "enum" in node and isinstance(node["enum"], list):
        raw_vals = node["enum"]
        desc_map = node.get("x-enum-descriptions") if isinstance(node.get("x-enum-descriptions"), dict) else {}
        found.append(
            {
                "path": path,
                "type": str(node.get("type") or "string"),
                "values": raw_vals,
                "description": str(node.get("description") or "").strip(),
                "value_descriptions": {str(k): str(v).strip() for k, v in desc_map.items()},
                "deprecated": bool(node.get("deprecated", False)),
            }
        )
    for key in ("properties", "schemas"):
        sub = node.get(key)
        if isinstance(sub, dict):
            for k, v in sub.items():
                _walk_enums(v, f"{path}.{key}.{k}", found, depth + 1)
    comps = node.get("components")
    if isinstance(comps, dict):
        _walk_enums(comps, f"{path}.components", found, depth + 1)
    if isinstance(node.get("items"), dict):
        _walk_enums(node["items"], f"{path}[]", found, depth + 1)


def extract_enums(spec: dict[str, Any]) -> dict[str, Any]:
    """Return all enum definitions found in an OpenAPI spec or JSON Schema."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    found: list[dict[str, Any]] = []
    _walk_enums(spec, "$", found)
    return {
        "enum_count": len(found),
        "enums": found,
    }


def audit_enum_quality(spec: dict[str, Any]) -> dict[str, Any]:
    """Check enum uniqueness, case consistency, documentation coverage, and size."""
    extracted = extract_enums(spec)
    issues: list[dict[str, str]] = []
    documented_slots = 0
    total_slots = 0

    for item in extracted["enums"]:
        path = item["path"]
        vals = item["values"]
        if not vals:
            issues.append({"path": path, "severity": "error", "code": "empty_enum", "message": "Enum defines no values"})
            continue
        if len(vals) == 1:
            issues.append({"path": path, "severity": "warning", "code": "single_value_enum", "message": f"Enum has only 1 value ({vals[0]!r}); consider const"})

        seen_exact: set[str] = set()
        seen_low: dict[str, str] = {}
        styles: Counter[str] = Counter()
        desc_text_low = item["description"].lower()
        vdescs = item["value_descriptions"]

        for v in vals:
            sv = str(v)
            total_slots += 1
            if sv in seen_exact:
                issues.append({"path": path, "severity": "error", "code": "duplicate_value", "message": f"Duplicate enum value '{sv}'"})
            seen_exact.add(sv)
            low = sv.lower()
            if low in seen_low and seen_low[low] != sv:
                issues.append({"path": path, "severity": "error", "code": "case_collision", "message": f"Case collision between '{seen_low[low]}' and '{sv}'"})
            seen_low[low] = sv
            if isinstance(v, str) and sv:
                styles[_classify_token_case(sv)] += 1

            has_doc = bool(vdescs.get(sv)) or (low in desc_text_low and len(desc_text_low) >= len(low))
            if has_doc:
                documented_slots += 1
            else:
                issues.append({"path": path, "severity": "warning", "code": "undocumented_value", "message": f"Enum value '{sv}' lacks description"})

        if len(styles) > 1:
            issues.append(
                {
                    "path": path,
                    "severity": "warning",
                    "code": "mixed_case_style",
                    "message": f"Enum mixes casing styles: {', '.join(sorted(styles))}",
                }
            )

    cov = round((documented_slots / total_slots) * 100.0, 1) if total_slots else 100.0
    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "enum_count": extracted["enum_count"],
        "doc_coverage_pct": cov,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def diff_enum_versions(old_spec: dict[str, Any], new_spec: dict[str, Any]) -> dict[str, Any]:
    """Compare enum value sets between two schema versions."""
    old_map = {e["path"]: {str(v) for v in e["values"]} for e in extract_enums(old_spec)["enums"]}
    new_map = {e["path"]: {str(v) for v in e["values"]} for e in extract_enums(new_spec)["enums"]}
    changes: list[dict[str, Any]] = []
    breaking = 0

    for path in sorted(set(old_map) | set(new_map)):
        if path in old_map and path not in new_map:
            changes.append({"path": path, "status": "removed_enum", "removed": sorted(old_map[path]), "added": []})
            breaking += 1
        elif path not in old_map and path in new_map:
            changes.append({"path": path, "status": "added_enum", "removed": [], "added": sorted(new_map[path])})
        else:
            rem = sorted(old_map[path] - new_map[path])
            add = sorted(new_map[path] - old_map[path])
            if rem or add:
                changes.append({"path": path, "status": "modified", "removed": rem, "added": add})
                breaking += len(rem)

    return {
        "change_count": len(changes),
        "breaking_count": breaking,
        "changes": changes,
    }


def render_enum_docs_markdown(spec: dict[str, Any], title: str = "API Enum Reference") -> dict[str, Any]:
    """Render Markdown reference tables for all discovered enums."""
    extracted = extract_enums(spec)
    audit = audit_enum_quality(spec)
    lines = [
        f"# {title}",
        "",
        f"- **Enums:** {extracted['enum_count']} | **Doc Coverage:** {audit['doc_coverage_pct']:.1f}% | **Errors:** {audit['error_count']}",
    ]
    for item in extracted["enums"]:
        lines.extend(["", f"## `{item['path']}`", ""])
        if item["description"]:
            lines.extend([item["description"], ""])
        lines.extend(["| Value | Description |", "| --- | --- |"])
        for v in item["values"]:
            sv = str(v)
            desc = item["value_descriptions"].get(sv, "_TBD_")
            lines.append(f"| `{sv}` | {desc} |")
    return {
        "enum_count": extracted["enum_count"],
        "doc_coverage_pct": audit["doc_coverage_pct"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "extract_enums":
        return extract_enums(args.get("spec", {}))
    if name == "audit_enum_quality":
        return audit_enum_quality(args.get("spec", {}))
    if name == "diff_enum_versions":
        return diff_enum_versions(args.get("old_spec", {}), args.get("new_spec", {}))
    if name == "render_enum_docs_markdown":
        return render_enum_docs_markdown(args.get("spec", {}), title=str(args.get("title", "API Enum Reference")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenAPI enum coverage auditor CLI")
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
