"""Pure-stdlib AST circular-import remediation planner and minimal cut-edge solver."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-py-circ-import-fix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_remediation",
        "description": "Compute minimal cut edges and usage-aware refactor patches for circular Python imports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object", "description": "Mapping of relative file path to Python source code."},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_init_cycles",
        "description": "Isolate circular imports flowing through __init__.py re-exports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "compute_cut_set",
        "description": "Compute a greedy minimal feedback-arc cut set breaking all circular imports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "classify_edge_usage",
        "description": "Classify whether imported symbols in a file are annotation-only or runtime-used.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "simulate_fix",
        "description": "Verify whether removing specified [source, target] edges produces an acyclic DAG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "remove_edges": {"type": "array", "description": "List of [source_mod, target_mod] pairs."},
            },
            "required": ["files", "remove_edges"],
        },
    },
]


def _normalize_files(files: Any) -> dict[str, str]:
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty mapping of path to source")
    out: dict[str, str] = {}
    for k, v in files.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise ValueError("Each entry in files must map string path to string source")
        out[k.replace("\\", "/").lstrip("./")] = v
    return out


def _path_to_mod(path: str) -> str:
    clean = path.replace("\\", "/").lstrip("./")
    if clean.endswith(".py"):
        clean = clean[:-3]
    parts = [p for p in clean.split("/") if p]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else "__root__"


def _parse(src: str, path: str) -> ast.Module:
    try:
        return ast.parse(src, filename=path)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in {path} at line {exc.lineno}: {exc.msg}") from exc


def _resolve_rel(cur_mod: str, is_init: bool, level: int, module: str | None) -> str:
    parts = cur_mod.split(".") if cur_mod and cur_mod != "__root__" else []
    base = parts if is_init else parts[:-1]
    up = max(0, level - 1)
    base = base[:-up] if up and up <= len(base) else ([] if up else base)
    if module:
        base.extend(module.split("."))
    return ".".join(base)


def _match_mod(raw: str, mods: set[str]) -> str | None:
    if raw in mods:
        return raw
    parts = raw.split(".")
    for cut in range(len(parts) - 1, 0, -1):
        pref = ".".join(parts[:cut])
        if pref in mods:
            return pref
    return None


def classify_edge_usage(source: str) -> dict[str, Any]:
    """Classify top-level imported bindings as annotation_only, runtime, or unused."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = _parse(source, "<string>")
    bindings: dict[str, dict[str, Any]] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            for a in stmt.names:
                b = a.asname or a.name.split(".", 1)[0]
                bindings[b] = {"symbol": b, "module": a.name, "line": stmt.lineno}
        elif isinstance(stmt, ast.ImportFrom) and stmt.module != "__future__":
            for a in stmt.names:
                if a.name != "*":
                    b = a.asname or a.name
                    bindings[b] = {"symbol": b, "module": stmt.module or ".", "line": stmt.lineno}

    ann_nodes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for arg in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                if arg.annotation:
                    for sub in ast.walk(arg.annotation):
                        ann_nodes.add(id(sub))
            if node.returns:
                for sub in ast.walk(node.returns):
                    ann_nodes.add(id(sub))
        elif isinstance(node, ast.AnnAssign) and node.annotation:
            for sub in ast.walk(node.annotation):
                ann_nodes.add(id(sub))

    ann_used: set[str] = set()
    runtime_used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in bindings:
            if id(node) in ann_nodes:
                ann_used.add(node.id)
            else:
                runtime_used.add(node.id)

    items: list[dict[str, Any]] = []
    for name, meta in sorted(bindings.items(), key=lambda kv: kv[1]["line"]):
        if name in runtime_used:
            usage = "runtime"
        elif name in ann_used:
            usage = "annotation_only"
        else:
            usage = "unused"
        items.append({**meta, "usage": usage})
    return {"binding_count": len(items), "bindings": items}


def _build_graph(files: dict[str, str]) -> tuple[dict[str, str], list[dict[str, Any]], dict[str, set[str]]]:
    mapping = _normalize_files(files)
    mod_to_path: dict[str, str] = {}
    path_to_mod: dict[str, str] = {}
    for p in sorted(mapping):
        m = _path_to_mod(p)
        mod_to_path[m] = p
        path_to_mod[p] = m
    mods = set(mod_to_path)
    edges: list[dict[str, Any]] = []
    adj: dict[str, set[str]] = {m: set() for m in mods}

    for path, src in sorted(mapping.items()):
        src_mod = path_to_mod[path]
        is_init = path.endswith("/__init__.py") or path == "__init__.py"
        tree = _parse(src, path)
        usage_map = {b["symbol"]: b["usage"] for b in classify_edge_usage(src)["bindings"]}
        for stmt in tree.body:
            if isinstance(stmt, ast.Import):
                for a in stmt.names:
                    tgt = _match_mod(a.name, mods)
                    if tgt and tgt != src_mod:
                        sym = a.asname or a.name.split(".", 1)[0]
                        edges.append({"source": src_mod, "target": tgt, "symbol": sym, "line": stmt.lineno, "is_init": is_init, "usage": usage_map.get(sym, "runtime")})
                        adj[src_mod].add(tgt)
            elif isinstance(stmt, ast.ImportFrom) and stmt.module != "__future__":
                base = _resolve_rel(src_mod, is_init, stmt.level, stmt.module) if stmt.level else (stmt.module or "")
                for a in stmt.names:
                    cand = f"{base}.{a.name}" if base and a.name != "*" else base
                    tgt = _match_mod(cand, mods) or _match_mod(base, mods)
                    if tgt and tgt != src_mod:
                        sym = a.asname or a.name
                        edges.append({"source": src_mod, "target": tgt, "symbol": sym, "line": stmt.lineno, "is_init": is_init, "usage": usage_map.get(sym, "runtime")})
                        adj[src_mod].add(tgt)
    return mod_to_path, edges, adj


