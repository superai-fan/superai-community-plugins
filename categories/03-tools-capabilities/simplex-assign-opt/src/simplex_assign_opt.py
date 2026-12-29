"""Pure-Python Hungarian, bottleneck, and Gale-Shapley matching solver."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-simplex-assign-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "hungarian_assign",
        "description": "Solve exact min-cost or max-profit bipartite assignment (Hungarian / Kuhn-Munkres).",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array", "description": "2D numeric cost/profit matrix."},
                "objective": {"type": "string", "enum": ["minimize", "maximize"], "default": "minimize"},
                "row_labels": {"type": "array"},
                "col_labels": {"type": "array"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "bottleneck_assign",
        "description": "Minimize the maximum assigned edge weight in a bipartite assignment.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "row_labels": {"type": "array"},
                "col_labels": {"type": "array"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "stable_matching",
        "description": "Compute proposer-optimal stable matching via Gale-Shapley deferred acceptance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "proposers": {"type": "object", "description": "Map proposer -> ordered list of receivers."},
                "receivers": {"type": "object", "description": "Map receiver -> ordered list of proposers."},
            },
            "required": ["proposers", "receivers"],
        },
    },
    {
        "name": "verify_stability",
        "description": "Verify whether a matching is stable and report any blocking pairs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "proposers": {"type": "object"},
                "receivers": {"type": "object"},
                "matching": {"type": "object", "description": "Map proposer -> receiver."},
            },
            "required": ["proposers", "receivers", "matching"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_matrix(raw: Any) -> list[list[float]]:
    if not isinstance(raw, list) or not raw or not all(isinstance(r, list) for r in raw):
        raise ValueError("matrix must be a non-empty 2D numeric array")
    cols = len(raw[0])
    if cols == 0 or any(len(r) != cols for r in raw):
        raise ValueError("matrix rows must have equal positive length")
    mat: list[list[float]] = []
    for i, row in enumerate(raw):
        parsed_row: list[float] = []
        for j, val in enumerate(row):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"matrix[{i}][{j}] must be numeric")
            fv = float(val)
            if not math.isfinite(fv):
                raise ValueError(f"matrix[{i}][{j}] must be finite")
            parsed_row.append(fv)
        mat.append(parsed_row)
    return mat


def _parse_labels(raw: Any, count: int, prefix: str) -> list[str]:
    if raw is None:
        return [f"{prefix}{i}" for i in range(count)]
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError(f"{prefix}_labels must have length {count}")
    return [str(x) for x in raw]


def _hungarian_min(cost: list[list[float]]) -> list[tuple[int, int]]:
    rows = len(cost)
    cols = len(cost[0])
    transposed = False
    if rows > cols:
        cost = [[cost[r][c] for r in range(rows)] for c in range(cols)]
        rows, cols = cols, rows
        transposed = True

    n, m = rows, cols
    u = [0.0] * (n + 1)
    v = [0.0] * (m + 1)
    p = [0] * (m + 1)
    way = [0] * (m + 1)

    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [math.inf] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = math.inf
            j1 = 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    pairs: list[tuple[int, int]] = []
    for j in range(1, m + 1):
        if p[j] != 0:
            r_idx, c_idx = p[j] - 1, j - 1
            if transposed:
                pairs.append((c_idx, r_idx))
            else:
                pairs.append((r_idx, c_idx))
    pairs.sort()
    return pairs


def _max_matching_under_threshold(mat: list[list[float]], threshold: float) -> list[tuple[int, int]]:
    rows = len(mat)
    cols = len(mat[0])
    transposed = False
    work = mat
    if rows > cols:
        work = [[mat[r][c] for r in range(rows)] for c in range(cols)]
        rows, cols = cols, rows
        transposed = True

    match_col = [-1] * cols

    def _dfs(r: int, seen: list[bool]) -> bool:
        for c in range(cols):
            if work[r][c] <= threshold and not seen[c]:
                seen[c] = True
                if match_col[c] == -1 or _dfs(match_col[c], seen):
                    match_col[c] = r
                    return True
        return False

    for r in range(rows):
        _dfs(r, [False] * cols)

    pairs: list[tuple[int, int]] = []
    for c, r in enumerate(match_col):
        if r != -1:
            pairs.append((c, r) if transposed else (r, c))
    pairs.sort()
    return pairs


def _validate_prefs(
    proposers: Any, receivers: Any
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    if not isinstance(proposers, dict) or not isinstance(receivers, dict):
        raise ValueError("proposers and receivers must be dicts mapping names to preference lists")
    if not proposers or not receivers:
        raise ValueError("proposers and receivers must be non-empty")
    p_set = set(proposers.keys())
    r_set = set(receivers.keys())
    clean_p: dict[str, list[str]] = {}
    clean_r: dict[str, list[str]] = {}
    for p, prefs in proposers.items():
        if not isinstance(prefs, list) or len(set(prefs)) != len(prefs) or not set(prefs).issubset(r_set):
            raise ValueError(f"invalid preference list for proposer '{p}'")
        clean_p[str(p)] = [str(x) for x in prefs]
    for r, prefs in receivers.items():
        if not isinstance(prefs, list) or len(set(prefs)) != len(prefs) or not set(prefs).issubset(p_set):
            raise ValueError(f"invalid preference list for receiver '{r}'")
        clean_r[str(r)] = [str(x) for x in prefs]
    return clean_p, clean_r


def _find_blocking_pairs(
    proposers: dict[str, list[str]],
    receivers: dict[str, list[str]],
    matching: dict[str, str],
) -> list[dict[str, str]]:
    p_rank = {p: {r: idx for idx, r in enumerate(prefs)} for p, prefs in proposers.items()}
    r_rank = {r: {p: idx for idx, p in enumerate(prefs)} for r, prefs in receivers.items()}
    rev_match: dict[str, str] = {}
    for p, r in matching.items():
        if r in rev_match:
            raise ValueError(f"receiver '{r}' is matched multiple times")
        rev_match[r] = p

    blocking: list[dict[str, str]] = []
    for p, p_prefs in proposers.items():
        cur_r = matching.get(p)
        cur_p_score = p_rank[p].get(cur_r, math.inf) if cur_r is not None else math.inf
        for r in p_prefs:
            if r == cur_r:
                break
            if p_rank[p][r] < cur_p_score and p in r_rank[r]:
                cur_p_of_r = rev_match.get(r)
                cur_r_score = r_rank[r].get(cur_p_of_r, math.inf) if cur_p_of_r is not None else math.inf
                if r_rank[r][p] < cur_r_score:
                    blocking.append({"proposer": p, "receiver": r})
    return blocking


def _tool_hungarian(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    objective = str(args.get("objective", "minimize"))
    if objective not in {"minimize", "maximize"}:
        raise ValueError("objective must be 'minimize' or 'maximize'")
    rows, cols = len(mat), len(mat[0])
    r_labels = _parse_labels(args.get("row_labels"), rows, "R")
    c_labels = _parse_labels(args.get("col_labels"), cols, "C")

    if objective == "maximize":
        max_val = max(max(row) for row in mat)
        work = [[max_val - x for x in row] for row in mat]
    else:
        work = [row[:] for row in mat]

    pairs = _hungarian_min(work)
    assignments = [
        {
            "row": r,
            "col": c,
            "row_label": r_labels[r],
            "col_label": c_labels[c],
            "value": round(mat[r][c], 9),
        }
        for r, c in pairs
    ]
    total = sum(mat[r][c] for r, c in pairs)
    return {
        "objective": objective,
        "shape": [rows, cols],
        "assigned_count": len(assignments),
        "total_value": round(total, 9),
        "total_cost": round(total, 9),
        "assignments": assignments,
    }


def _tool_bottleneck(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    rows, cols = len(mat), len(mat[0])
    target_k = min(rows, cols)
    r_labels = _parse_labels(args.get("row_labels"), rows, "R")
    c_labels = _parse_labels(args.get("col_labels"), cols, "C")

    values = sorted({val for row in mat for val in row})
    lo, hi = 0, len(values) - 1
    best_idx = hi
    while lo <= hi:
        mid = (lo + hi) // 2
        if len(_max_matching_under_threshold(mat, values[mid])) == target_k:
            best_idx = mid
            hi = mid - 1
        else:
            lo = mid + 1

    threshold = values[best_idx]
    pairs = _max_matching_under_threshold(mat, threshold)
    assignments = [
        {
            "row": r,
            "col": c,
            "row_label": r_labels[r],
            "col_label": c_labels[c],
            "value": round(mat[r][c], 9),
        }
        for r, c in pairs
    ]
    return {
        "shape": [rows, cols],
        "assigned_count": len(assignments),
        "bottleneck_cost": round(threshold, 9),
        "total_cost": round(sum(mat[r][c] for r, c in pairs), 9),
        "assignments": assignments,
    }


def _tool_stable_matching(args: dict[str, Any]) -> dict[str, Any]:
    proposers, receivers = _validate_prefs(args.get("proposers"), args.get("receivers"))
    r_rank = {r: {p: idx for idx, p in enumerate(prefs)} for r, prefs in receivers.items()}
    next_idx = {p: 0 for p in proposers}
    engaged_r: dict[str, str] = {}
    free = sorted(proposers.keys())
    rounds = 0

    while free:
        p = free.pop(0)
        prefs = proposers[p]
        if next_idx[p] >= len(prefs):
            continue
        r = prefs[next_idx[p]]
        next_idx[p] += 1
        rounds += 1
        if p not in r_rank[r]:
            free.append(p)
            continue
        if r not in engaged_r:
            engaged_r[r] = p
        else:
            cur_p = engaged_r[r]
            if r_rank[r][p] < r_rank[r][cur_p]:
                engaged_r[r] = p
                free.append(cur_p)
            else:
                free.append(p)

    matching = {p: r for r, p in sorted(engaged_r.items(), key=lambda kv: kv[1])}
    p_ranks = [proposers[p].index(r) + 1 for p, r in matching.items()]
    r_ranks = [receivers[r].index(p) + 1 for p, r in matching.items()]
    blocking = _find_blocking_pairs(proposers, receivers, matching)
    return {
        "pair_count": len(matching),
        "proposals_made": rounds,
        "matching": matching,
        "unmatched_proposers": sorted(set(proposers) - set(matching)),
        "unmatched_receivers": sorted(set(receivers) - set(engaged_r)),
        "avg_proposer_rank": round(sum(p_ranks) / len(p_ranks), 4) if p_ranks else None,
        "avg_receiver_rank": round(sum(r_ranks) / len(r_ranks), 4) if r_ranks else None,
        "is_stable": len(blocking) == 0,
    }


def _tool_verify_stability(args: dict[str, Any]) -> dict[str, Any]:
    proposers, receivers = _validate_prefs(args.get("proposers"), args.get("receivers"))
    raw_match = args.get("matching")
    if not isinstance(raw_match, dict):
        raise ValueError("matching must be a dict mapping proposer -> receiver")
    matching: dict[str, str] = {}
    for p, r in raw_match.items():
        ps, rs = str(p), str(r)
        if ps not in proposers or rs not in receivers:
            raise ValueError(f"unknown pair ({ps}, {rs}) in matching")
        matching[ps] = rs
    blocking = _find_blocking_pairs(proposers, receivers, matching)
    return {
        "pair_count": len(matching),
        "is_stable": len(blocking) == 0,
        "blocking_count": len(blocking),
        "blocking_pairs": blocking,
    }


_DISPATCH = {
    "hungarian_assign": _tool_hungarian,
    "bottleneck_assign": _tool_bottleneck,
    "stable_matching": _tool_stable_matching,
    "verify_stability": _tool_verify_stability,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="simplex_assign_opt")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
