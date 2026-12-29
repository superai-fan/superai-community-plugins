#!/usr/bin/env python3
"""Cross-OS Symlink & Junction Manifest QA (pure Python 3.12 stdlib).

Offline auditor for declarative symlink and directory-junction manifests
checking cycles, boundary escapes, broken targets, cross-FS hops, and portability.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-symlink"

BS = chr(92)
MNT_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z][:]")
VALID_KINDS = frozenset({"symlink", "junction", "hardlink"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_link_manifest",
        "description": (
            "Audit symlink and directory-junction manifests for duplicate sources, "
            "boundary escapes, cross-FS hops, junction mismatches, broken targets, and cycles."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "workspace_root": {"type": "string", "default": "/srv/repo"},
                "existing_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["links"],
        },
    },
    {
        "name": "detect_link_cycles",
        "description": (
            "Detect direct self-loops and multi-hop cycles in a link manifest."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["links"],
        },
    },
    {
        "name": "relativize_link_targets",
        "description": (
            "Convert absolute intra-workspace symlink targets into portable relative paths."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "workspace_root": {"type": "string", "default": "/srv/repo"},
            },
            "required": ["links"],
        },
    },
    {
        "name": "export_link_summary",
        "description": (
            "Export a normalized forward-slash link manifest summary in markdown or json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "output_format": {
                    "type": "string",
                    "enum": ["markdown", "json"],
                    "default": "markdown",
                },
            },
            "required": ["links"],
        },
    },
]


def _norm(path: str) -> str:
    return path.replace(BS, "/").strip()


def _is_cross_fs(path: str) -> bool:
    return bool(MNT_RE.match(path) or WIN_DRIVE_RE.match(path))


def _resolve_target(source: str, target: str) -> str:
    norm_s = posixpath.normpath(_norm(source))
    norm_t = _norm(target)
    if norm_t.startswith("/") or WIN_DRIVE_RE.match(norm_t):
        return posixpath.normpath(norm_t)
    parent = posixpath.dirname(norm_s)
    return posixpath.normpath(posixpath.join(parent, norm_t))


def _inside_root(path: str, root: str) -> bool:
    r = root.rstrip("/")
    return path == r or path.startswith(r + "/")


def _score(findings: list[dict[str, Any]]) -> int:
    weights = {"error": 18, "warning": 7, "info": 2}
    return max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))


def detect_link_cycles(links: list[dict[str, Any]]) -> dict[str, Any]:
    """Find direct self-loops and multi-hop cycles in a link graph."""
    if not isinstance(links, list):
        raise ValueError("links must be a list of objects")

    graph: dict[str, str] = {}
    for entry in links:
        if not isinstance(entry, dict):
            continue
        src = posixpath.normpath(_norm(str(entry.get("source", ""))))
        tgt = str(entry.get("target", ""))
        if not src or not tgt.strip():
            continue
        graph[src] = _resolve_target(src, tgt)

    self_loops: list[str] = []
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    for start in sorted(graph):
        if graph[start] == start:
            self_loops.append(start)
            continue
        visited: list[str] = []
        cur = start
        while cur in graph:
            if cur in visited:
                idx = visited.index(cur)
                cyc = visited[idx:]
                if len(cyc) > 1:
                    sig = tuple(sorted(cyc))
                    if sig not in seen_sigs:
                        seen_sigs.add(sig)
                        cycles.append([*cyc, cur])
                break
            visited.append(cur)
            cur = graph[cur]

    return {
        "link_count": len(graph),
        "self_loops": self_loops,
        "cycles": cycles,
        "has_cycles": bool(self_loops or cycles),
    }


def audit_link_manifest(
    links: list[dict[str, Any]],
    workspace_root: str = "/srv/repo",
    existing_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Audit symlink and junction manifest entries for cross-OS reliability."""
    if not isinstance(links, list):
        raise ValueError("links must be a list of objects")

    root = posixpath.normpath(_norm(workspace_root))
    known = (
        {posixpath.normpath(_norm(p)) for p in existing_paths}
        if existing_paths is not None
        else None
    )
    findings: list[dict[str, Any]] = []
    seen_sources: dict[str, int] = {}
    all_sources: set[str] = set()

    for idx, entry in enumerate(links):
        if not isinstance(entry, dict):
            raise ValueError(f"Link entry at index {idx} must be an object")
        raw_src = str(entry.get("source", ""))
        raw_tgt = str(entry.get("target", ""))
        kind = str(entry.get("kind", "symlink")).strip().lower()
        target_type = str(entry.get("target_type", "dir")).strip().lower()

        if not raw_src.strip() or not raw_tgt.strip():
            findings.append({
                "code": "EMPTY_LINK_ENDPOINT",
                "severity": "error",
                "source": raw_src,
                "message": f"Entry at index {idx} is missing source or target.",
            })
            continue

        if BS in raw_src or BS in raw_tgt:
            findings.append({
                "code": "BACKSLASH_IN_MANIFEST",
                "severity": "warning",
                "source": _norm(raw_src),
                "message": "Use forward slashes in portable link manifests.",
            })

        if kind not in VALID_KINDS:
            findings.append({
                "code": "INVALID_LINK_KIND",
                "severity": "error",
                "source": _norm(raw_src),
                "message": f"Unsupported link kind {kind!r}.",
            })

        src = posixpath.normpath(_norm(raw_src))
        tgt = _norm(raw_tgt)
        resolved = _resolve_target(src, tgt)
        all_sources.add(src)

        if src in seen_sources:
            findings.append({
                "code": "DUPLICATE_LINK_SOURCE",
                "severity": "error",
                "source": src,
                "message": f"Duplicate source {src!r} (first at index {seen_sources[src]}).",
            })
        else:
            seen_sources[src] = idx

        if kind == "junction" and target_type == "file":
            findings.append({
                "code": "JUNCTION_TARGETS_FILE",
                "severity": "error",
                "source": src,
                "message": "Windows directory junctions can only target directories, not files.",
            })

        if _is_cross_fs(src) != _is_cross_fs(resolved):
            findings.append({
                "code": "CROSS_FS_LINK_HOP",
                "severity": "warning",
                "source": src,
                "message": f"Link hops across native FS and /mnt boundary ({src} -> {resolved}).",
            })

        if not _inside_root(resolved, root):
            findings.append({
                "code": "LINK_ESCAPES_WORKSPACE",
                "severity": "error",
                "source": src,
                "message": f"Resolved target {resolved!r} escapes workspace_root {root!r}.",
            })

        if (tgt.startswith("/") or WIN_DRIVE_RE.match(tgt)) and _inside_root(resolved, root):
            findings.append({
                "code": "ABSOLUTE_INTRA_REPO_LINK",
                "severity": "info",
                "source": src,
                "message": "Intra-workspace link uses an absolute path; prefer a relative target.",
            })

        if known is not None and resolved not in known and resolved not in all_sources:
            findings.append({
                "code": "BROKEN_LINK_TARGET",
                "severity": "error",
                "source": src,
                "message": f"Resolved target {resolved!r} not found in existing_paths inventory.",
            })

    cycle_info = detect_link_cycles(links)
    for loop in cycle_info["self_loops"]:
        findings.append({
            "code": "LINK_SELF_LOOP",
            "severity": "error",
            "source": loop,
            "message": f"Link {loop!r} points directly to itself.",
        })
    for cyc in cycle_info["cycles"]:
        findings.append({
            "code": "LINK_CYCLE",
            "severity": "error",
            "source": cyc[0],
            "message": f"Multi-hop link cycle detected: {' -> '.join(cyc)}.",
        })

    severity_counts = {"error": 0, "warning": 0, "info": 0}
    for item in findings:
        severity_counts[item["severity"]] += 1

    return {
        "total_links": len(links),
        "valid": severity_counts["error"] == 0,
        "cycle_count": len(cycle_info["cycles"]) + len(cycle_info["self_loops"]),
        "severity_counts": severity_counts,
        "findings": findings,
        "hygiene_score": _score(findings),
    }


