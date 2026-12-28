"""Pure-Python AST architectural layering checker (superai-py-import-layer)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-import-layer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_layer_rules",
        "description": "Validate module imports against ordered architecture layers and forbidden edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "string"}},
                "modules": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"module": {"type": "string"}, "source": {"type": "string"}},
                        "required": ["module", "source"],
                    },
                },
                "forbidden_edges": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "string"}},
                    "default": [],
                },
                "allow_same_layer": {"type": "boolean", "default": True},
            },
            "required": ["layers", "modules"],
        },
    },
    {
        "name": "build_layer_graph",
        "description": "Build resolved module-level and layer-level dependency graphs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "string"}},
                "modules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["layers", "modules"],
        },
    },
    {
        "name": "find_layer_violations",
        "description": "Return line-level import violations with remediation hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "string"}},
                "modules": {"type": "array", "items": {"type": "object"}},
                "forbidden_edges": {"type": "array", "default": []},
                "allow_same_layer": {"type": "boolean", "default": True},
            },
            "required": ["layers", "modules"],
        },
    },
    {
        "name": "render_layer_mermaid",
        "description": "Render a Mermaid flowchart LR distinguishing allowed and illegal layer edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "string"}},
                "modules": {"type": "array", "items": {"type": "object"}},
                "forbidden_edges": {"type": "array", "default": []},
                "allow_same_layer": {"type": "boolean", "default": True},
            },
            "required": ["layers", "modules"],
        },
    },
    {
        "name": "score_layer_coupling",
        "description": "Compute per-layer fan-in, fan-out, instability index, and compliance score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "string"}},
                "modules": {"type": "array", "items": {"type": "object"}},
                "forbidden_edges": {"type": "array", "default": []},
                "allow_same_layer": {"type": "boolean", "default": True},
            },
            "required": ["layers", "modules"],
        },
    },
]


def _validate_inputs(layers: list[str], modules: list[dict[str, Any]]) -> tuple[list[str], dict[str, int]]:
    if not isinstance(layers, list) or len(layers) < 2:
        raise ValueError("layers must be a list of at least 2 layer names")
    if not isinstance(modules, list) or not modules:
        raise ValueError("modules must be a non-empty list")
    cleaned = [str(layer).strip() for layer in layers if str(layer).strip()]
    if len(cleaned) != len(set(cleaned)):
        raise ValueError("layers must contain unique names")
    rank = {name: idx for idx, name in enumerate(cleaned)}
    return cleaned, rank


def _detect_layer(module_name: str, layers: list[str]) -> str | None:
    parts = [p for p in module_name.split(".") if p]
    for part in parts:
        if part in layers:
            return part
    return None


def _resolve_relative(current_module: str, level: int, target_mod: str | None) -> str:
    pkg_parts = current_module.split(".")[:-1]
    ascend = max(0, level - 1)
    if ascend > len(pkg_parts):
        base_parts: list[str] = []
    else:
        base_parts = pkg_parts[: len(pkg_parts) - ascend]
    if target_mod:
        base_parts.extend(p for p in target_mod.split(".") if p)
    return ".".join(base_parts)


def _extract_imports(module_name: str, source: str) -> list[dict[str, Any]]:
    tree = ast.parse(source)
    imports: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append({
                    "line": node.lineno,
                    "target": alias.name,
                    "raw": f"import {alias.name}",
                })
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                resolved = _resolve_relative(module_name, node.level, node.module)
                if not resolved and node.names:
                    for alias in node.names:
                        imports.append({
                            "line": node.lineno,
                            "target": alias.name,
                            "raw": f"from {'.' * node.level} import {alias.name}",
                        })
                else:
                    imports.append({
                        "line": node.lineno,
                        "target": resolved,
                        "raw": f"from {'.' * node.level}{node.module or ''} import ...",
                    })
            elif node.module:
                imports.append({
                    "line": node.lineno,
                    "target": node.module,
                    "raw": f"from {node.module} import ...",
                })
    imports.sort(key=lambda item: (item["line"], item["target"]))
    return imports


def _normalize_forbidden(forbidden_edges: list[list[str]] | None) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for pair in forbidden_edges or []:
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            out.add((str(pair[0]).strip(), str(pair[1]).strip()))
    return out


def _evaluate(
    layers: list[str],
    modules: list[dict[str, Any]],
    forbidden_edges: list[list[str]] | None = None,
    allow_same_layer: bool = True,
) -> dict[str, Any]:
    layer_list, rank = _validate_inputs(layers, modules)
    banned = _normalize_forbidden(forbidden_edges)
    module_edges: list[dict[str, Any]] = []
    layer_edge_counts: dict[tuple[str, str], int] = {}
    violations: list[dict[str, Any]] = []
    unclassified: list[str] = []

    for entry in modules:
        mod_name = str(entry.get("module", "")).strip()
        source = str(entry.get("source", ""))
        if not mod_name:
            raise ValueError("each module entry requires a non-empty 'module' name")
        src_layer = _detect_layer(mod_name, layer_list)
        if src_layer is None:
            unclassified.append(mod_name)
        for imp in _extract_imports(mod_name, source):
            dst_layer = _detect_layer(imp["target"], layer_list)
            if dst_layer is None:
                continue
            module_edges.append({
                "from_module": mod_name,
                "to_module": imp["target"],
                "from_layer": src_layer or "external",
                "to_layer": dst_layer,
                "line": imp["line"],
            })
            if src_layer is None:
                continue
            key = (src_layer, dst_layer)
            layer_edge_counts[key] = layer_edge_counts.get(key, 0) + 1
            reason = ""
            rule = ""
            if key in banned:
                rule = "LY002"
                reason = f"Explicitly forbidden import edge: {src_layer} -> {dst_layer}."
            elif rank[src_layer] > rank[dst_layer]:
                rule = "LY001"
                reason = f"Upward layer dependency violation: {src_layer} -> {dst_layer}."
            elif src_layer == dst_layer and not allow_same_layer:
                rule = "LY003"
                reason = f"Same-layer dependency disallowed: {src_layer} -> {dst_layer}."
            if rule:
                violations.append({
                    "rule": rule,
                    "severity": "high" if rule == "LY001" else "medium",
                    "from_module": mod_name,
                    "to_module": imp["target"],
                    "from_layer": src_layer,
                    "to_layer": dst_layer,
                    "line": imp["line"],
                    "statement": imp["raw"],
                    "message": reason,
                    "hint": f"Invert dependency via a protocol/interface in '{dst_layer}' or move shared types lower.",
                })

    violation_edges = {(v["from_layer"], v["to_layer"]) for v in violations}
    layer_edges = [
        {
            "from_layer": src,
            "to_layer": dst,
            "count": count,
            "violated": (src, dst) in violation_edges,
        }
        for (src, dst), count in sorted(layer_edge_counts.items())
    ]
    violations.sort(key=lambda v: (v["from_module"], v["line"], v["to_module"]))
    score = max(0, 100 - sum(15 if v["severity"] == "high" else 8 for v in violations))
    return {
        "layers": layer_list,
        "module_count": len(modules),
        "edge_count": len(module_edges),
        "violation_count": len(violations),
        "compliant": len(violations) == 0,
        "score": score,
        "unclassified_modules": sorted(unclassified),
        "layer_edges": layer_edges,
        "module_edges": module_edges,
        "violations": violations,
    }


def check_layer_rules(
    layers: list[str],
    modules: list[dict[str, Any]],
    forbidden_edges: list[list[str]] | None = None,
    allow_same_layer: bool = True,
) -> dict[str, Any]:
    return _evaluate(layers, modules, forbidden_edges, allow_same_layer)


def build_layer_graph(layers: list[str], modules: list[dict[str, Any]]) -> dict[str, Any]:
    data = _evaluate(layers, modules)
    return {
        "layers": data["layers"],
        "layer_edges": data["layer_edges"],
        "module_edges": data["module_edges"],
        "unclassified_modules": data["unclassified_modules"],
    }


def find_layer_violations(
    layers: list[str],
    modules: list[dict[str, Any]],
    forbidden_edges: list[list[str]] | None = None,
    allow_same_layer: bool = True,
) -> dict[str, Any]:
    data = _evaluate(layers, modules, forbidden_edges, allow_same_layer)
    return {
        "compliant": data["compliant"],
        "violation_count": data["violation_count"],
        "score": data["score"],
        "violations": data["violations"],
    }


def render_layer_mermaid(
    layers: list[str],
    modules: list[dict[str, Any]],
    forbidden_edges: list[list[str]] | None = None,
    allow_same_layer: bool = True,
) -> dict[str, Any]:
    data = _evaluate(layers, modules, forbidden_edges, allow_same_layer)
    lines = ["flowchart LR"]
    for idx, layer in enumerate(data["layers"]):
        lines.append(f'    L{idx}["{layer}"]')
    idx_map = {name: f"L{idx}" for idx, name in enumerate(data["layers"])}
    for edge in data["layer_edges"]:
        src = idx_map[edge["from_layer"]]
        dst = idx_map[edge["to_layer"]]
        label = f'{edge["count"]} violation' if edge["violated"] else f'{edge["count"]}'
        arrow = "-.->" if edge["violated"] else "-->"
        lines.append(f'    {src} {arrow}|"{label}"| {dst}')
    return {
        "violation_count": data["violation_count"],
        "mermaid": "\n".join(lines),
    }


def score_layer_coupling(
    layers: list[str],
    modules: list[dict[str, Any]],
    forbidden_edges: list[list[str]] | None = None,
    allow_same_layer: bool = True,
) -> dict[str, Any]:
    data = _evaluate(layers, modules, forbidden_edges, allow_same_layer)
    fan_in = {layer: 0 for layer in data["layers"]}
    fan_out = {layer: 0 for layer in data["layers"]}
    for edge in data["layer_edges"]:
        if edge["from_layer"] == edge["to_layer"]:
            continue
        fan_out[edge["from_layer"]] += edge["count"]
        fan_in[edge["to_layer"]] += edge["count"]
    metrics: list[dict[str, Any]] = []
    for layer in data["layers"]:
        total = fan_in[layer] + fan_out[layer]
        instability = round(fan_out[layer] / total, 2) if total else 0.0
        metrics.append({
            "layer": layer,
            "fan_in": fan_in[layer],
            "fan_out": fan_out[layer],
            "instability": instability,
        })
    return {
        "compliance_score": data["score"],
        "violation_count": data["violation_count"],
        "layers": metrics,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "check_layer_rules":
            result = check_layer_rules(
                layers=params["layers"],
                modules=params["modules"],
                forbidden_edges=params.get("forbidden_edges"),
                allow_same_layer=bool(params.get("allow_same_layer", True)),
            )
        elif name == "build_layer_graph":
            result = build_layer_graph(layers=params["layers"], modules=params["modules"])
        elif name == "find_layer_violations":
            result = find_layer_violations(
                layers=params["layers"],
                modules=params["modules"],
                forbidden_edges=params.get("forbidden_edges"),
                allow_same_layer=bool(params.get("allow_same_layer", True)),
            )
        elif name == "render_layer_mermaid":
            result = render_layer_mermaid(
                layers=params["layers"],
                modules=params["modules"],
                forbidden_edges=params.get("forbidden_edges"),
                allow_same_layer=bool(params.get("allow_same_layer", True)),
            )
        elif name == "score_layer_coupling":
            result = score_layer_coupling(
                layers=params["layers"],
                modules=params["modules"],
                forbidden_edges=params.get("forbidden_edges"),
                allow_same_layer=bool(params.get("allow_same_layer", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Import Layer Checker CLI")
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
