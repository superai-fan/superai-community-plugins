"""Documentation prerequisite DAG validator, curriculum planner, and Mermaid exporter."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-doc-reading-path"

_LEVEL_RANK: dict[str, int] = {
    "beginner": 1,
    "intro": 1,
    "intermediate": 2,
    "advanced": 3,
    "expert": 4,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_doc_graph",
        "description": "Validate documentation prerequisite graph for duplicates, missing refs, and cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {"docs": {"type": "array", "items": {"type": "object"}}},
            "required": ["docs"],
        },
    },
    {
        "name": "build_reading_path",
        "description": "Compute a topologically ordered reading path (optionally pruned to a target doc ID).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "target_id": {"type": "string"},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "render_curriculum_markdown",
        "description": "Render an ordered Markdown syllabus with cumulative reading time and levels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "target_id": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "render_dependency_mermaid",
        "description": "Export documentation prerequisite dependencies as Mermaid flowchart LR syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {"docs": {"type": "array", "items": {"type": "object"}}},
            "required": ["docs"],
        },
    },
]


def _normalize_docs(docs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, str]]]:
    if not isinstance(docs, list) or not docs:
        raise ValueError("docs must be a non-empty list")
    norm: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    issues: list[dict[str, str]] = []

    for idx, raw in enumerate(docs):
        if not isinstance(raw, dict):
            raise ValueError(f"doc at index {idx} must be a dict")
        did = str(raw.get("id") or "").strip()
        if not did:
            raise ValueError(f"doc at index {idx} missing id")
        if did in by_id:
            issues.append({"severity": "error", "code": "duplicate_id", "message": f"Duplicate doc id: {did}"})
            continue
        reqs = [str(r).strip() for r in (raw.get("requires") or []) if str(r).strip()]
        level = str(raw.get("level") or "beginner").strip().lower()
        minutes = max(1, int(raw.get("minutes", 10)))
        entry = {
            "id": did,
            "title": str(raw.get("title") or did).strip(),
            "requires": reqs,
            "level": level,
            "level_rank": _LEVEL_RANK.get(level, 2),
            "minutes": minutes,
        }
        norm.append(entry)
        by_id[did] = entry
    return norm, by_id, issues


def validate_doc_graph(docs: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit duplicate IDs, missing prerequisite refs, and dependency cycles."""
    norm, by_id, issues = _normalize_docs(docs)
    indeg: dict[str, int] = {d["id"]: 0 for d in norm}
    adj: dict[str, list[str]] = defaultdict(list)

    for d in norm:
        for req in d["requires"]:
            if req == d["id"]:
                issues.append({"severity": "error", "code": "self_cycle", "message": f"Doc '{d['id']}' depends on itself"})
                continue
            if req not in by_id:
                issues.append(
                    {
                        "severity": "error",
                        "code": "missing_prerequisite",
                        "message": f"Doc '{d['id']}' requires missing doc '{req}'",
                    }
                )
                continue
            adj[req].append(d["id"])
            indeg[d["id"]] += 1

    # Kahn's algorithm to detect cycles.
    q = deque(sorted(did for did, deg in indeg.items() if deg == 0))
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)

    cycle_nodes = sorted(did for did, deg in indeg.items() if deg > 0)
    if cycle_nodes:
        issues.append(
            {
                "severity": "error",
                "code": "dependency_cycle",
                "message": f"Circular prerequisite dependency involving: {', '.join(cycle_nodes)}",
            }
        )

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "doc_count": len(norm),
        "cycle_nodes": cycle_nodes,
        "error_count": errors,
        "issues": issues,
    }


def _collect_ancestors(target_id: str, by_id: dict[str, dict[str, Any]]) -> set[str]:
    if target_id not in by_id:
        raise ValueError(f"Unknown target_id: {target_id}")
    keep: set[str] = set()
    stack = [target_id]
    while stack:
        cur = stack.pop()
        if cur in keep:
            continue
        keep.add(cur)
        for req in by_id[cur]["requires"]:
            if req in by_id and req not in keep:
                stack.append(req)
    return keep