def relativize_link_targets(
    links: list[dict[str, Any]],
    workspace_root: str = "/srv/repo",
) -> dict[str, Any]:
    """Convert absolute intra-workspace targets into portable relative paths."""
    if not isinstance(links, list):
        raise ValueError("links must be a list of objects")

    root = posixpath.normpath(_norm(workspace_root))
    updated: list[dict[str, Any]] = []
    converted_count = 0

    for entry in links:
        if not isinstance(entry, dict):
            continue
        src = posixpath.normpath(_norm(str(entry.get("source", ""))))
        tgt = _norm(str(entry.get("target", "")))
        resolved = _resolve_target(src, tgt)
        new_tgt = tgt
        converted = False

        if tgt.startswith("/") and _inside_root(src, root) and _inside_root(resolved, root):
            parent = posixpath.dirname(src)
            rel = posixpath.relpath(resolved, start=parent)
            new_tgt = rel
            converted = rel != tgt
            if converted:
                converted_count += 1

        updated.append({
            "source": src,
            "original_target": tgt,
            "target": new_tgt,
            "kind": str(entry.get("kind", "symlink")).lower(),
            "converted": converted,
        })

    return {
        "workspace_root": root,
        "converted_count": converted_count,
        "links": updated,
    }


def export_link_summary(
    links: list[dict[str, Any]],
    output_format: str = "markdown",
) -> dict[str, Any]:
    """Render normalized link manifest entries in markdown or json."""
    if not isinstance(links, list):
        raise ValueError("links must be a list of objects")
    if output_format not in ("markdown", "json"):
        raise ValueError(f"Unsupported output_format: {output_format}")

    rows = [
        {
            "source": _norm(str(e.get("source", ""))),
            "target": _norm(str(e.get("target", ""))),
            "kind": str(e.get("kind", "symlink")).lower(),
        }
        for e in links
        if isinstance(e, dict)
    ]
    if output_format == "markdown":
        lines = [
            "| Source | Target | Kind |",
            "| --- | --- | --- |",
            *[f"| `{r['source']}` | `{r['target']}` | {r['kind']} |" for r in rows],
        ]
        rendered = "\n".join(lines) + "\n"
    else:
        rendered = json.dumps({"schema_version": "1.0", "links": rows}, indent=2, ensure_ascii=False)

    return {
        "output_format": output_format,
        "link_count": len(rows),
        "rendered": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the symlink/junction manifest auditor."""
    args = arguments or {}
    if name == "audit_link_manifest":
        return audit_link_manifest(
            links=args["links"],
            workspace_root=args.get("workspace_root", "/srv/repo"),
            existing_paths=args.get("existing_paths"),
        )
    if name == "detect_link_cycles":
        return detect_link_cycles(links=args["links"])
    if name == "relativize_link_targets":
        return relativize_link_targets(
            links=args["links"],
            workspace_root=args.get("workspace_root", "/srv/repo"),
        )
    if name == "export_link_summary":
        return export_link_summary(
            links=args["links"],
            output_format=args.get("output_format", "markdown"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Symlink & Junction Manifest QA")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
