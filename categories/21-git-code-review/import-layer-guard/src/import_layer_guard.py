"""Clean-Architecture Layer Import Boundary Guard (import-layer-guard).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Path-based architectural layer inference and custom mapping support
- Allowed/forbidden layer import boundary enforcement
- NxN cross-layer dependency matrix builder
- Mermaid flowchart renderer highlighting boundary violations
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-import-layer-guard"

DEFAULT_LAYER_RULES: dict[str, list[str]] = {
    "shared": ["shared"],
    "domain": ["domain", "shared"],
    "application": ["application", "domain", "shared"],
    "infra": ["infra", "domain", "shared"],
    "api": ["api", "application", "domain", "shared"],
}

_LAYER_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("domain", ("domain", "models", "entities", "core")),
    ("application", ("application", "app", "services", "usecases")),
    ("infra", ("infra", "infrastructure", "adapters", "db", "repo", "storage")),
    ("api", ("api", "web", "routes", "handlers", "controllers", "cli")),
    ("shared", ("shared", "common", "utils", "types")),
)


def _norm_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _mod_name(path: str) -> str:
    norm = _norm_path(path)
    if norm.endswith("/__init__.py"):
        norm = norm[:-12]
    elif norm.endswith(".py"):
        norm = norm[:-3]
    return norm.replace("/", ".")


def _infer_layer(path: str) -> str:
    parts = [p.lower() for p in _norm_path(path).split("/")]
    for layer, tokens in _LAYER_HINTS:
        if any(tok in parts for tok in tokens):
            return layer
    return "unassigned"


def suggest_layer_mapping(paths: list[str]) -> dict[str, Any]:
    """Infer candidate architectural layers from file paths."""
    if not isinstance(paths, list):
        raise ValueError("'paths' must be a list of file paths.")
    mapping: dict[str, str] = {}
    grouped: dict[str, list[str]] = {}
    for raw in paths:
        norm = _norm_path(raw)
        layer = _infer_layer(norm)
        mapping[norm] = layer
        grouped.setdefault(layer, []).append(norm)
    for k in grouped:
        grouped[k].sort()
    return {
        "file_count": len(mapping),
        "mapping": mapping,
        "by_layer": grouped,
        "unassigned": grouped.get("unassigned", []),
    }


def _extract_edges(
    modules: dict[str, str],
    layer_map: dict[str, str] | None = None,
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    if not isinstance(modules, dict) or not modules:
        raise ValueError("'modules' must be a non-empty mapping of path -> Python source.")

    norm_mods = {_norm_path(k): str(v) for k, v in modules.items()}
    mod_to_file = {_mod_name(p): p for p in norm_mods}
    explicit = {_norm_path(k): str(v) for k, v in (layer_map or {}).items()}
    layers = {p: explicit.get(p, _infer_layer(p)) for p in sorted(norm_mods)}

    edges: list[dict[str, Any]] = []
    for fpath, source in sorted(norm_mods.items()):
        try:
            tree = ast.parse(source, filename=fpath)
        except SyntaxError as exc:
            raise ValueError(f"Syntax error in '{fpath}' at line {exc.lineno}: {exc.msg}") from exc
        pkg_parts = _mod_name(fpath).split(".")[:-1]

        for node in ast.walk(tree):
            candidates: list[str] = []
            if isinstance(node, ast.Import):
                candidates = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level > 0:
                    trim = node.level - 1
                    prefix = pkg_parts[: len(pkg_parts) - trim] if trim <= len(pkg_parts) else []
                    full = ".".join(prefix + ([base] if base else []))
                else:
                    full = base
                if full:
                    candidates.append(full)
                for alias in node.names:
                    if alias.name != "*":
                        candidates.append(f"{full}.{alias.name}" if full else alias.name)
            else:
                continue

            for cand in candidates:
                tgt = mod_to_file.get(cand)
                if tgt is None and "." in cand:
                    tgt = mod_to_file.get(cand.rsplit(".", 1)[0])
                if tgt and tgt != fpath:
                    edges.append(
                        {
                            "from_file": fpath,
                            "to_file": tgt,
                            "from_layer": layers[fpath],
                            "to_layer": layers[tgt],
                            "line": getattr(node, "lineno", 1),
                            "import_expr": cand,
                        }
                    )
    return layers, edges


def check_layer_boundaries(
    modules: dict[str, str],
    allowed_rules: dict[str, list[str]] | None = None,
    layer_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Enforce allowed cross-layer import rules and list all boundary violations."""
    rules = allowed_rules if allowed_rules is not None else DEFAULT_LAYER_RULES
    layers, edges = _extract_edges(modules, layer_map=layer_map)

    violations: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    for edge in edges:
        src_l = edge["from_layer"]
        dst_l = edge["to_layer"]
        if src_l == "unassigned" or dst_l == "unassigned":
            continue
        allowed = rules.get(src_l)
        if allowed is not None and dst_l not in allowed:
            key = (edge["from_file"], edge["to_file"], edge["line"])
            if key not in seen:
                seen.add(key)
                violations.append(
                    {
                        **edge,
                        "rule": f"{src_l} -> {dst_l} forbidden (allowed: {allowed})",
                    }
                )

    return {
        "passed": len(violations) == 0,
        "module_count": len(layers),
        "edge_count": len(edges),
        "violation_count": len(violations),
        "layers": layers,
        "violations": violations,
    }


