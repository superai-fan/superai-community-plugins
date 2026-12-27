"""Pure-stdlib coverage.json and LCOV analyzer with diff gates and hotspot ranking."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cov-delta-advisor"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_coverage",
        "description": "Parse coverage.py JSON or LCOV report text into normalized line and branch coverage metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw coverage.json or LCOV text."},
                "format_hint": {"type": "string", "enum": ["auto", "coverage_json", "lcov"]},
            },
            "required": ["content"],
        },
    },
    {
        "name": "compare_coverage",
        "description": "Compute baseline vs candidate coverage deltas, regressions, and newly uncovered lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "string"},
                "candidate": {"type": "string"},
                "max_drop_pct": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "check_patch_gate",
        "description": "Enforce minimum coverage percentage on changed lines for a PR/patch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "coverage": {"type": "string"},
                "changed_lines": {"type": "object", "description": "Mapping of file path to list of changed line numbers."},
                "min_patch_pct": {"type": "number"},
            },
            "required": ["coverage", "changed_lines"],
        },
    },
    {
        "name": "rank_test_targets",
        "description": "Rank files by highest missed-statement and branch-gap impact for test investment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "top_n": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "summarize_hotspots",
        "description": "Collapse uncovered lines into compact ranges for files below a target threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "threshold_pct": {"type": "number"},
            },
            "required": ["content"],
        },
    },
]


def _pct(covered: int, total: int) -> float:
    return round((covered / total) * 100.0, 2) if total > 0 else 100.0


def _norm_path(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def _collapse_ranges(lines: list[int]) -> list[str]:
    if not lines:
        return []
    ordered = sorted(set(lines))
    ranges: list[str] = []
    start = end = ordered[0]
    for ln in ordered[1:]:
        if ln == end + 1:
            end = ln
        else:
            ranges.append(f"{start}" if start == end else f"{start}-{end}")
            start = end = ln
    ranges.append(f"{start}" if start == end else f"{start}-{end}")
    return ranges


def _parse_coverage_json(content: str) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid coverage JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise ValueError("coverage.json must be an object with a 'files' mapping")

    files_out: dict[str, dict[str, Any]] = {}
    for raw_path, entry in data["files"].items():
        if not isinstance(entry, dict):
            continue
        path = _norm_path(str(raw_path))
        executed = sorted({int(x) for x in entry.get("executed_lines", [])})
        missing = sorted({int(x) for x in entry.get("missing_lines", [])})
        summary = entry.get("summary") if isinstance(entry.get("summary"), dict) else {}
        num_stmts = int(summary.get("num_statements", len(executed) + len(missing)))
        covered_lines = int(summary.get("covered_lines", len(executed)))
        num_branches = int(summary.get("num_branches", 0))
        covered_branches = int(summary.get("covered_branches", 0))
        files_out[path] = {
            "executed_lines": executed,
            "missing_lines": missing,
            "total_lines": max(num_stmts, len(executed) + len(missing)),
            "covered_lines": covered_lines,
            "line_pct": _pct(covered_lines, max(num_stmts, len(executed) + len(missing))),
            "total_branches": num_branches,
            "covered_branches": covered_branches,
            "branch_pct": _pct(covered_branches, num_branches),
        }
    return files_out


def _parse_lcov(content: str) -> dict[str, dict[str, Any]]:
    files_out: dict[str, dict[str, Any]] = {}
    current_path: str | None = None
    executed: set[int] = set()
    missing: set[int] = set()
    br_total = 0
    br_hit = 0

    def flush() -> None:
        nonlocal current_path, executed, missing, br_total, br_hit
        if current_path is None:
            return
        exec_list = sorted(executed)
        miss_list = sorted(missing - executed)
        total = len(exec_list) + len(miss_list)
        covered = len(exec_list)
        files_out[current_path] = {
            "executed_lines": exec_list,
            "missing_lines": miss_list,
            "total_lines": total,
            "covered_lines": covered,
            "line_pct": _pct(covered, total),
            "total_branches": br_total,
            "covered_branches": br_hit,
            "branch_pct": _pct(br_hit, br_total),
        }
        current_path = None
        executed = set()
        missing = set()
        br_total = 0
        br_hit = 0

    for raw in content.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("SF:"):
            flush()
            current_path = _norm_path(line[3:].strip())
        elif line.startswith("DA:") and current_path is not None:
            parts = line[3:].split(",")
            if len(parts) >= 2:
                ln_no = int(parts[0])
                hits = int(parts[1])
                if hits > 0:
                    executed.add(ln_no)
                else:
                    missing.add(ln_no)
        elif line.startswith("BRDA:") and current_path is not None:
            parts = line[5:].split(",")
            if len(parts) >= 4:
                br_total += 1
                taken = parts[3].strip()
                if taken != "-" and int(taken) > 0:
                    br_hit += 1
        elif line == "end_of_record":
            flush()
    flush()
    if not files_out:
        raise ValueError("No LCOV file records (SF:/DA:) found")
    return files_out


def _summarize_files(files_map: dict[str, dict[str, Any]], fmt: str) -> dict[str, Any]:
    total_lines = sum(v["total_lines"] for v in files_map.values())
    covered_lines = sum(v["covered_lines"] for v in files_map.values())
    total_branches = sum(v["total_branches"] for v in files_map.values())
    covered_branches = sum(v["covered_branches"] for v in files_map.values())
    return {
        "format": fmt,
        "summary": {
            "file_count": len(files_map),
            "total_lines": total_lines,
            "covered_lines": covered_lines,
            "missed_lines": max(0, total_lines - covered_lines),
            "line_pct": _pct(covered_lines, total_lines),
            "total_branches": total_branches,
            "covered_branches": covered_branches,
            "branch_pct": _pct(covered_branches, total_branches),
        },
        "files": files_map,
    }


def parse_coverage(content: str, format_hint: str = "auto") -> dict[str, Any]:
    """Parse coverage.json or LCOV text into normalized coverage metrics."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    hint = format_hint.lower().strip()
    if hint not in ("auto", "coverage_json", "lcov"):
        raise ValueError("format_hint must be 'auto', 'coverage_json', or 'lcov'")
    use_json = hint == "coverage_json" or (hint == "auto" and content.lstrip().startswith("{"))
    if use_json:
        return _summarize_files(_parse_coverage_json(content), "coverage_json")
    return _summarize_files(_parse_lcov(content), "lcov")


