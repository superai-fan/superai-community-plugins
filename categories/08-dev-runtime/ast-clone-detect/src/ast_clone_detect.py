"""Pure-Python AST Type-1/Type-2 structural clone detector (superai-ast-clone-detect)."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ast-clone-detect"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_clones",
        "description": "Detect Type-1 exact or Type-2 normalized AST function clones in Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "mode": {"type": "string", "enum": ["type1", "type2"], "default": "type2"},
                "min_nodes": {"type": "integer", "default": 12},
            },
            "required": ["source"],
        },
    },
    {
        "name": "detect_clones_batch",
        "description": "Detect structural clones across multiple {path, source} Python files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}, "source": {"type": "string"}},
                        "required": ["path", "source"],
                    },
                },
                "mode": {"type": "string", "enum": ["type1", "type2"], "default": "type2"},
                "min_nodes": {"type": "integer", "default": 12},
            },
            "required": ["files"],
        },
    },
    {
        "name": "compare_functions",
        "description": "Compare two Python functions using normalized AST shingle Jaccard similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_a": {"type": "string"},
                "source_b": {"type": "string"},
                "mode": {"type": "string", "enum": ["type1", "type2"], "default": "type2"},
            },
            "required": ["source_a", "source_b"],
        },
    },
    {
        "name": "compute_duplication_ratio",
        "description": "Compute duplicated AST node and line ratio across a Python module.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "mode": {"type": "string", "enum": ["type1", "type2"], "default": "type2"},
                "min_nodes": {"type": "integer", "default": 12},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_extractions",
        "description": "Suggest parameterized helper-function extractions for detected clone clusters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "mode": {"type": "string", "enum": ["type1", "type2"], "default": "type2"},
                "min_nodes": {"type": "integer", "default": 12},
            },
            "required": ["source"],
        },
    },
]


def _strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        return body[1:]
    return body


def _canon_tokens(node: ast.AST, mode: str) -> tuple[list[str], dict[str, str], list[str]]:
    tokens: list[str] = []
    id_map: dict[str, str] = {}
    literals: list[str] = []

    def norm_id(name: str) -> str:
        if mode == "type1":
            return f"ID:{name}"
        if name not in id_map:
            id_map[name] = f"V{len(id_map)}"
        return f"ID:{id_map[name]}"

    def visit(cur: ast.AST) -> None:
        tag = type(cur).__name__
        if isinstance(cur, ast.Name):
            tokens.append(f"Name({norm_id(cur.id)})")
            return
        if isinstance(cur, ast.arg):
            tokens.append(f"Arg({norm_id(cur.arg)})")
            return
        if isinstance(cur, ast.Constant):
            lit_type = type(cur.value).__name__
            literals.append(repr(cur.value))
            if mode == "type1":
                tokens.append(f"Const({lit_type}:{cur.value!r})")
            else:
                tokens.append(f"Const({lit_type})")
            return
        if isinstance(cur, ast.Attribute):
            tokens.append(f"Attr({cur.attr})")
            visit(cur.value)
            return
        tokens.append(tag)
        for field_name, value in ast.iter_fields(cur):
            if field_name in {"ctx", "lineno", "col_offset", "end_lineno", "end_col_offset"}:
                continue
            if isinstance(value, list):
                tokens.append(f"[{field_name}:")
                for item in value:
                    if isinstance(item, ast.AST):
                        visit(item)
                tokens.append("]")
            elif isinstance(value, ast.AST):
                tokens.append(f"({field_name}:")
                visit(value)
                tokens.append(")")

    visit(node)
    return tokens, id_map, literals


def _canonical_body_hash(fn: ast.FunctionDef | ast.AsyncFunctionDef, mode: str) -> dict[str, Any]:
    effective = _strip_docstring(fn.body)
    wrapper = ast.Module(body=effective, type_ignores=[])
    tokens, id_map, literals = _canon_tokens(wrapper, mode)
    # Include normalized positional parameter count so signatures match cleanly.
    param_names = [a.arg for a in fn.args.args]
    sig_tok = f"PARAMS:{len(param_names)}"
    full_tokens = [sig_tok] + tokens
    digest = hashlib.sha256("|".join(full_tokens).encode("utf-8")).hexdigest()[:16]
    node_count = sum(1 for _ in ast.walk(wrapper))
    end_line = getattr(fn, "end_lineno", fn.lineno) or fn.lineno
    return {
        "name": fn.name,
        "line": fn.lineno,
        "end_line": end_line,
        "line_span": max(1, end_line - fn.lineno + 1),
        "param_count": len(param_names),
        "params": param_names,
        "node_count": node_count,
        "hash": digest,
        "tokens": full_tokens,
        "id_map": id_map,
        "literals": literals,
    }


def _collect_functions(source: str, path: str, mode: str, min_nodes: int) -> list[dict[str, Any]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    if mode not in {"type1", "type2"}:
        raise ValueError("mode must be 'type1' or 'type2'")
    if min_nodes < 1:
        raise ValueError("min_nodes must be >= 1")
    tree = ast.parse(source)
    entries: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info = _canonical_body_hash(node, mode)
            if info["node_count"] >= min_nodes:
                info["path"] = path
                entries.append(info)
    entries.sort(key=lambda item: (item["path"], item["line"], item["name"]))
    return entries


def _build_clusters(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for item in entries:
        buckets.setdefault(item["hash"], []).append(item)
    clusters: list[dict[str, Any]] = []
    for digest, members in buckets.items():
        if len(members) < 2:
            continue
        first = members[0]
        dup_lines = sum(m["line_span"] for m in members[1:])
        dup_nodes = sum(m["node_count"] for m in members[1:])
        clusters.append({
            "fingerprint": digest,
            "clone_count": len(members),
            "node_count": first["node_count"],
            "duplicated_lines": dup_lines,
            "duplicated_nodes": dup_nodes,
            "members": [
                {
                    "path": m["path"],
                    "name": m["name"],
                    "line": m["line"],
                    "end_line": m["end_line"],
                    "params": m["params"],
                }
                for m in members
            ],
        })
    clusters.sort(key=lambda c: (-c["duplicated_nodes"], -c["clone_count"], c["fingerprint"]))
    return clusters


def detect_clones(source: str, mode: str = "type2", min_nodes: int = 12) -> dict[str, Any]:
    entries = _collect_functions(source, "<source>", mode, min_nodes)
    clusters = _build_clusters(entries)
    return {
        "mode": mode,
        "scanned_functions": len(entries),
        "cluster_count": len(clusters),
        "total_duplicated_lines": sum(c["duplicated_lines"] for c in clusters),
        "clusters": clusters,
    }


def detect_clones_batch(
    files: list[dict[str, Any]],
    mode: str = "type2",
    min_nodes: int = 12,
) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    all_entries: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        source = entry.get("source", "")
        all_entries.extend(_collect_functions(source, path, mode, min_nodes))
    clusters = _build_clusters(all_entries)
    return {
        "mode": mode,
        "file_count": len(files),
        "scanned_functions": len(all_entries),
        "cluster_count": len(clusters),
        "total_duplicated_lines": sum(c["duplicated_lines"] for c in clusters),
        "clusters": clusters,
    }


def _shingles(tokens: list[str], k: int = 3) -> set[tuple[str, ...]]:
    if len(tokens) < k:
        return {tuple(tokens)}
    return {tuple(tokens[i:i + k]) for i in range(len(tokens) - k + 1)}


def _extract_first_function(source: str, mode: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    if mode not in {"type1", "type2"}:
        raise ValueError("mode must be 'type1' or 'type2'")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return _canonical_body_hash(node, mode)
    raise ValueError("source must contain at least one top-level function definition")


def compare_functions(source_a: str, source_b: str, mode: str = "type2") -> dict[str, Any]:
    fa = _extract_first_function(source_a, mode)
    fb = _extract_first_function(source_b, mode)
    sa = _shingles(fa["tokens"])
    sb = _shingles(fb["tokens"])
    union = sa | sb
    similarity = round(len(sa & sb) / len(union), 4) if union else 1.0
    exact_clone = fa["hash"] == fb["hash"]
    lit_diffs = sorted(set(fa["literals"]) ^ set(fb["literals"]))
    return {
        "mode": mode,
        "function_a": fa["name"],
        "function_b": fb["name"],
        "exact_structural_match": exact_clone,
        "similarity": similarity,
        "node_count_a": fa["node_count"],
        "node_count_b": fb["node_count"],
        "literal_differences": lit_diffs,
    }


def compute_duplication_ratio(source: str, mode: str = "type2", min_nodes: int = 12) -> dict[str, Any]:
    entries = _collect_functions(source, "<source>", mode, min_nodes)
    clusters = _build_clusters(entries)
    total_nodes = sum(e["node_count"] for e in entries)
    total_lines = max(1, len(source.splitlines()))
    dup_nodes = sum(c["duplicated_nodes"] for c in clusters)
    dup_lines = sum(c["duplicated_lines"] for c in clusters)
    node_ratio = round(dup_nodes / total_nodes, 4) if total_nodes else 0.0
    line_ratio = round(dup_lines / total_lines, 4)
    tier = "high" if node_ratio >= 0.30 else ("moderate" if node_ratio >= 0.12 else "low")
    return {
        "mode": mode,
        "scanned_functions": len(entries),
        "total_nodes": total_nodes,
        "duplicated_nodes": dup_nodes,
        "node_duplication_ratio": node_ratio,
        "duplicated_lines": dup_lines,
        "line_duplication_ratio": line_ratio,
        "severity_tier": tier,
    }


def suggest_extractions(source: str, mode: str = "type2", min_nodes: int = 12) -> dict[str, Any]:
    entries = _collect_functions(source, "<source>", mode, min_nodes)
    by_hash: dict[str, list[dict[str, Any]]] = {}
    for item in entries:
        by_hash.setdefault(item["hash"], []).append(item)
    suggestions: list[dict[str, Any]] = []
    for digest, members in by_hash.items():
        if len(members) < 2:
            continue
        first = members[0]
        names = [m["name"] for m in members]
        param_sets = [m["params"] for m in members]
        shared_prefix = "_".join(first["name"].split("_")[:1]) or "shared"
        helper_name = f"_{shared_prefix}_shared_helper"
        lit_variants = sorted({repr(lit) for m in members for lit in m["literals"]})
        need_lit_param = any(m["literals"] != first["literals"] for m in members[1:])
        helper_params = [f"arg_{i}" for i in range(first["param_count"])]
        if need_lit_param:
            helper_params.append("value")
        suggestions.append({
            "fingerprint": digest,
            "functions": names,
            "suggested_helper": f"def {helper_name}({', '.join(helper_params)}):",
            "estimated_lines_saved": sum(m["line_span"] for m in members[1:]),
            "parameter_variants": param_sets,
            "literal_variants": lit_variants[:10],
        })
    suggestions.sort(key=lambda item: (-item["estimated_lines_saved"], item["fingerprint"]))
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "detect_clones":
            result = detect_clones(
                source=params["source"],
                mode=str(params.get("mode", "type2")),
                min_nodes=int(params.get("min_nodes", 12)),
            )
        elif name == "detect_clones_batch":
            result = detect_clones_batch(
                files=params["files"],
                mode=str(params.get("mode", "type2")),
                min_nodes=int(params.get("min_nodes", 12)),
            )
        elif name == "compare_functions":
            result = compare_functions(
                source_a=params["source_a"],
                source_b=params["source_b"],
                mode=str(params.get("mode", "type2")),
            )
        elif name == "compute_duplication_ratio":
            result = compute_duplication_ratio(
                source=params["source"],
                mode=str(params.get("mode", "type2")),
                min_nodes=int(params.get("min_nodes", 12)),
            )
        elif name == "suggest_extractions":
            result = suggest_extractions(
                source=params["source"],
                mode=str(params.get("mode", "type2")),
                min_nodes=int(params.get("min_nodes", 12)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AST Code Clone Detector CLI")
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