def build_layer_matrix(
    modules: dict[str, str],
    layer_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build an NxN cross-layer dependency count matrix."""
    layers, edges = _extract_edges(modules, layer_map=layer_map)
    all_layers = sorted(set(layers.values()))
    matrix: dict[str, dict[str, int]] = {sl: {dl: 0 for dl in all_layers} for sl in all_layers}
    for edge in edges:
        matrix[edge["from_layer"]][edge["to_layer"]] += 1
    return {
        "layers": all_layers,
        "edge_count": len(edges),
        "matrix": matrix,
    }


def render_layer_mermaid(
    modules: dict[str, str],
    allowed_rules: dict[str, list[str]] | None = None,
    layer_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Render a Mermaid layer flowchart highlighting illegal cross-layer edges."""
    check = check_layer_boundaries(modules, allowed_rules=allowed_rules, layer_map=layer_map)
    mat = build_layer_matrix(modules, layer_map=layer_map)
    bad_pairs = {(v["from_layer"], v["to_layer"]) for v in check["violations"]}

    lines = ["flowchart LR"]
    for layer in mat["layers"]:
        lines.append(f'  L_{layer}["{layer}"]')
    for src_l, targets in mat["matrix"].items():
        for dst_l, count in targets.items():
            if count <= 0 or src_l == dst_l:
                continue
            arrow = "==>" if (src_l, dst_l) in bad_pairs else "-->"
            label = f"|{count} VIOLATION|" if (src_l, dst_l) in bad_pairs else f"|{count}|"
            lines.append(f"  L_{src_l} {arrow}{label} L_{dst_l}")

    return {
        "passed": check["passed"],
        "violation_count": check["violation_count"],
        "mermaid": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_layer_boundaries",
        "description": "Audit Python modules against clean-architecture layer import rules via AST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "object"},
                "allowed_rules": {"type": ["object", "null"]},
                "layer_map": {"type": ["object", "null"]},
            },
            "required": ["modules"],
        },
    },
    {
        "name": "build_layer_matrix",
        "description": "Summarize cross-layer import counts as an NxN matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "object"},
                "layer_map": {"type": ["object", "null"]},
            },
            "required": ["modules"],
        },
    },
    {
        "name": "suggest_layer_mapping",
        "description": "Infer candidate architectural layers from repository file paths.",
        "inputSchema": {
            "type": "object",
            "properties": {"paths": {"type": "array", "items": {"type": "string"}}},
            "required": ["paths"],
        },
    },
    {
        "name": "render_layer_mermaid",
        "description": "Render a Mermaid flowchart highlighting illegal cross-layer imports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {"type": "object"},
                "allowed_rules": {"type": ["object", "null"]},
                "layer_map": {"type": ["object", "null"]},
            },
            "required": ["modules"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "check_layer_boundaries":
        return check_layer_boundaries(
            modules=args["modules"],
            allowed_rules=args.get("allowed_rules"),
            layer_map=args.get("layer_map"),
        )
    if name == "build_layer_matrix":
        return build_layer_matrix(modules=args["modules"], layer_map=args.get("layer_map"))
    if name == "suggest_layer_mapping":
        return suggest_layer_mapping(paths=args["paths"])
    if name == "render_layer_mermaid":
        return render_layer_mermaid(
            modules=args["modules"],
            allowed_rules=args.get("allowed_rules"),
            layer_map=args.get("layer_map"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Clean-Architecture Layer Import Boundary Guard MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
