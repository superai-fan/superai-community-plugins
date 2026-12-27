"""Pure-stdlib Python AST module import graph builder and Tarjan SCC cycle detector."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-dep-graph-cycles"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_import_graph",
        "description": "Parse Python source maps via AST to build internal/external import nodes and edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object", "description": "Mapping of relative file path to Python source code."},
                "package_roots": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "detect_cycles",
        "description": "Run Tarjan SCC on the import graph to find circular dependencies and suggest break edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "include_type_checking": {"type": "boolean"},
                "include_lazy": {"type": "boolean"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "compute_metrics",
        "description": "Compute fan-in, fan-out, instability, blast radius, and topological layers per module.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "include_type_checking": {"type": "boolean"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "check_layering",
        "description": "Verify architectural layering order and explicit forbidden module dependency rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "rules": {"type": "object", "description": "Layer order list or explicit forbidden edge pairs."},
            },
            "required": ["files", "rules"],
        },
    },
    {
        "name": "export_mermaid",
        "description": "Render a Mermaid flowchart LR diagram highlighting detected import cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "highlight_cycles": {"type": "boolean"},
            },
            "required": ["files"],
        },
    },
]


def _normalize_files(files: Any) -> dict[str, str]:
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty mapping of path to Python source")
    out: dict[str, str] = {}
    for path, src in files.items():
        if not isinstance(path, str) or not isinstance(src, str):
            raise ValueError("Every entry in files must map string path to string source")
        out[path.replace("\\", "/").lstrip("./")] = src
    return out


def _path_to_module(path: str, roots: tuple[str, ...]) -> str:
    clean = path.replace("\\", "/").lstrip("./")
    for root in roots:
        prefix = root.strip("/").replace("\\", "/")
        if prefix and clean.startswith(prefix + "/"):
            clean = clean[len(prefix) + 1 :]
            break
    if clean.endswith(".py"):
        clean = clean[:-3]
    parts = [p for p in clean.split("/") if p]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else "__root__"


def _resolve_relative_module(current_mod: str, is_pkg_init: bool, level: int, target: str | None) -> str:
    parts = current_mod.split(".") if current_mod and current_mod != "__root__" else []
    base = parts if is_pkg_init else parts[:-1]
    up = max(0, level - 1)
    if up > len(base):
        base = []
    elif up > 0:
        base = base[:-up]
    if target:
        base.extend(target.split("."))
    return ".".join(base)


def _match_internal(imported: str, modules: set[str]) -> str | None:
    if imported in modules:
        return imported
    parts = imported.split(".")
    for cut in range(len(parts) - 1, 0, -1):
        prefix = ".".join(parts[:cut])
        if prefix in modules:
            return prefix
    return None


def _is_type_checking_guard(node: ast.If) -> bool:
    test = node.test
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    if isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
        return True
    return False


def _extract_imports(
    source: str,
    filename: str,
    current_mod: str,
    is_pkg_init: bool,
) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in {filename} at line {exc.lineno}: {exc.msg}") from exc

    records: list[dict[str, Any]] = []

    def visit_stmts(stmts: list[ast.stmt], in_tc: bool, in_func: bool) -> None:
        for stmt in stmts:
            if isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    records.append({
                        "raw_target": alias.name,
                        "line": stmt.lineno,
                        "kind": "type_checking" if in_tc else ("lazy" if in_func else "eager"),
                        "is_relative": False,
                    })
            elif isinstance(stmt, ast.ImportFrom):
                if stmt.module == "__future__":
                    continue
                kind = "type_checking" if in_tc else ("lazy" if in_func else "eager")
                if stmt.level and stmt.level > 0:
                    base_target = _resolve_relative_module(current_mod, is_pkg_init, stmt.level, stmt.module)
                    if stmt.module:
                        records.append({
                            "raw_target": base_target,
                            "line": stmt.lineno,
                            "kind": kind,
                            "is_relative": True,
                        })
                    for alias in stmt.names:
                        if alias.name == "*":
                            continue
                        candidate = f"{base_target}.{alias.name}" if base_target else alias.name
                        records.append({
                            "raw_target": candidate,
                            "fallback_target": base_target,
                            "line": stmt.lineno,
                            "kind": kind,
                            "is_relative": True,
                        })
                elif stmt.module:
                    records.append({
                        "raw_target": stmt.module,
                        "line": stmt.lineno,
                        "kind": kind,
                        "is_relative": False,
                    })
                    for alias in stmt.names:
                        if alias.name == "*":
                            continue
                        records.append({
                            "raw_target": f"{stmt.module}.{alias.name}",
                            "fallback_target": stmt.module,
                            "line": stmt.lineno,
                            "kind": kind,
                            "is_relative": False,
                        })
            elif isinstance(stmt, ast.If):
                guard = in_tc or _is_type_checking_guard(stmt)
                visit_stmts(stmt.body, guard, in_func)
                visit_stmts(stmt.orelse, in_tc, in_func)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit_stmts(stmt.body, in_tc, True)
            elif isinstance(stmt, ast.ClassDef):
                visit_stmts(stmt.body, in_tc, in_func)
            elif isinstance(stmt, ast.Try):
                visit_stmts(stmt.body, in_tc, in_func)
                for handler in stmt.handlers:
                    visit_stmts(handler.body, in_tc, in_func)
                visit_stmts(stmt.orelse, in_tc, in_func)
                visit_stmts(stmt.finalbody, in_tc, in_func)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                visit_stmts(stmt.body, in_tc, in_func)
                if hasattr(stmt, "orelse"):
                    visit_stmts(stmt.orelse, in_tc, in_func)
            elif isinstance(stmt, ast.Match):
                for case in stmt.cases:
                    visit_stmts(case.body, in_tc, in_func)

    visit_stmts(tree.body, False, False)
    return records


def build_import_graph(
    files: dict[str, str],
    package_roots: list[str] | None = None,
) -> dict[str, Any]:
    """Build a directed module import graph from Python source strings."""
    mapping = _normalize_files(files)
    roots = tuple(package_roots) if package_roots else ("src",)

    path_to_mod: dict[str, str] = {}
    mod_to_path: dict[str, str] = {}
    for path in sorted(mapping):
        mod = _path_to_module(path, roots)
        path_to_mod[path] = mod
        mod_to_path[mod] = path

    modules = set(mod_to_path.keys())
    internal_edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, int, str]] = set()
    external_imports: dict[str, list[str]] = defaultdict(list)

    for path, src in sorted(mapping.items()):
        src_mod = path_to_mod[path]
        is_init = path.endswith("/__init__.py") or path == "__init__.py"
        for rec in _extract_imports(src, path, src_mod, is_init):
            target = rec["raw_target"]
            matched = _match_internal(target, modules)
            if matched is None and rec.get("fallback_target"):
                matched = _match_internal(rec["fallback_target"], modules)
            if matched is not None:
                if matched == src_mod and rec.get("fallback_target"):
                    continue
                key = (src_mod, matched, rec["line"], rec["kind"])
                if key not in seen_edges:
                    seen_edges.add(key)
                    internal_edges.append({
                        "source": src_mod,
                        "target": matched,
                        "line": rec["line"],
                        "kind": rec["kind"],
                    })
            else:
                if "fallback_target" in rec:
                    continue
                top = target.split(".", 1)[0]
                if top and top not in external_imports[src_mod]:
                    external_imports[src_mod].append(top)

    return {
        "module_count": len(modules),
        "edge_count": len(internal_edges),
        "modules": [
            {"module": m, "path": mod_to_path[m], "external_deps": sorted(external_imports.get(m, []))}
            for m in sorted(modules)
        ],
        "edges": internal_edges,
    }


def _tarjan_scc(nodes: list[str], adj: dict[str, set[str]]) -> list[list[str]]:
    index = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    def strongconnect(v: str) -> None:
        nonlocal index
        indices[v] = index
        lowlink[v] = index
        index += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(adj.get(v, set())):
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            sccs.append(sorted(comp))

    for node in sorted(nodes):
        if node not in indices:
            strongconnect(node)
    return sccs


def _find_cycle_path(comp: list[str], adj: dict[str, set[str]]) -> list[str]:
    comp_set = set(comp)
    start = comp[0]
    queue: deque[list[str]] = deque([[start]])
    while queue:
        path = queue.popleft()
        cur = path[-1]
        for nxt in sorted(adj.get(cur, set()) & comp_set):
            if nxt == start:
                return path + [start]
            if nxt not in path and len(path) < len(comp) + 1:
                queue.append(path + [nxt])
    return comp + [start]


def _build_filtered_adj(
    graph: dict[str, Any],
    include_type_checking: bool,
    include_lazy: bool,
) -> tuple[dict[str, set[str]], dict[tuple[str, str], list[dict[str, Any]]]]:
    adj: dict[str, set[str]] = {m["module"]: set() for m in graph["modules"]}
    edge_details: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for edge in graph["edges"]:
        kind = edge["kind"]
        if kind == "type_checking" and not include_type_checking:
            continue
        if kind == "lazy" and not include_lazy:
            continue
        src, tgt = edge["source"], edge["target"]
        adj.setdefault(src, set()).add(tgt)
        edge_details[(src, tgt)].append(edge)
    return adj, edge_details


def _suggest_break_edges(comp: list[str], edge_details: dict[tuple[str, str], list[dict[str, Any]]]) -> list[dict[str, Any]]:
    comp_set = set(comp)
    candidates: list[dict[str, Any]] = []
    for (src, tgt), items in edge_details.items():
        if src in comp_set and tgt in comp_set and src != tgt:
            has_lazy = any(e["kind"] == "lazy" for e in items)
            has_tc = any(e["kind"] == "type_checking" for e in items)
            cost = len(items) - (0.5 if has_lazy or has_tc else 0.0)
            candidates.append({
                "source": src,
                "target": tgt,
                "import_count": len(items),
                "lines": [e["line"] for e in items],
                "strategy": "move_to_type_checking_or_interface" if not has_lazy else "already_lazy_extract_shared_protocol",
                "score": cost,
            })
    candidates.sort(key=lambda x: (x["score"], x["source"], x["target"]))
    return [{k: v for k, v in c.items() if k != "score"} for c in candidates[:3]]


def detect_cycles(
    files: dict[str, str],
    include_type_checking: bool = False,
    include_lazy: bool = True,
) -> dict[str, Any]:
    """Detect circular dependencies via Tarjan SCC and suggest minimal cycle-break edges."""
    graph = build_import_graph(files)
    nodes = [m["module"] for m in graph["modules"]]
    adj, edge_details = _build_filtered_adj(graph, include_type_checking, include_lazy)
    sccs = _tarjan_scc(nodes, adj)

    cycles: list[dict[str, Any]] = []
    for comp in sccs:
        is_self = len(comp) == 1 and comp[0] in adj.get(comp[0], set())
        if len(comp) > 1 or is_self:
            cycles.append({
                "cycle_id": f"CYC-{len(cycles) + 1:02d}",
                "size": len(comp),
                "modules": comp,
                "representative_path": _find_cycle_path(comp, adj),
                "break_suggestions": _suggest_break_edges(comp, edge_details),
            })

    return {
        "module_count": len(nodes),
        "has_cycles": len(cycles) > 0,
        "cycle_count": len(cycles),
        "cycles": cycles,
    }


def compute_metrics(
    files: dict[str, str],
    include_type_checking: bool = False,
) -> dict[str, Any]:
    """Compute coupling metrics, blast radius, and topological layers for each module."""
    graph = build_import_graph(files)
    nodes = [m["module"] for m in graph["modules"]]
    adj, _ = _build_filtered_adj(graph, include_type_checking, True)
    rev_adj: dict[str, set[str]] = {n: set() for n in nodes}
    for src, targets in adj.items():
        for tgt in targets:
            rev_adj.setdefault(tgt, set()).add(src)

    module_metrics: list[dict[str, Any]] = []
    for mod in sorted(nodes):
        fan_out = len(adj.get(mod, set()) - {mod})
        fan_in = len(rev_adj.get(mod, set()) - {mod})
        total = fan_in + fan_out
        instability = round(fan_out / total, 3) if total > 0 else 0.0
        # Transitive dependents (blast radius).
        visited: set[str] = set()
        queue = deque(rev_adj.get(mod, set()) - {mod})
        while queue:
            cur = queue.popleft()
            if cur in visited or cur == mod:
                continue
            visited.add(cur)
            queue.extend(rev_adj.get(cur, set()) - visited)
        role = "orphan" if total == 0 else ("hub" if fan_in >= 3 and fan_out >= 2 else ("core" if instability <= 0.25 else ("leaf" if fan_in == 0 else "balanced")))
        module_metrics.append({
            "module": mod,
            "fan_in": fan_in,
            "fan_out": fan_out,
            "instability": instability,
            "blast_radius": len(visited),
            "role": role,
        })

    # Kahn's topological order (leaves/dependencies first).
    in_deg = {n: len(adj.get(n, set()) - {n}) for n in nodes}
    ready = deque(sorted(n for n, d in in_deg.items() if d == 0))
    topo_order: list[str] = []
    while ready:
        cur = ready.popleft()
        topo_order.append(cur)
        for dep in sorted(rev_adj.get(cur, set())):
            if dep == cur:
                continue
            in_deg[dep] -= 1
            if in_deg[dep] == 0:
                ready.append(dep)

    return {
        "module_count": len(nodes),
        "is_dag": len(topo_order) == len(nodes),
        "topological_order": topo_order,
        "cycle_blocked_modules": sorted(set(nodes) - set(topo_order)),
        "modules": module_metrics,
    }


def _layer_of(mod: str, layers: list[str]) -> int | None:
    parts = mod.split(".")
    for idx, layer in enumerate(layers):
        if mod == layer or mod.startswith(layer + ".") or layer in parts:
            return idx
    return None


def check_layering(files: dict[str, str], rules: dict[str, Any]) -> dict[str, Any]:
    """Validate architectural layering order and explicit forbidden edges."""
    if not isinstance(rules, dict):
        raise ValueError("rules must be an object")
    graph = build_import_graph(files)
    layers: list[str] = [str(x) for x in rules.get("layers", [])] if isinstance(rules.get("layers"), list) else []
    direction = str(rules.get("direction", "top_down"))
    allow_same = bool(rules.get("allow_same_layer", True))
    forbidden = rules.get("forbidden", []) if isinstance(rules.get("forbidden"), list) else []
    violations: list[dict[str, Any]] = []

    for edge in graph["edges"]:
        if edge["kind"] == "type_checking":
            continue
        src, tgt = edge["source"], edge["target"]
        if layers:
            li = _layer_of(src, layers)
            lj = _layer_of(tgt, layers)
            if li is not None and lj is not None:
                # top_down: layers ordered [lowest/domain, ..., highest/api], so lower cannot depend on higher
                if direction == "top_down" and (lj > li or (not allow_same and lj == li and src != tgt)):
                    violations.append({
                        "rule": "layer_order",
                        "source": src,
                        "target": tgt,
                        "source_layer": layers[li],
                        "target_layer": layers[lj],
                        "line": edge["line"],
                    })
                elif direction == "bottom_up" and (li > lj or (not allow_same and lj == li and src != tgt)):
                    violations.append({
                        "rule": "layer_order",
                        "source": src,
                        "target": tgt,
                        "source_layer": layers[li],
                        "target_layer": layers[lj],
                        "line": edge["line"],
                    })
        for pair in forbidden:
            if not isinstance(pair, dict):
                continue
            f_src = str(pair.get("from", ""))
            f_tgt = str(pair.get("to", ""))
            if f_src and f_tgt and (src == f_src or src.startswith(f_src + ".")) and (tgt == f_tgt or tgt.startswith(f_tgt + ".")):
                violations.append({
                    "rule": "forbidden_edge",
                    "source": src,
                    "target": tgt,
                    "line": edge["line"],
                })

    return {
        "compliant": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
    }


def export_mermaid(files: dict[str, str], highlight_cycles: bool = True) -> dict[str, Any]:
    """Export a Mermaid flowchart LR representation of the module dependency graph."""
    graph = build_import_graph(files)
    cyc = detect_cycles(files) if highlight_cycles else {"cycles": []}
    cycle_edges: set[tuple[str, str]] = set()
    for c in cyc["cycles"]:
        path = c["representative_path"]
        for i in range(len(path) - 1):
            cycle_edges.add((path[i], path[i + 1]))

    lines = ["flowchart LR"]
    node_ids = {m["module"]: f"M{idx}" for idx, m in enumerate(graph["modules"])}
    for mod, nid in node_ids.items():
        safe = mod.replace('"', "'")
        lines.append(f'    {nid}["{safe}"]')
    seen: set[tuple[str, str]] = set()
    link_styles: list[str] = []
    edge_idx = 0
    for edge in graph["edges"]:
        pair = (edge["source"], edge["target"])
        if pair in seen:
            continue
        seen.add(pair)
        arrow = "-.->" if edge["kind"] == "type_checking" else "-->"
        lines.append(f"    {node_ids[pair[0]]} {arrow} {node_ids[pair[1]]}")
        if highlight_cycles and pair in cycle_edges:
            link_styles.append(f"    linkStyle {edge_idx} stroke:#d9534f,stroke-width:2px;")
        edge_idx += 1
    lines.extend(link_styles)
    return {
        "module_count": len(node_ids),
        "edge_count": edge_idx,
        "cycle_edge_count": len(link_styles),
        "mermaid": "\n".join(lines),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_import_graph":
            result = build_import_graph(payload["files"], package_roots=payload.get("package_roots"))
        elif name == "detect_cycles":
            result = detect_cycles(
                payload["files"],
                include_type_checking=bool(payload.get("include_type_checking", False)),
                include_lazy=bool(payload.get("include_lazy", True)),
            )
        elif name == "compute_metrics":
            result = compute_metrics(
                payload["files"],
                include_type_checking=bool(payload.get("include_type_checking", False)),
            )
        elif name == "check_layering":
            result = check_layering(payload["files"], payload["rules"])
        elif name == "export_mermaid":
            result = export_mermaid(payload["files"], highlight_cycles=bool(payload.get("highlight_cycles", True)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline module import graph and cycle detector")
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