def compare_coverage(baseline: str, candidate: str, max_drop_pct: float = 0.0) -> dict[str, Any]:
    """Compare baseline vs candidate coverage reports and detect regressions."""
    base = parse_coverage(baseline)
    cand = parse_coverage(candidate)
    base_pct = base["summary"]["line_pct"]
    cand_pct = cand["summary"]["line_pct"]
    delta_pct = round(cand_pct - base_pct, 2)
    branch_delta = round(cand["summary"]["branch_pct"] - base["summary"]["branch_pct"], 2)

    all_paths = sorted(set(base["files"]) | set(cand["files"]))
    regressions: list[dict[str, Any]] = []
    improvements: list[dict[str, Any]] = []
    new_files: list[str] = []
    removed_files: list[str] = []

    for path in all_paths:
        in_b = path in base["files"]
        in_c = path in cand["files"]
        if in_c and not in_b:
            new_files.append(path)
            continue
        if in_b and not in_c:
            removed_files.append(path)
            continue
        b_rec = base["files"][path]
        c_rec = cand["files"][path]
        diff = round(c_rec["line_pct"] - b_rec["line_pct"], 2)
        newly_missed = sorted(set(c_rec["missing_lines"]) - set(b_rec["missing_lines"]))
        if diff < 0 or newly_missed:
            regressions.append({
                "file": path,
                "baseline_pct": b_rec["line_pct"],
                "candidate_pct": c_rec["line_pct"],
                "delta_pct": diff,
                "newly_missed_ranges": _collapse_ranges(newly_missed),
            })
        elif diff > 0:
            improvements.append({
                "file": path,
                "baseline_pct": b_rec["line_pct"],
                "candidate_pct": c_rec["line_pct"],
                "delta_pct": diff,
            })

    regressions.sort(key=lambda r: r["delta_pct"])
    gate_passed = delta_pct >= -abs(max_drop_pct)
    return {
        "gate_passed": gate_passed,
        "baseline_line_pct": base_pct,
        "candidate_line_pct": cand_pct,
        "line_delta_pct": delta_pct,
        "branch_delta_pct": branch_delta,
        "new_files": new_files,
        "removed_files": removed_files,
        "regressions": regressions,
        "improvements": improvements,
    }