def build_reading_path(docs: list[dict[str, Any]], target_id: str | None = None) -> dict[str, Any]:
    """Produce a topologically ordered reading path ordered by difficulty level."""
    val = validate_doc_graph(docs)
    if not val["valid"]:
        raise ValueError(val["issues"][0]["message"])
    norm, by_id, _ = _normalize_docs(docs)
    subset = _collect_ancestors(target_id, by_id) if target_id else set(by_id.keys())

    indeg: dict[str, int] = {did: 0 for did in subset}
    adj: dict[str, list[str]] = defaultdict(list)
    for did in subset:
        for req in by_id[did]["requires"]:
            if req in subset:
                adj[req].append(did)
                indeg[did] += 1

    order: list[dict[str, Any]] = []
    ready = sorted((did for did, deg in indeg.items() if deg == 0), key=lambda k: (by_id[k]["level_rank"], by_id[k]["minutes"], k))
    cum_min = 0

    while ready:
        cur = ready.pop(0)
        d = by_id[cur]
        cum_min += d["minutes"]
        order.append(
            {
                "step": len(order) + 1,
                "id": d["id"],
                "title": d["title"],
                "level": d["level"],
                "minutes": d["minutes"],
                "cumulative_minutes": cum_min,
                "requires": d["requires"],
            }
        )
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
        ready.sort(key=lambda k: (by_id[k]["level_rank"], by_id[k]["minutes"], k))

    return {
        "target_id": target_id,
        "step_count": len(order),
        "total_minutes": cum_min,
        "path": order,
    }


def render_curriculum_markdown(
    docs: list[dict[str, Any]],
    target_id: str | None = None,
    title: str = "Recommended Reading Path",
) -> dict[str, Any]:
    """Emit a numbered Markdown curriculum table."""
    plan = build_reading_path(docs, target_id=target_id)
    lines = [
        f"# {title}",
        "",
        f"- **Docs:** {plan['step_count']} | **Total Time:** {plan['total_minutes']} min",
        "",
        "| Step | Doc | Level | Time | Cumulative | Prerequisites |",
        "| ---: | --- | :---: | ---: | ---: | --- |",
    ]
    for step in plan["path"]:
        reqs = ", ".join(f"`{r}`" for r in step["requires"]) or "-"
        lines.append(
            f"| {step['step']} | **{step['title']}** (`{step['id']}`) | {step['level']} | "
            f"{step['minutes']}m | {step['cumulative_minutes']}m | {reqs} |"
        )
    return {
        "step_count": plan["step_count"],
        "total_minutes": plan["total_minutes"],
        "markdown": "\n".join(lines) + "\n",
    }


def render_dependency_mermaid(docs: list[dict[str, Any]]) -> dict[str, Any]:
    """Render documentation prerequisites as Mermaid flowchart LR syntax."""
    norm, by_id, _ = _normalize_docs(docs)
    lines = ["flowchart LR"]
    edge_count = 0
    for d in norm:
        safe_title = d["title"].replace('"', "'")
        lines.append(f'    {d["id"]}["{safe_title} ({d["minutes"]}m)"]')
    for d in norm:
        for req in d["requires"]:
            if req in by_id:
                lines.append(f"    {req} --> {d['id']}")
                edge_count += 1
    return {"node_count": len(norm), "edge_count": edge_count, "mermaid": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "validate_doc_graph":
        return validate_doc_graph(args.get("docs", []))
    if name == "build_reading_path":
        return build_reading_path(args.get("docs", []), target_id=args.get("target_id"))
    if name == "render_curriculum_markdown":
        return render_curriculum_markdown(
            args.get("docs", []),
            target_id=args.get("target_id"),
            title=str(args.get("title", "Recommended Reading Path")),
        )
    if name == "render_dependency_mermaid":
        return render_dependency_mermaid(args.get("docs", []))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Docs prerequisite DAG & learning path CLI")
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
