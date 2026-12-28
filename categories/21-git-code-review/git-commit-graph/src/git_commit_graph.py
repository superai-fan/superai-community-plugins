"""Git commit DAG topology, merge-base, and branch divergence analyzer (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-git-commit-graph"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_merge_base",
        "description": "Find lowest common ancestor (merge-base) commit(s) between two refs in a commit DAG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "ref_a": {"type": "string"},
                "ref_b": {"type": "string"},
            },
            "required": ["commits", "ref_a", "ref_b"],
        },
    },
    {
        "name": "compare_ref_divergence",
        "description": "Compute ahead/behind commit counts and fast-forward status between two refs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "base_ref": {"type": "string"},
                "head_ref": {"type": "string"},
            },
            "required": ["commits", "base_ref", "head_ref"],
        },
    },
    {
        "name": "analyze_dag_topology",
        "description": "Summarize roots, heads, merges, octopus merges, longest path depth, and cycles in a DAG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "render_dag_mermaid",
        "description": "Render a Mermaid flowchart LR representation of a commit DAG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "refs": {"type": "object"},
            },
            "required": ["commits"],
        },
    },
]


def _normalize_dag(commits: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(commits, list):
        raise ValueError("'commits' must be a list of commit objects.")
    dag: dict[str, dict[str, Any]] = {}
    for raw in commits:
        if not isinstance(raw, dict):
            raise ValueError("Each commit entry must be a JSON object.")
        sha = str(raw.get("sha", raw.get("id", ""))).strip()
        if not sha:
            raise ValueError("Each commit entry requires a non-empty 'sha' or 'id'.")
        parents = [str(p).strip() for p in (raw.get("parents") or []) if str(p).strip()]
        dag[sha] = {
            "sha": sha,
            "parents": parents,
            "message": str(raw.get("message", raw.get("title", ""))).strip(),
        }
    return dag


def _ancestors_of(start: str, dag: dict[str, dict[str, Any]]) -> set[str]:
    if start not in dag:
        raise ValueError(f"Unknown commit ref '{start}'.")
    visited: set[str] = set()
    queue: deque[str] = deque([start])
    while queue:
        cur = queue.popleft()
        if cur in visited or cur not in dag:
            continue
        visited.add(cur)
        for parent in dag[cur]["parents"]:
            if parent in dag and parent not in visited:
                queue.append(parent)
    return visited


def find_merge_base(
    commits: list[dict[str, Any]],
    ref_a: str,
    ref_b: str,
) -> dict[str, Any]:
    """Find all maximal (lowest) common ancestors between ref_a and ref_b."""
    dag = _normalize_dag(commits)
    anc_a = _ancestors_of(str(ref_a).strip(), dag)
    anc_b = _ancestors_of(str(ref_b).strip(), dag)
    common = anc_a & anc_b
    if not common:
        return {
            "ref_a": ref_a,
            "ref_b": ref_b,
            "merge_bases": [],
            "is_criss_cross": False,
        }

    # Remove any common ancestor that is strictly an ancestor of another common ancestor.
    strict_parents: set[str] = set()
    for node in common:
        queue: deque[str] = deque(dag[node]["parents"])
        seen: set[str] = set()
        while queue:
            cur = queue.popleft()
            if cur in seen or cur not in dag:
                continue
            seen.add(cur)
            if cur in common:
                strict_parents.add(cur)
            for p in dag[cur]["parents"]:
                if p not in seen:
                    queue.append(p)

    bases = sorted(common - strict_parents)
    return {
        "ref_a": ref_a,
        "ref_b": ref_b,
        "merge_bases": bases,
        "is_criss_cross": len(bases) > 1,
    }


def compare_ref_divergence(
    commits: list[dict[str, Any]],
    base_ref: str,
    head_ref: str,
) -> dict[str, Any]:
    """Count ahead/behind commits and check fast-forward eligibility."""
    dag = _normalize_dag(commits)
    base_id = str(base_ref).strip()
    head_id = str(head_ref).strip()
    anc_base = _ancestors_of(base_id, dag)
    anc_head = _ancestors_of(head_id, dag)

    ahead = sorted(anc_head - anc_base)
    behind = sorted(anc_base - anc_head)
    mb = find_merge_base(commits, base_id, head_id)
    fast_forward = len(behind) == 0 and len(ahead) > 0
    identical = base_id == head_id

    if identical:
        relation = "identical"
    elif fast_forward:
        relation = "fast_forward"
    elif len(ahead) == 0 and len(behind) > 0:
        relation = "behind_only"
    else:
        relation = "diverged"

    return {
        "base_ref": base_id,
        "head_ref": head_id,
        "relation": relation,
        "ahead_count": len(ahead),
        "behind_count": len(behind),
        "ahead_commits": ahead,
        "behind_commits": behind,
        "fast_forward": fast_forward,
        "merge_bases": mb["merge_bases"],
    }


def analyze_dag_topology(commits: list[dict[str, Any]]) -> dict[str, Any]:
    """Inspect structural properties of the commit DAG."""
    dag = _normalize_dag(commits)
    if not dag:
        return {
            "commit_count": 0,
            "root_count": 0,
            "head_count": 0,
            "merge_count": 0,
            "octopus_merge_count": 0,
            "max_depth": 0,
            "has_cycle": False,
            "roots": [],
            "heads": [],
            "merges": [],
        }

    children: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {}
    roots: list[str] = []
    merges: list[str] = []
    octopus: list[str] = []

    for sha, info in dag.items():
        valid_parents = [p for p in info["parents"] if p in dag]
        indegree[sha] = len(valid_parents)
        if not valid_parents:
            roots.append(sha)
        if len(info["parents"]) >= 2:
            merges.append(sha)
        if len(info["parents"]) >= 3:
            octopus.append(sha)
        for p in valid_parents:
            children[p].append(sha)

    heads = sorted(sha for sha in dag if not children[sha])
    # Kahn's topological pass to detect cycles and compute longest-path depth.
    depth: dict[str, int] = {sha: 0 for sha in roots}
    queue: deque[str] = deque(sorted(roots))
    visited = 0
    while queue:
        cur = queue.popleft()
        visited += 1
        for child in children[cur]:
            depth[child] = max(depth.get(child, 0), depth[cur] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)

    has_cycle = visited < len(dag)
    max_depth = max(depth.values(), default=0)
    return {
        "commit_count": len(dag),
        "root_count": len(roots),
        "head_count": len(heads),
        "merge_count": len(merges),
        "octopus_merge_count": len(octopus),
        "max_depth": max_depth,
        "has_cycle": has_cycle,
        "roots": sorted(roots),
        "heads": heads,
        "merges": sorted(merges),
    }


def render_dag_mermaid(
    commits: list[dict[str, Any]],
    refs: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Render a Mermaid flowchart diagram of the commit DAG."""
    dag = _normalize_dag(commits)
    ref_labels: dict[str, list[str]] = defaultdict(list)
    if refs:
        for rname, sha in refs.items():
            ref_labels[str(sha).strip()].append(str(rname).strip())

    lines = ["flowchart LR"]
    for sha in sorted(dag):
        info = dag[sha]
        short = sha[:8]
        label = short
        if info["message"]:
            safe_msg = info["message"].replace('"', "'")[:24]
            label = f"{short}: {safe_msg}"
        if ref_labels.get(sha):
            label += f" ({', '.join(sorted(ref_labels[sha]))})"
        node_id = "c_" + "".join(ch if ch.isalnum() else "_" for ch in sha)
        lines.append(f'    {node_id}["{label}"]')

    for sha in sorted(dag):
        dst_id = "c_" + "".join(ch if ch.isalnum() else "_" for ch in sha)
        for parent in dag[sha]["parents"]:
            if parent in dag:
                src_id = "c_" + "".join(ch if ch.isalnum() else "_" for ch in parent)
                lines.append(f"    {src_id} --> {dst_id}")

    return {
        "commit_count": len(dag),
        "mermaid": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-commit-graph."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "find_merge_base":
        return find_merge_base(
            commits=args.get("commits", []),
            ref_a=str(args.get("ref_a", "")),
            ref_b=str(args.get("ref_b", "")),
        )
    if name == "compare_ref_divergence":
        return compare_ref_divergence(
            commits=args.get("commits", []),
            base_ref=str(args.get("base_ref", "")),
            head_ref=str(args.get("head_ref", "")),
        )
    if name == "analyze_dag_topology":
        return analyze_dag_topology(commits=args.get("commits", []))
    if name == "render_dag_mermaid":
        return render_dag_mermaid(commits=args.get("commits", []), refs=args.get("refs"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_commit_graph", description="Commit DAG topology analyzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
