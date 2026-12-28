"""Pure-Python AST dataclass/TypedDict/Enum schema differ (superai-py-dataclass-diff)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-dataclass-diff"

_ENUM_BASES = frozenset({"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_schemas",
        "description": "Extract dataclass, TypedDict, and Enum models from Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "diff_schemas",
        "description": "Compare v1 and v2 Python model definitions for breaking vs compatible changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "check_schema_compat",
        "description": "Return a CI-ready pass/fail compatibility verdict across two schema revisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "diff_enum_variants",
        "description": "Diff Enum variant additions, removals, and value reassignments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "format_schema_report",
        "description": "Render a Markdown migration report summarizing schema changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
            },
            "required": ["old_source", "new_source"],
        },
    },
]


def _decorator_name(dec: ast.expr) -> str:
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return ""


def _base_names(cls_node: ast.ClassDef) -> set[str]:
    names: set[str] = set()
    for base in cls_node.bases:
        if isinstance(base, ast.Name):
            names.add(base.id)
        elif isinstance(base, ast.Attribute):
            names.add(base.attr)
    return names


def _classify_model(cls_node: ast.ClassDef) -> str | None:
    if any(_decorator_name(d) == "dataclass" for d in cls_node.decorator_list):
        return "dataclass"
    bases = _base_names(cls_node)
    if "TypedDict" in bases:
        return "typeddict"
    if bases & _ENUM_BASES:
        return "enum"
    return None


def _extract_dataclass_opts(cls_node: ast.ClassDef) -> dict[str, bool]:
    opts = {"frozen": False, "slots": False}
    for dec in cls_node.decorator_list:
        if isinstance(dec, ast.Call) and _decorator_name(dec) == "dataclass":
            for kw in dec.keywords:
                if kw.arg in opts and isinstance(kw.value, ast.Constant):
                    opts[kw.arg] = bool(kw.value.value)
    return opts


def extract_schemas(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    models: dict[str, dict[str, Any]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        kind = _classify_model(node)
        if kind is None:
            continue
        if kind == "enum":
            members: dict[str, str] = {}
            for item in node.body:
                if isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name):
                    members[item.targets[0].id] = ast.unparse(item.value)
            models[node.name] = {"kind": "enum", "members": members}
        else:
            fields: dict[str, dict[str, Any]] = {}
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    fname = item.target.id
                    has_default = item.value is not None
                    fields[fname] = {
                        "type": ast.unparse(item.annotation),
                        "has_default": has_default,
                        "default": ast.unparse(item.value) if item.value is not None else None,
                    }
            info: dict[str, Any] = {"kind": kind, "fields": fields}
            if kind == "dataclass":
                info["options"] = _extract_dataclass_opts(node)
            models[node.name] = info
    return {"model_count": len(models), "models": models}


def diff_schemas(old_source: str, new_source: str) -> dict[str, Any]:
    old_models = extract_schemas(old_source)["models"]
    new_models = extract_schemas(new_source)["models"]
    breaking: list[dict[str, Any]] = []
    compatible: list[dict[str, Any]] = []

    for name in sorted(set(old_models) - set(new_models)):
        breaking.append({"kind": "model_removed", "symbol": name, "detail": f"Model '{name}' removed."})
    for name in sorted(set(new_models) - set(old_models)):
        compatible.append({"kind": "model_added", "symbol": name, "detail": f"Model '{name}' added."})

    for name in sorted(set(old_models) & set(new_models)):
        om = old_models[name]
        nm = new_models[name]
        if om["kind"] != nm["kind"]:
            breaking.append({
                "kind": "model_kind_changed",
                "symbol": name,
                "detail": f"Kind changed {om['kind']} -> {nm['kind']}.",
            })
            continue
        if om["kind"] == "enum":
            old_mem = om["members"]
            new_mem = nm["members"]
            for var in sorted(set(old_mem) - set(new_mem)):
                breaking.append({"kind": "enum_variant_removed", "symbol": f"{name}.{var}", "detail": f"Variant '{var}' removed."})
            for var in sorted(set(new_mem) - set(old_mem)):
                compatible.append({"kind": "enum_variant_added", "symbol": f"{name}.{var}", "detail": f"Variant '{var}' added."})
            for var in sorted(set(old_mem) & set(new_mem)):
                if old_mem[var] != new_mem[var]:
                    breaking.append({
                        "kind": "enum_value_changed",
                        "symbol": f"{name}.{var}",
                        "detail": f"Value changed {old_mem[var]} -> {new_mem[var]}.",
                    })
        else:
            old_f = om["fields"]
            new_f = nm["fields"]
            for fname in sorted(set(old_f) - set(new_f)):
                breaking.append({"kind": "field_removed", "symbol": f"{name}.{fname}", "detail": f"Field '{fname}' removed."})
            for fname in sorted(set(new_f) - set(old_f)):
                if new_f[fname]["has_default"]:
                    compatible.append({"kind": "optional_field_added", "symbol": f"{name}.{fname}", "detail": f"Optional field '{fname}' added."})
                else:
                    breaking.append({"kind": "required_field_added", "symbol": f"{name}.{fname}", "detail": f"Required field '{fname}' added."})
            for fname in sorted(set(old_f) & set(new_f)):
                of, nf = old_f[fname], new_f[fname]
                if of["type"] != nf["type"]:
                    breaking.append({
                        "kind": "field_type_changed",
                        "symbol": f"{name}.{fname}",
                        "detail": f"Type changed {of['type']} -> {nf['type']}.",
                    })
                if of["has_default"] and not nf["has_default"]:
                    breaking.append({
                        "kind": "field_default_removed",
                        "symbol": f"{name}.{fname}",
                        "detail": f"Default removed from '{fname}'.",
                    })
                elif of["has_default"] and nf["has_default"] and of["default"] != nf["default"]:
                    compatible.append({
                        "kind": "field_default_changed",
                        "symbol": f"{name}.{fname}",
                        "detail": f"Default changed {of['default']} -> {nf['default']}.",
                    })
            if om["kind"] == "dataclass":
                if not om["options"]["frozen"] and nm["options"]["frozen"]:
                    breaking.append({"kind": "made_frozen", "symbol": name, "detail": f"Dataclass '{name}' became frozen=True."})

    return {
        "compatible": len(breaking) == 0,
        "breaking_count": len(breaking),
        "compatible_count": len(compatible),
        "breaking": breaking,
        "compatible_changes": compatible,
    }


def check_schema_compat(old_source: str, new_source: str) -> dict[str, Any]:
    diff = diff_schemas(old_source, new_source)
    return {
        "compatible": diff["compatible"],
        "breaking_count": diff["breaking_count"],
        "breaking_symbols": sorted({item["symbol"] for item in diff["breaking"]}),
    }


def diff_enum_variants(old_source: str, new_source: str) -> dict[str, Any]:
    diff = diff_schemas(old_source, new_source)
    br = [b for b in diff["breaking"] if b["kind"].startswith("enum_")]
    cm = [c for c in diff["compatible_changes"] if c["kind"].startswith("enum_")]
    return {
        "breaking_count": len(br),
        "added_count": len(cm),
        "breaking": br,
        "added": cm,
    }


def format_schema_report(old_source: str, new_source: str) -> dict[str, Any]:
    diff = diff_schemas(old_source, new_source)
    verdict = "COMPATIBLE" if diff["compatible"] else "BREAKING"
    lines = [f"## Schema Diff Report ({verdict})", ""]
    if diff["breaking"]:
        lines.append("### Breaking Changes")
        for item in diff["breaking"]:
            lines.append(f"- `{item['symbol']}` ({item['kind']}): {item['detail']}")
        lines.append("")
    if diff["compatible_changes"]:
        lines.append("### Compatible Changes")
        for item in diff["compatible_changes"]:
            lines.append(f"- `{item['symbol']}` ({item['kind']}): {item['detail']}")
        lines.append("")
    if not diff["breaking"] and not diff["compatible_changes"]:
        lines.append("No schema changes detected.")
    return {"compatible": diff["compatible"], "markdown": "\n".join(lines).strip()}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "extract_schemas":
            result = extract_schemas(source=params["source"])
        elif name == "diff_schemas":
            result = diff_schemas(old_source=params["old_source"], new_source=params["new_source"])
        elif name == "check_schema_compat":
            result = check_schema_compat(old_source=params["old_source"], new_source=params["new_source"])
        elif name == "diff_enum_variants":
            result = diff_enum_variants(old_source=params["old_source"], new_source=params["new_source"])
        elif name == "format_schema_report":
            result = format_schema_report(old_source=params["old_source"], new_source=params["new_source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Dataclass & Schema Differ CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