def _tarjan_cycles(nodes: list[str], adj: dict[str, set[str]]) -> list[list[str]]:
    idx = 0
    indices: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    comps: list[list[str]] = []

    def visit(v: str) -> None:
        nonlocal idx
        indices[v] = low[v] = idx
        idx += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(adj.get(v, set())):
            if w not in indices:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], indices[w])
        if low[v] == indices[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                comps.append(sorted(comp))

    for n in sorted(nodes):
        if n not in indices:
            visit(n)
    return comps


def find_init_cycles(files: dict[str, str]) -> dict[str, Any]:
    """Identify circular import components involving __init__.py re-exports."""
    mod_to_path, edges, adj = _build_graph(files)
    comps = _tarjan_cycles(list(mod_to_path), adj)
    init_cycles: list[dict[str, Any]] = []
    for comp in comps:
        comp_set = set(comp)
        init_edges = [e for e in edges if e["is_init"] and e["source"] in comp_set and e["target"] in comp_set]
        if init_edges:
            init_cycles.append({"modules": comp, "init_edges": init_edges})
    return {"init_cycle_count": len(init_cycles), "init_cycles": init_cycles}


def _compute_cut_internal(nodes: list[str], edges: list[dict[str, Any]], adj: dict[str, set[str]]) -> list[dict[str, Any]]:
    work_adj: dict[str, set[str]] = {k: set(v) for k, v in adj.items()}
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in edges:
        grouped[(e["source"], e["target"])].append(e)

    cuts: list[dict[str, Any]] = []
    while True:
        comps = _tarjan_cycles(nodes, work_adj)
        if not comps:
            break
        comp_set = set(comps[0])
        candidates: list[tuple[float, str, str]] = []
        for (src, tgt), items in grouped.items():
            if src in comp_set and tgt in comp_set and tgt in work_adj.get(src, set()):
                # Prefer cutting unused, annotation_only, or __init__ re-export edges first.
                usages = {i["usage"] for i in items}
                if usages <= {"unused"}:
                    cost = 0.2
                elif usages <= {"annotation_only", "unused"}:
                    cost = 0.5
                elif any(i["is_init"] for i in items):
                    cost = 0.8
                else:
                    cost = 1.0 + 0.1 * len(items)
                candidates.append((cost, src, tgt))
        candidates.sort()
        _, s_cut, t_cut = candidates[0]
        work_adj[s_cut].remove(t_cut)
        items = grouped[(s_cut, t_cut)]
        usages = {i["usage"] for i in items}
        if usages <= {"unused"}:
            strategy = "remove_unused_import"
            snippet = f"# Remove unused import of '{t_cut}' in '{s_cut}'"
        elif usages <= {"annotation_only", "unused"}:
            strategy = "move_to_type_checking"
            snippet = f"from __future__ import annotations\nfrom typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import {t_cut}"
        elif any(i["is_init"] for i in items):
            strategy = "defer_init_reexport"
            snippet = f"# Move '{t_cut}' import out of {s_cut}/__init__.py or use module __getattr__"
        else:
            strategy = "lazy_local_import_or_protocol"
            snippet = f"def _helper():\n    import {t_cut}  # deferred import"
        cuts.append({
            "source": s_cut,
            "target": t_cut,
            "lines": [i["line"] for i in items],
            "strategy": strategy,
            "patch_preview": snippet,
        })
    return cuts


def compute_cut_set(files: dict[str, str]) -> dict[str, Any]:
    """Compute a minimal cut-edge set breaking all import cycles."""
    mod_to_path, edges, adj = _build_graph(files)
    cuts = _compute_cut_internal(list(mod_to_path), edges, adj)
    return {"cut_count": len(cuts), "cut_edges": cuts}


def simulate_fix(files: dict[str, str], remove_edges: list[list[str]]) -> dict[str, Any]:
    """Verify whether removing specified [source, target] edges yields a DAG."""
    if not isinstance(remove_edges, list):
        raise ValueError("remove_edges must be a list of [source, target] pairs")
    mod_to_path, _, adj = _build_graph(files)
    work_adj: dict[str, set[str]] = {k: set(v) for k, v in adj.items()}
    for pair in remove_edges:
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            work_adj.get(str(pair[0]), set()).discard(str(pair[1]))
    remaining = _tarjan_cycles(list(mod_to_path), work_adj)
    return {"is_acyclic": len(remaining) == 0, "remaining_cycle_count": len(remaining), "remaining_cycles": remaining}


def plan_remediation(files: dict[str, str]) -> dict[str, Any]:
    """Produce a complete circular-import remediation plan verified as acyclic."""
    mod_to_path, edges, adj = _build_graph(files)
    before_cycles = _tarjan_cycles(list(mod_to_path), adj)
    cuts = _compute_cut_internal(list(mod_to_path), edges, adj)
    sim = simulate_fix(files, [[c["source"], c["target"]] for c in cuts])
    return {
        "module_count": len(mod_to_path),
        "cycle_count_before": len(before_cycles),
        "cycles_before": before_cycles,
        "cut_count": len(cuts),
        "is_fix_acyclic": sim["is_acyclic"],
        "remediation_steps": cuts,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "plan_remediation":
            result = plan_remediation(payload["files"])
        elif name == "find_init_cycles":
            result = find_init_cycles(payload["files"])
        elif name == "compute_cut_set":
            result = compute_cut_set(payload["files"])
        elif name == "classify_edge_usage":
            result = classify_edge_usage(payload["source"])
        elif name == "simulate_fix":
            result = simulate_fix(payload["files"], payload["remove_edges"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python circular-import remediation planner")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
