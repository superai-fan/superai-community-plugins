"""Incident-to-Commit Ownership & Hotfix Router (git-blame-hotfix).

Pure Python 3.12 stdlib implementation providing:
- Multi-language stack-trace frame parser (Python, JS/TS, Go)
- Blame line-range to commit attribution and OOO-aware hotfix routing
- Revert-safety analyzer checking follow-up overlaps, merges, and migrations
- Markdown incident triage brief builder
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-git-blame-hotfix"

_PY_FRAME = r'File "([^"]+)", line (\d+)(?:, in (\S+))?'
_GENERIC_FRAME = r"([A-Za-z0-9_./-]+\.(?:py|js|ts|tsx|jsx|go|rs|java)):(\d+)(?::\d+)?"


def _norm_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def parse_stack_frames(stack_trace: str) -> dict[str, Any]:
    """Extract ordered file, line, and function frames from a stack trace string."""
    if not isinstance(stack_trace, str) or not stack_trace.strip():
        raise ValueError("'stack_trace' must be a non-empty string.")

    frames: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for line in stack_trace.replace("\r\n", "\n").split("\n"):
        py_m = re.search(_PY_FRAME, line)
        if py_m:
            path = _norm_path(py_m.group(1))
            lineno = int(py_m.group(2))
            func = py_m.group(3) or ""
            if (path, lineno) not in seen:
                seen.add((path, lineno))
                frames.append({"path": path, "line": lineno, "function": func})
            continue
        gen_m = re.search(_GENERIC_FRAME, line)
        if gen_m:
            path = _norm_path(gen_m.group(1))
            lineno = int(gen_m.group(2))
            if (path, lineno) not in seen:
                seen.add((path, lineno))
                frames.append({"path": path, "line": lineno, "function": ""})

    return {
        "frame_count": len(frames),
        "frames": frames,
    }


def _path_matches(a: str, b: str) -> bool:
    na = _norm_path(a)
    nb = _norm_path(b)
    return na == nb or na.endswith("/" + nb) or nb.endswith("/" + na)


def attribute_incident_commits(
    stack_trace: str,
    blame_entries: list[dict[str, Any]],
    ooo_authors: list[str] | None = None,
    backup_owners: list[str] | None = None,
) -> dict[str, Any]:
    """Correlate stack-trace frames with blame line-range records to rank hotfix candidates."""
    if not isinstance(blame_entries, list):
        raise ValueError("'blame_entries' must be a list of blame record objects.")

    parsed = parse_stack_frames(stack_trace)
    frames = parsed["frames"]
    ooo_set = set(ooo_authors or [])

    commit_scores: dict[str, dict[str, Any]] = {}
    author_scores: dict[str, float] = {}

    total_frames = max(1, len(frames))
    for depth_idx, frame in enumerate(frames):
        # Deeper frames (closer to crash site at bottom) get higher weight
        frame_weight = 1.0 + (depth_idx / total_frames) * 2.0
        for entry in blame_entries:
            epath = str(entry.get("path", ""))
            if not _path_matches(frame["path"], epath):
                continue
            start_line = int(entry.get("start_line", entry.get("line", 1)))
            end_line = int(entry.get("end_line", start_line))
            sha = str(entry.get("sha", "unknown"))
            author = str(entry.get("author", "unknown"))
            age_hours = float(entry.get("age_hours", 720.0))
            subject = str(entry.get("subject", ""))

            exact_hit = start_line <= frame["line"] <= end_line
            proximity = min(abs(frame["line"] - start_line), abs(frame["line"] - end_line))
            if not exact_hit and proximity > 10:
                continue

            recency_bonus = 2.0 if age_hours <= 24 else (1.2 if age_hours <= 72 else 0.4)
            hit_score = (3.5 if exact_hit else 1.2) * frame_weight + recency_bonus

            rec = commit_scores.setdefault(
                sha,
                {
                    "sha": sha,
                    "author": author,
                    "subject": subject,
                    "age_hours": age_hours,
                    "score": 0.0,
                    "exact_hits": 0,
                    "matched_frames": [],
                },
            )
            rec["score"] = round(rec["score"] + hit_score, 3)
            if exact_hit:
                rec["exact_hits"] += 1
            rec["matched_frames"].append(f"{frame['path']}:{frame['line']}")
            author_scores[author] = author_scores.get(author, 0.0) + hit_score

    ranked_commits = sorted(commit_scores.values(), key=lambda c: (-c["score"], c["age_hours"], c["sha"]))
    candidates: list[dict[str, Any]] = []
    for author, score in sorted(author_scores.items(), key=lambda kv: (-kv[1], kv[0])):
        if author in ooo_set:
            continue
        candidates.append({"owner": author, "score": round(score, 3), "source": "blame"})

    if not candidates and backup_owners:
        for owner in backup_owners:
            if owner not in ooo_set:
                candidates.append({"owner": owner, "score": 0.5, "source": "backup"})

    primary = candidates[0]["owner"] if candidates else None
    return {
        "frame_count": len(frames),
        "primary_hotfix_owner": primary,
        "skipped_ooo": sorted(ooo_set & set(author_scores.keys())),
        "top_suspect_commit": ranked_commits[0]["sha"] if ranked_commits else None,
        "ranked_commits": ranked_commits,
        "hotfix_candidates": candidates,
    }


def assess_revert_safety(
    target_commit: dict[str, Any],
    subsequent_commits: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assess whether reverting target_commit is clean or carries conflict/schema risks."""
    if not isinstance(target_commit, dict) or not target_commit.get("sha"):
        raise ValueError("'target_commit' must be a commit object with 'sha'.")

    sha = str(target_commit["sha"])
    target_files = {_norm_path(f) for f in (target_commit.get("files") or [])}
    parents = list(target_commit.get("parents") or [])
    is_merge = len(parents) > 1 or bool(target_commit.get("is_merge", False))

    blockers: list[str] = []
    warnings: list[str] = []
    overlapping_commits: list[dict[str, Any]] = []

    if is_merge:
        warnings.append("Target is a merge commit; revert requires mainline parent flag (-m 1).")

    if any("migration" in f.lower() or f.lower().endswith(".sql") for f in target_files):
        blockers.append("Commit modifies database migrations/SQL; code revert may desync schema.")

    if any("security" in f.lower() or "auth" in f.lower() for f in target_files):
        warnings.append("Commit touches auth/security files; verify rollback does not reopen vulnerability.")

    for sub in subsequent_commits or []:
        sub_sha = str(sub.get("sha", "unknown"))
        sub_files = {_norm_path(f) for f in (sub.get("files") or [])}
        overlap = sorted(target_files & sub_files)
        if overlap:
            overlapping_commits.append({"sha": sub_sha, "overlapping_files": overlap})

    if overlapping_commits:
        warnings.append(f"{len(overlapping_commits)} later commit(s) modified overlapping file(s); expect possible merge conflicts.")

    if blockers:
        verdict = "unsafe"
    elif warnings:
        verdict = "caution"
    else:
        verdict = "safe"

    suggested_cmd = f"git revert -m 1 {sha}" if is_merge else f"git revert {sha}"
    return {
        "sha": sha,
        "verdict": verdict,
        "safe_to_revert": verdict == "safe",
        "is_merge": is_merge,
        "overlapping_commits": overlapping_commits,
        "blockers": blockers,
        "warnings": warnings,
        "suggested_command": suggested_cmd,
    }


