"""Three-Way Text & Patch Conflict Analyzer (patch-conflict-sim).

Pure Python 3.12 stdlib implementation providing:
- Clean-room three-way line merger with conflict marker emission
- Unified-patch hunk overlap predictor between concurrent branches
- Multi-branch pairwise conflict matrix and low-conflict merge order planner
- Conflict marker resolution previewer (ours / theirs / union)
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
from typing import Any

PLUGIN_ID = "superai-patch-conflict-sim"

_DIFF_HEADER = r"^diff --git a/(.+) b/(.+)$"
_HUNK_HEADER = r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@"


def _split_lines(text: str) -> list[str]:
    if not text:
        return []
    return text.replace("\r\n", "\n").splitlines()


def _base_edits(base: list[str], variant: list[str]) -> list[tuple[int, int, list[str]]]:
    matcher = difflib.SequenceMatcher(a=base, b=variant, autojunk=False)
    edits: list[tuple[int, int, list[str]]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            edits.append((i1, i2, variant[j1:j2]))
    return edits


def _edits_overlap(a: tuple[int, int, list[str]], b: tuple[int, int, list[str]]) -> bool:
    a1, a2, _ = a
    b1, b2, _ = b
    if a1 == a2 and b1 == b2:
        return a1 == b1
    if a1 == a2:
        return b1 <= a1 <= b2
    if b1 == b2:
        return a1 <= b1 <= a2
    return a1 < b2 and b1 < a2


def three_way_merge(
    base: str,
    ours: str,
    theirs: str,
    ours_label: str = "OURS",
    theirs_label: str = "THEIRS",
    include_base: bool = False,
) -> dict[str, Any]:
    """Perform a three-way line-based merge and emit standard conflict markers on overlap."""
    for label, val in (("base", base), ("ours", ours), ("theirs", theirs)):
        if not isinstance(val, str):
            raise ValueError(f"'{label}' must be a string.")

    base_lines = _split_lines(base)
    ours_lines = _split_lines(ours)
    theirs_lines = _split_lines(theirs)

    o_edits = _base_edits(base_lines, ours_lines)
    t_edits = _base_edits(base_lines, theirs_lines)

    merged: list[str] = []
    conflicts: list[dict[str, Any]] = []
    oi = 0
    ti = 0
    cursor = 0

    def apply_slice(end_pos: int) -> None:
        nonlocal cursor
        if end_pos > cursor:
            merged.extend(base_lines[cursor:end_pos])
            cursor = end_pos

    while oi < len(o_edits) or ti < len(t_edits):
        if oi < len(o_edits) and (ti >= len(t_edits) or (o_edits[oi][1] <= t_edits[ti][0] and not _edits_overlap(o_edits[oi], t_edits[ti]))):
            s, e, rep = o_edits[oi]
            apply_slice(s)
            merged.extend(rep)
            cursor = e
            oi += 1
        elif ti < len(t_edits) and (oi >= len(o_edits) or (t_edits[ti][1] <= o_edits[oi][0] and not _edits_overlap(o_edits[oi], t_edits[ti]))):
            s, e, rep = t_edits[ti]
            apply_slice(s)
            merged.extend(rep)
            cursor = e
            ti += 1
        else:
            o_group = [o_edits[oi]]
            t_group = [t_edits[ti]]
            oi += 1
            ti += 1
            grp_start = min(o_group[0][0], t_group[0][0])
            grp_end = max(o_group[0][1], t_group[0][1])

            changed = True
            while changed:
                changed = False
                if oi < len(o_edits) and (o_edits[oi][0] <= grp_end):
                    o_group.append(o_edits[oi])
                    grp_end = max(grp_end, o_edits[oi][1])
                    oi += 1
                    changed = True
                if ti < len(t_edits) and (t_edits[ti][0] <= grp_end):
                    t_group.append(t_edits[ti])
                    grp_end = max(grp_end, t_edits[ti][1])
                    ti += 1
                    changed = True

            apply_slice(grp_start)
            base_chunk = base_lines[grp_start:grp_end]

            ours_chunk: list[str] = []
            pos = grp_start
            for s, e, rep in o_group:
                ours_chunk.extend(base_lines[pos:s])
                ours_chunk.extend(rep)
                pos = e
            ours_chunk.extend(base_lines[pos:grp_end])

            theirs_chunk: list[str] = []
            pos = grp_start
            for s, e, rep in t_group:
                theirs_chunk.extend(base_lines[pos:s])
                theirs_chunk.extend(rep)
                pos = e
            theirs_chunk.extend(base_lines[pos:grp_end])

            if ours_chunk == theirs_chunk:
                merged.extend(ours_chunk)
            else:
                conflicts.append(
                    {
                        "base_start_line": grp_start + 1,
                        "base_end_line": max(grp_start + 1, grp_end),
                        "ours": ours_chunk,
                        "theirs": theirs_chunk,
                        "base": base_chunk,
                    }
                )
                merged.append(f"<<<<<<< {ours_label}")
                merged.extend(ours_chunk)
                if include_base:
                    merged.append("||||||| BASE")
                    merged.extend(base_chunk)
                merged.append("=======")
                merged.extend(theirs_chunk)
                merged.append(f">>>>>>> {theirs_label}")
            cursor = grp_end

    apply_slice(len(base_lines))
    trailing_nl = "\n" if (base.endswith("\n") or ours.endswith("\n") or theirs.endswith("\n")) and merged else ""
    return {
        "clean_merge": len(conflicts) == 0,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "merged_text": "\n".join(merged) + trailing_nl,
    }


def _norm_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").strip()
    if cleaned.startswith(("a/", "b/")):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _parse_patch_ranges(patch_text: str) -> dict[str, list[tuple[int, int]]]:
    if not isinstance(patch_text, str):
        raise ValueError("Patch text must be a string.")
    ranges: dict[str, list[tuple[int, int]]] = {}
    cur_file: str | None = None
    for line in patch_text.replace("\r\n", "\n").split("\n"):
        gm = re.match(_DIFF_HEADER, line)
        if gm:
            cur_file = _norm_path(gm.group(1))
            ranges.setdefault(cur_file, [])
            continue
        if line.startswith("--- ") and line[4:].strip() != "/dev/null":
            cur_file = _norm_path(line[4:])
            ranges.setdefault(cur_file, [])
            continue
        if cur_file and line.startswith("@@ "):
            hm = re.match(_HUNK_HEADER, line)
            if hm:
                start = int(hm.group(1))
                length = int(hm.group(2) or "1")
                end = start + max(length, 1) - 1
                ranges[cur_file].append((start, end))
    return ranges


def predict_patch_overlaps(
    patch_a: str,
    patch_b: str,
    proximity_lines: int = 2,
) -> dict[str, Any]:
    """Predict file and hunk-line overlaps between two unified diffs."""
    if proximity_lines < 0:
        raise ValueError("'proximity_lines' must be >= 0.")

    map_a = _parse_patch_ranges(patch_a)
    map_b = _parse_patch_ranges(patch_b)
    shared_files = sorted(set(map_a) & set(map_b))

    overlaps: list[dict[str, Any]] = []
    near_misses: list[dict[str, Any]] = []

    for fpath in shared_files:
        for a_start, a_end in map_a[fpath]:
            for b_start, b_end in map_b[fpath]:
                if a_start <= b_end and b_start <= a_end:
                    overlaps.append(
                        {
                            "path": fpath,
                            "patch_a_range": [a_start, a_end],
                            "patch_b_range": [b_start, b_end],
                            "overlap_lines": min(a_end, b_end) - max(a_start, b_start) + 1,
                        }
                    )
                else:
                    gap = max(b_start - a_end, a_start - b_end) - 1
                    if 0 <= gap <= proximity_lines:
                        near_misses.append(
                            {
                                "path": fpath,
                                "patch_a_range": [a_start, a_end],
                                "patch_b_range": [b_start, b_end],
                                "gap_lines": gap,
                            }
                        )

    if overlaps:
        risk = "high"
    elif near_misses:
        risk = "medium"
    elif shared_files:
        risk = "low"
    else:
        risk = "none"

    return {
        "conflict_risk": risk,
        "shared_files": shared_files,
        "overlap_count": len(overlaps),
        "near_miss_count": len(near_misses),
        "overlaps": overlaps,
        "near_misses": near_misses,
    }


def plan_branch_merge_order(
    branches: list[dict[str, str]],
    proximity_lines: int = 2,
) -> dict[str, Any]:
    """Compute pairwise patch overlaps and propose a low-conflict merge sequence."""
    if not isinstance(branches, list) or len(branches) < 2:
        raise ValueError("'branches' must be a list of at least 2 {name, patch} objects.")

    names: list[str] = []
    patches: dict[str, str] = {}
    sizes: dict[str, int] = {}
    for entry in branches:
        name = str(entry.get("name", "")).strip()
        if not name:
            raise ValueError("Each branch entry requires a non-empty 'name'.")
        patch = str(entry.get("patch", ""))
        names.append(name)
        patches[name] = patch
        sizes[name] = sum(len(v) for v in _parse_patch_ranges(patch).values())

    pairwise: list[dict[str, Any]] = []
    conflict_weight: dict[str, int] = {n: 0 for n in names}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            na, nb = names[i], names[j]
            ov = predict_patch_overlaps(patches[na], patches[nb], proximity_lines=proximity_lines)
            score = ov["overlap_count"] * 10 + ov["near_miss_count"] * 3 + len(ov["shared_files"])
            conflict_weight[na] += score
            conflict_weight[nb] += score
            pairwise.append(
                {
                    "branch_a": na,
                    "branch_b": nb,
                    "risk": ov["conflict_risk"],
                    "overlap_count": ov["overlap_count"],
                    "near_miss_count": ov["near_miss_count"],
                    "score": score,
                }
            )

    recommended = sorted(names, key=lambda n: (conflict_weight[n], sizes[n], n))
    return {
        "recommended_order": recommended,
        "branch_conflict_weights": conflict_weight,
        "pairwise": pairwise,
        "high_risk_pairs": [p for p in pairwise if p["risk"] == "high"],
    }


def preview_conflict_resolution(merged_text: str, strategy: str = "ours") -> dict[str, Any]:
    """Resolve conflict marker blocks in text using 'ours', 'theirs', or 'union'."""
    if strategy not in {"ours", "theirs", "union"}:
        raise ValueError("Strategy must be 'ours', 'theirs', or 'union'.")

    lines = _split_lines(merged_text)
    out: list[str] = []
    idx = 0
    resolved_count = 0

    while idx < len(lines):
        line = lines[idx]
        if line.startswith("<<<<<<< "):
            idx += 1
            ours_buf: list[str] = []
            theirs_buf: list[str] = []
            mode = "ours"
            while idx < len(lines) and not lines[idx].startswith(">>>>>>> "):
                cur = lines[idx]
                if cur.startswith("||||||| "):
                    mode = "base"
                elif cur == "=======":
                    mode = "theirs"
                elif mode == "ours":
                    ours_buf.append(cur)
                elif mode == "theirs":
                    theirs_buf.append(cur)
                idx += 1
            if idx < len(lines):
                idx += 1
            resolved_count += 1
            if strategy == "ours":
                out.extend(ours_buf)
            elif strategy == "theirs":
                out.extend(theirs_buf)
            else:
                out.extend(ours_buf)
                for tl in theirs_buf:
                    if tl not in ours_buf:
                        out.append(tl)
        else:
            out.append(line)
            idx += 1

    trailing_nl = "\n" if merged_text.endswith("\n") and out else ""
    return {
        "strategy": strategy,
        "resolved_conflicts": resolved_count,
        "resolved_text": "\n".join(out) + trailing_nl,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "three_way_merge",
        "description": "Perform a clean-room three-way line merge emitting conflict markers on overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "string"},
                "ours": {"type": "string"},
                "theirs": {"type": "string"},
                "ours_label": {"type": "string", "default": "OURS"},
                "theirs_label": {"type": "string", "default": "THEIRS"},
                "include_base": {"type": "boolean", "default": False},
            },
            "required": ["base", "ours", "theirs"],
        },
    },
    {
        "name": "predict_patch_overlaps",
        "description": "Predict overlapping files and hunk line ranges between two unified patches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patch_a": {"type": "string"},
                "patch_b": {"type": "string"},
                "proximity_lines": {"type": "integer", "default": 2},
            },
            "required": ["patch_a", "patch_b"],
        },
    },
    {
        "name": "plan_branch_merge_order",
        "description": "Analyze pairwise patch overlaps across branches to suggest a low-conflict merge order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "branches": {"type": "array"},
                "proximity_lines": {"type": "integer", "default": 2},
            },
            "required": ["branches"],
        },
    },
    {
        "name": "preview_conflict_resolution",
        "description": "Resolve conflict markers in merged text using ours, theirs, or union strategy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merged_text": {"type": "string"},
                "strategy": {"type": "string", "enum": ["ours", "theirs", "union"], "default": "ours"},
            },
            "required": ["merged_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "three_way_merge":
        return three_way_merge(
            base=args["base"],
            ours=args["ours"],
            theirs=args["theirs"],
            ours_label=str(args.get("ours_label", "OURS")),
            theirs_label=str(args.get("theirs_label", "THEIRS")),
            include_base=bool(args.get("include_base", False)),
        )
    if name == "predict_patch_overlaps":
        return predict_patch_overlaps(
            patch_a=args["patch_a"],
            patch_b=args["patch_b"],
            proximity_lines=int(args.get("proximity_lines", 2)),
        )
    if name == "plan_branch_merge_order":
        return plan_branch_merge_order(
            branches=args["branches"],
            proximity_lines=int(args.get("proximity_lines", 2)),
        )
    if name == "preview_conflict_resolution":
        return preview_conflict_resolution(
            merged_text=args["merged_text"],
            strategy=str(args.get("strategy", "ours")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Three-Way Text & Patch Conflict Analyzer MCP plugin")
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