def check_patch_gate(
    coverage: str,
    changed_lines: dict[str, list[int]],
    min_patch_pct: float = 80.0,
) -> dict[str, Any]:
    """Evaluate patch-line coverage against a minimum percentage gate."""
    parsed = parse_coverage(coverage)
    if not isinstance(changed_lines, dict):
        raise ValueError("changed_lines must be an object mapping file path to line numbers")
    total_instrumented = 0
    total_covered = 0
    per_file: list[dict[str, Any]] = []

    for raw_path, lines in sorted(changed_lines.items()):
        path = _norm_path(str(raw_path))
        rec = parsed["files"].get(path)
        if not rec or not isinstance(lines, list):
            continue
        exec_set = set(rec["executed_lines"])
        miss_set = set(rec["missing_lines"])
        hit = sorted({int(x) for x in lines if int(x) in exec_set})
        missed = sorted({int(x) for x in lines if int(x) in miss_set})
        inst = len(hit) + len(missed)
        if inst == 0:
            continue
        total_instrumented += inst
        total_covered += len(hit)
        per_file.append({
            "file": path,
            "instrumented_changed": inst,
            "covered_changed": len(hit),
            "patch_pct": _pct(len(hit), inst),
            "missed_ranges": _collapse_ranges(missed),
        })

    patch_pct = _pct(total_covered, total_instrumented)
    return {
        "passed": patch_pct >= min_patch_pct,
        "min_patch_pct": min_patch_pct,
        "patch_pct": patch_pct,
        "covered_changed_lines": total_covered,
        "total_changed_instrumented": total_instrumented,
        "files": per_file,
    }


def rank_test_targets(content: str, top_n: int = 10) -> dict[str, Any]:
    """Rank files by highest missed-line and branch-gap impact."""
    parsed = parse_coverage(content)
    targets: list[dict[str, Any]] = []
    for path, rec in parsed["files"].items():
        missed_lines = max(0, rec["total_lines"] - rec["covered_lines"])
        missed_branches = max(0, rec["total_branches"] - rec["covered_branches"])
        if missed_lines == 0 and missed_branches == 0:
            continue
        impact = round(missed_lines * 1.0 + missed_branches * 1.5, 2)
        targets.append({
            "file": path,
            "line_pct": rec["line_pct"],
            "missed_lines": missed_lines,
            "missed_branches": missed_branches,
            "impact_score": impact,
            "missing_ranges": _collapse_ranges(rec["missing_lines"]),
        })
    targets.sort(key=lambda t: t["impact_score"], reverse=True)
    return {"total_candidates": len(targets), "targets": targets[: max(1, int(top_n))]}


def summarize_hotspots(content: str, threshold_pct: float = 80.0) -> dict[str, Any]:
    """Summarize files below a target line coverage percentage with compact missing ranges."""
    parsed = parse_coverage(content)
    hotspots: list[dict[str, Any]] = []
    for path, rec in sorted(parsed["files"].items()):
        if rec["line_pct"] < threshold_pct:
            hotspots.append({
                "file": path,
                "line_pct": rec["line_pct"],
                "branch_pct": rec["branch_pct"],
                "gap_to_target_pct": round(threshold_pct - rec["line_pct"], 2),
                "missing_ranges": _collapse_ranges(rec["missing_lines"]),
            })
    hotspots.sort(key=lambda h: h["line_pct"])
    return {
        "threshold_pct": threshold_pct,
        "hotspot_count": len(hotspots),
        "hotspots": hotspots,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_coverage":
            result = parse_coverage(payload["content"], format_hint=str(payload.get("format_hint", "auto")))
        elif name == "compare_coverage":
            result = compare_coverage(
                payload["baseline"],
                payload["candidate"],
                max_drop_pct=float(payload.get("max_drop_pct", 0.0)),
            )
        elif name == "check_patch_gate":
            result = check_patch_gate(
                payload["coverage"],
                payload["changed_lines"],
                min_patch_pct=float(payload.get("min_patch_pct", 80.0)),
            )
        elif name == "rank_test_targets":
            result = rank_test_targets(payload["content"], top_n=int(payload.get("top_n", 10)))
        elif name == "summarize_hotspots":
            result = summarize_hotspots(payload["content"], threshold_pct=float(payload.get("threshold_pct", 80.0)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline coverage delta and diff gate advisor")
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
