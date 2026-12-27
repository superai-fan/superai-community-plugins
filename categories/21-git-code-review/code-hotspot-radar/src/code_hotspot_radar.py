"""Code churn and Python AST complexity hotspot analyzer.

Pure Python 3.12 standard library implementation. Offline only.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from itertools import combinations
import json
import re
from typing import Any

PLUGIN_ID = "superai-code-hotspot-radar"

NUMSTAT_LINE_RE = re.compile(r"^(\d+|-)\t(\d+|-)\t(.+)$")
COMMIT_MARKER_RE = re.compile(r"^COMMIT:\s*(\S+)(?:\s*\|\s*(.*))?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_commit_churn",
        "description": "Compute per-file commit frequency, churn, unique authors, and co-change coupling pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {
                    "type": "array",
                    "description": "List of {sha?, author?, files:[{path, additions, deletions}]} objects.",
                },
                "numstat_log": {
                    "type": "string",
                    "description": "Optional text log with optional 'COMMIT: sha | author' headers and numstat lines.",
                },
                "top_n": {"type": "integer", "minimum": 1, "default": 20},
            },
        },
    },
    {
        "name": "analyze_python_complexity",
        "description": "Analyze Python source strings using AST for cyclomatic complexity, nesting, and length.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {
                    "type": "object",
                    "description": "Mapping of file path -> Python source code string.",
                },
            },
            "required": ["sources"],
        },
    },
    {
        "name": "rank_hotspots",
        "description": "Combine churn and Python complexity metrics to rank refactoring priority and risk score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "default": []},
                "numstat_log": {"type": "string", "default": ""},
                "sources": {"type": "object", "default": {}},
                "top_n": {"type": "integer", "minimum": 1, "default": 15},
            },
        },
    },
]


def _parse_numstat_log(text: str) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    cur: dict[str, Any] = {"sha": "log-0", "author": "unknown", "files": []}
    commit_idx = 0

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if cur["files"]:
                commits.append(cur)
                commit_idx += 1
                cur = {"sha": f"log-{commit_idx}", "author": "unknown", "files": []}
            continue
        m_hdr = COMMIT_MARKER_RE.match(line)
        if m_hdr:
            if cur["files"]:
                commits.append(cur)
            cur = {
                "sha": m_hdr.group(1),
                "author": (m_hdr.group(2) or "unknown").strip(),
                "files": [],
            }
            continue
        m_stat = NUMSTAT_LINE_RE.match(raw)
        if m_stat:
            add_s, del_s, path = m_stat.groups()
            additions = 0 if add_s == "-" else int(add_s)
            deletions = 0 if del_s == "-" else int(del_s)
            cur["files"].append({"path": path.strip(), "additions": additions, "deletions": deletions})

    if cur["files"]:
        commits.append(cur)
    return commits


def analyze_commit_churn(
    commits: list[dict[str, Any]] | None = None,
    numstat_log: str = "",
    top_n: int = 20,
) -> dict[str, Any]:
    """Aggregate commit churn metrics and file co-change coupling."""
    if not isinstance(top_n, int) or top_n < 1:
        raise ValueError("top_n must be an integer >= 1")
    all_commits: list[dict[str, Any]] = []
    if commits:
        if not isinstance(commits, list):
            raise ValueError("commits must be a list")
        all_commits.extend(commits)
    if numstat_log:
        if not isinstance(numstat_log, str):
            raise ValueError("numstat_log must be a string")
        all_commits.extend(_parse_numstat_log(numstat_log))

    stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"commits": 0, "additions": 0, "deletions": 0, "authors": set()}
    )
    pair_counts: Counter[tuple[str, str]] = Counter()

    for commit in all_commits:
        if not isinstance(commit, dict):
            raise ValueError("Each commit must be an object")
        author = str(commit.get("author", "unknown")).strip() or "unknown"
        file_entries = commit.get("files", [])
        if not isinstance(file_entries, list):
            continue
        touched: set[str] = set()
        for fe in file_entries:
            if isinstance(fe, str):
                path, add, dele = fe.replace("\\", "/"), 0, 0
            elif isinstance(fe, dict) and fe.get("path"):
                path = str(fe["path"]).replace("\\", "/")
                add = int(fe.get("additions", 0) or 0)
                dele = int(fe.get("deletions", 0) or 0)
            else:
                continue
            entry = stats[path]
            entry["additions"] += add
            entry["deletions"] += dele
            entry["authors"].add(author)
            if path not in touched:
                entry["commits"] += 1
                touched.add(path)

        if 2 <= len(touched) <= 25:
            for pair in combinations(sorted(touched), 2):
                pair_counts[pair] += 1

    files_out = []
    for path, info in stats.items():
        churn = info["additions"] + info["deletions"]
        files_out.append({
            "path": path,
            "commits": info["commits"],
            "additions": info["additions"],
            "deletions": info["deletions"],
            "total_churn": churn,
            "unique_authors": len(info["authors"]),
            "bus_factor_risk": len(info["authors"]) == 1 and info["commits"] >= 3,
        })

    files_out.sort(key=lambda x: (x["commits"], x["total_churn"]), reverse=True)
    couplings = [
        {"file_a": a, "file_b": b, "co_changes": cnt}
        for (a, b), cnt in pair_counts.most_common(10)
        if cnt >= 2
    ]

    return {
        "commits_analyzed": len(all_commits),
        "files_analyzed": len(files_out),
        "files": files_out[:top_n],
        "couplings": couplings,
    }


def _cyclomatic_complexity(node: ast.AST) -> int:
    complexity = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp)):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            complexity += 1 + len(child.ifs)
    return complexity


def _max_nesting_depth(node: ast.AST, depth: int = 0) -> int:
    branch_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)
    best = depth
    for child in ast.iter_child_nodes(node):
        next_depth = depth + 1 if isinstance(child, branch_types) else depth
        sub = _max_nesting_depth(child, next_depth)
        if sub > best:
            best = sub
    return best


def analyze_python_complexity(sources: dict[str, str]) -> dict[str, Any]:
    """Compute AST-based cyclomatic complexity and length metrics for Python files."""
    if not isinstance(sources, dict):
        raise ValueError("sources must be a mapping of path -> source code")

    results: list[dict[str, Any]] = []
    parse_errors: list[dict[str, str]] = []

    for path, code in sorted(sources.items()):
        if not isinstance(code, str):
            raise ValueError(f"Source for {path!r} must be a string")
        norm_path = str(path).replace("\\", "/")
        try:
            tree = ast.parse(code, filename=norm_path)
        except SyntaxError as exc:
            parse_errors.append({"path": norm_path, "error": f"Line {exc.lineno}: {exc.msg}"})
            continue

        loc = sum(1 for ln in code.splitlines() if ln.strip() and not ln.strip().startswith("#"))
        functions: list[dict[str, Any]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end_line = getattr(node, "end_lineno", node.lineno)
                length = max(1, end_line - node.lineno + 1)
                cc = _cyclomatic_complexity(node)
                nesting = _max_nesting_depth(node, 0)
                params = len(node.args.args) + len(node.args.kwonlyargs)
                functions.append({
                    "name": node.name,
                    "lineno": node.lineno,
                    "length": length,
                    "complexity": cc,
                    "max_nesting": nesting,
                    "params": params,
                })

        functions.sort(key=lambda f: (f["complexity"], f["length"]), reverse=True)
        total_cc = sum(f["complexity"] for f in functions) if functions else _cyclomatic_complexity(tree)
        max_cc = max((f["complexity"] for f in functions), default=total_cc)
        max_len = max((f["length"] for f in functions), default=loc)
        results.append({
            "path": norm_path,
            "loc": loc,
            "function_count": len(functions),
            "total_complexity": total_cc,
            "max_complexity": max_cc,
            "max_function_length": max_len,
            "functions": functions[:10],
        })

    return {
        "files_analyzed": len(results),
        "parse_errors": parse_errors,
        "files": results,
    }


def _priority_for_score(score: float) -> str:
    if score >= 75:
        return "P0"
    if score >= 55:
        return "P1"
    if score >= 35:
        return "P2"
    return "P3"


def rank_hotspots(
    commits: list[dict[str, Any]] | None = None,
    numstat_log: str = "",
    sources: dict[str, str] | None = None,
    top_n: int = 15,
) -> dict[str, Any]:
    """Rank code hotspots by combining churn frequency and AST complexity."""
    if not isinstance(top_n, int) or top_n < 1:
        raise ValueError("top_n must be an integer >= 1")

    churn_res = analyze_commit_churn(commits=commits, numstat_log=numstat_log, top_n=1000)
    comp_res = analyze_python_complexity(sources or {})

    churn_map = {f["path"]: f for f in churn_res["files"]}
    comp_map = {f["path"]: f for f in comp_res["files"]}
    all_paths = sorted(set(churn_map.keys()) | set(comp_map.keys()))

    max_commits = max((f["commits"] for f in churn_res["files"]), default=1) or 1
    max_churn = max((f["total_churn"] for f in churn_res["files"]), default=1) or 1
    max_cc = max((f["max_complexity"] for f in comp_res["files"]), default=1) or 1
    max_loc = max((f["loc"] for f in comp_res["files"]), default=1) or 1

    hotspots: list[dict[str, Any]] = []
    for path in all_paths:
        ch = churn_map.get(path)
        cp = comp_map.get(path)
        churn_norm = (
            0.6 * (ch["commits"] / max_commits) + 0.4 * (ch["total_churn"] / max_churn)
            if ch
            else 0.0
        )
        comp_norm = (
            0.65 * (cp["max_complexity"] / max_cc) + 0.35 * (cp["loc"] / max_loc)
            if cp
            else 0.0
        )

        if ch and cp:
            risk = (0.5 * churn_norm + 0.5 * comp_norm) * 100.0
        elif ch:
            risk = churn_norm * 70.0
        else:
            risk = comp_norm * 65.0

        risk_score = round(min(100.0, max(0.0, risk)), 1)
        priority = _priority_for_score(risk_score)
        actions: list[str] = []
        if cp and cp["max_complexity"] >= 10:
            actions.append("Decompose high-complexity functions into cohesive helpers")
        if cp and cp["max_function_length"] >= 50:
            actions.append("Split long functions to improve readability and testability")
        if ch and ch["commits"] >= 5:
            actions.append("Stabilize interface and expand targeted regression tests")
        if ch and ch["bus_factor_risk"]:
            actions.append("Pair-review or share ownership to reduce single-author risk")

        hotspots.append({
            "path": path,
            "risk_score": risk_score,
            "priority": priority,
            "commits": ch["commits"] if ch else 0,
            "total_churn": ch["total_churn"] if ch else 0,
            "max_complexity": cp["max_complexity"] if cp else None,
            "max_function_length": cp["max_function_length"] if cp else None,
            "loc": cp["loc"] if cp else None,
            "recommendations": actions or ["Monitor during regular code review"],
        })

    hotspots.sort(key=lambda h: (h["risk_score"], h["commits"]), reverse=True)
    ranked = hotspots[:top_n]

    md_lines = [
        "# Code Hotspot Radar Report",
        "",
        "| Rank | Priority | File | Risk Score | Commits | Churn | Max CC |",
        "|---:|:---:|---|---:|---:|---:|---:|",
    ]
    for idx, h in enumerate(ranked, start=1):
        cc_str = str(h["max_complexity"]) if h["max_complexity"] is not None else "-"
        md_lines.append(
            f"| {idx} | **{h['priority']}** | `{h['path']}` | {h['risk_score']} | {h['commits']} | {h['total_churn']} | {cc_str} |"
        )

    return {
        "total_files": len(hotspots),
        "hotspots": ranked,
        "couplings": churn_res["couplings"],
        "parse_errors": comp_res["parse_errors"],
        "markdown": "\n".join(md_lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "analyze_commit_churn":
            return {
                "ok": True,
                "result": analyze_commit_churn(
                    commits=args.get("commits"),
                    numstat_log=str(args.get("numstat_log", "")),
                    top_n=args.get("top_n", 20),
                ),
            }
        if tool_name == "analyze_python_complexity":
            if "sources" not in args:
                return {"ok": False, "error": "Missing required argument: sources"}
            return {"ok": True, "result": analyze_python_complexity(args["sources"])}
        if tool_name == "rank_hotspots":
            return {
                "ok": True,
                "result": rank_hotspots(
                    commits=args.get("commits"),
                    numstat_log=str(args.get("numstat_log", "")),
                    sources=args.get("sources"),
                    top_n=args.get("top_n", 15),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Code churn and complexity hotspot radar")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, indent=2, ensure_ascii=False))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