def build_hotfix_brief(
    stack_trace: str,
    blame_entries: list[dict[str, Any]],
    commits: list[dict[str, Any]] | None = None,
    ooo_authors: list[str] | None = None,
    backup_owners: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a combined attribution and revert-safety Markdown hotfix brief."""
    attr = attribute_incident_commits(
        stack_trace=stack_trace,
        blame_entries=blame_entries,
        ooo_authors=ooo_authors,
        backup_owners=backup_owners,
    )
    top_sha = attr["top_suspect_commit"]
    revert_info: dict[str, Any] | None = None

    if top_sha and commits:
        idx = next((i for i, c in enumerate(commits) if str(c.get("sha")) == top_sha), None)
        if idx is not None:
            revert_info = assess_revert_safety(commits[idx], commits[idx + 1 :])

    lines = [
        "## Hotfix Triage Brief",
        "",
        f"- **Top Suspect Commit**: `{top_sha or 'none'}`",
        f"- **Primary Hotfix Owner**: `{attr['primary_hotfix_owner'] or 'unassigned'}`",
        f"- **Frames Analyzed**: {attr['frame_count']}",
    ]
    if attr["skipped_ooo"]:
        lines.append(f"- **Skipped OOO**: {', '.join(attr['skipped_ooo'])}")
    if revert_info:
        lines.append(f"- **Revert Verdict**: `{revert_info['verdict']}` (`{revert_info['suggested_command']}`)")
        for b in revert_info["blockers"]:
            lines.append(f"  - BLOCKER: {b}")
        for w in revert_info["warnings"]:
            lines.append(f"  - WARNING: {w}")

    return {
        "attribution": attr,
        "revert_safety": revert_info,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_stack_frames",
        "description": "Extract normalized (path, line, function) frames from Python, JS, or Go stack traces.",
        "inputSchema": {
            "type": "object",
            "properties": {"stack_trace": {"type": "string"}},
            "required": ["stack_trace"],
        },
    },
    {
        "name": "attribute_incident_commits",
        "description": "Correlate stack frames with blame line ranges to rank commits and hotfix owners.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stack_trace": {"type": "string"},
                "blame_entries": {"type": "array"},
                "ooo_authors": {"type": "array", "items": {"type": "string"}},
                "backup_owners": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["stack_trace", "blame_entries"],
        },
    },
    {
        "name": "assess_revert_safety",
        "description": "Check whether reverting a commit is safe or blocked by migrations/merge/overlaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_commit": {"type": "object"},
                "subsequent_commits": {"type": "array"},
            },
            "required": ["target_commit"],
        },
    },
    {
        "name": "build_hotfix_brief",
        "description": "Generate a combined incident attribution and revert-safety Markdown brief.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stack_trace": {"type": "string"},
                "blame_entries": {"type": "array"},
                "commits": {"type": "array"},
                "ooo_authors": {"type": "array", "items": {"type": "string"}},
                "backup_owners": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["stack_trace", "blame_entries"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "parse_stack_frames":
        return parse_stack_frames(stack_trace=args["stack_trace"])
    if name == "attribute_incident_commits":
        return attribute_incident_commits(
            stack_trace=args["stack_trace"],
            blame_entries=args["blame_entries"],
            ooo_authors=args.get("ooo_authors"),
            backup_owners=args.get("backup_owners"),
        )
    if name == "assess_revert_safety":
        return assess_revert_safety(
            target_commit=args["target_commit"],
            subsequent_commits=args.get("subsequent_commits"),
        )
    if name == "build_hotfix_brief":
        return build_hotfix_brief(
            stack_trace=args["stack_trace"],
            blame_entries=args["blame_entries"],
            commits=args.get("commits"),
            ooo_authors=args.get("ooo_authors"),
            backup_owners=args.get("backup_owners"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Incident-to-Commit Ownership & Hotfix Router MCP plugin")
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
