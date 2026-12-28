"""Oversized PR Slicer & Stack Planner (pr-size-splitter).

Pure Python 3.12 stdlib implementation providing:
- Unified diff parser extracting file records, hunks, and churn stats
- PR size grading (XS..XXL) and risk hotspot scorer
- Dependency- and directory-aware stacked PR slice planner
- Markdown stack plan renderer
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-pr-size-splitter"

_HUNK_PATTERN = r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)"
_DIFF_HEADER_PATTERN = r"^diff --git a/(.+) b/(.+)$"

_LAYER_PRIORITY: dict[str, int] = {
    "schema": 0,
    "config": 1,
    "core": 2,
    "api": 3,
    "ui": 4,
    "test": 5,
    "docs": 6,
}

_HIGH_RISK_TOKENS = ("auth", "security", "crypto", "migration", "schema", "payment", "billing", "permission", "deploy")


def _clean_diff_path(raw: str) -> str:
    cleaned = raw.strip().replace("\\", "/")
    if cleaned.startswith(("a/", "b/")):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _classify_layer(path: str) -> str:
    lower = path.lower()
    if lower.endswith((".md", ".rst", ".txt")) or "/docs/" in f"/{lower}":
        return "docs"
    if "test" in lower.split("/")[-1] or lower.startswith("tests/") or "/tests/" in lower:
        return "test"
    if "migration" in lower or "schema" in lower or lower.endswith(".sql"):
        return "schema"
    if lower.endswith((".json", ".toml", ".yaml", ".yml", ".ini", ".cfg")) or "config" in lower:
        return "config"
    if "/ui/" in f"/{lower}" or "/components/" in f"/{lower}" or lower.endswith((".css", ".scss", ".tsx", ".jsx", ".html")):
        return "ui"
    if "/api/" in f"/{lower}" or "/routes/" in f"/{lower}" or "/handlers/" in f"/{lower}":
        return "api"
    return "core"


def parse_unified_diff(diff_text: str) -> dict[str, Any]:
    """Parse a unified diff string into structured file records and hunk stats."""
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise ValueError("'diff_text' must be a non-empty unified diff string.")

    lines = diff_text.replace("\r\n", "\n").split("\n")
    files: list[dict[str, Any]] = []
    cur_file: dict[str, Any] | None = None
    cur_hunk: dict[str, Any] | None = None

    def flush_file() -> None:
        nonlocal cur_file, cur_hunk
        if cur_file is None:
            return
        if cur_hunk is not None:
            cur_file["hunks"].append(cur_hunk)
            cur_hunk = None
        cur_file["total_changed"] = cur_file["added"] + cur_file["removed"]
        cur_file["hunk_count"] = len(cur_file["hunks"])
        cur_file["layer"] = _classify_layer(cur_file["path"])
        files.append(cur_file)
        cur_file = None

    for line in lines:
        git_match = re.match(_DIFF_HEADER_PATTERN, line)
        if git_match:
            flush_file()
            new_path = _clean_diff_path(git_match.group(2))
            old_path = _clean_diff_path(git_match.group(1))
            cur_file = {
                "path": new_path,
                "old_path": old_path,
                "change_type": "modified",
                "added": 0,
                "removed": 0,
                "hunks": [],
            }
            continue

        if line.startswith("--- ") and cur_file is None:
            cur_file = {
                "path": _clean_diff_path(line[4:]),
                "old_path": _clean_diff_path(line[4:]),
                "change_type": "modified",
                "added": 0,
                "removed": 0,
                "hunks": [],
            }
            continue

        if cur_file is None:
            continue

        if line.startswith("new file mode"):
            cur_file["change_type"] = "added"
        elif line.startswith("deleted file mode"):
            cur_file["change_type"] = "deleted"
        elif line.startswith("rename to "):
            cur_file["change_type"] = "renamed"
            cur_file["path"] = _clean_diff_path(line[10:])
        elif line.startswith("+++ ") and line[4:].strip() != "/dev/null":
            cur_file["path"] = _clean_diff_path(line[4:])
        elif line.startswith("@@ "):
            if cur_hunk is not None:
                cur_file["hunks"].append(cur_hunk)
            h_match = re.match(_HUNK_PATTERN, line)
            if h_match:
                cur_hunk = {
                    "old_start": int(h_match.group(1)),
                    "old_lines": int(h_match.group(2) or "1"),
                    "new_start": int(h_match.group(3)),
                    "new_lines": int(h_match.group(4) or "1"),
                    "context": h_match.group(5).strip(),
                    "added": 0,
                    "removed": 0,
                }
        elif cur_hunk is not None:
            if line.startswith("+") and not line.startswith("+++"):
                cur_file["added"] += 1
                cur_hunk["added"] += 1
            elif line.startswith("-") and not line.startswith("---"):
                cur_file["removed"] += 1
                cur_hunk["removed"] += 1

    flush_file()
    total_added = sum(f["added"] for f in files)
    total_removed = sum(f["removed"] for f in files)
    return {
        "file_count": len(files),
        "total_added": total_added,
        "total_removed": total_removed,
        "total_changed": total_added + total_removed,
        "files": files,
    }


def _size_bucket(total_changed: int) -> str:
    if total_changed <= 30:
        return "XS"
    if total_changed <= 100:
        return "S"
    if total_changed <= 250:
        return "M"
    if total_changed <= 500:
        return "L"
    if total_changed <= 1000:
        return "XL"
    return "XXL"


def _file_risk_score(file_rec: dict[str, Any]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    lower = file_rec["path"].lower()
    matched_tokens = [tok for tok in _HIGH_RISK_TOKENS if tok in lower]
    if matched_tokens:
        score += 3.0 + min(2.0, len(matched_tokens) * 0.5)
        reasons.append(f"sensitive path ({', '.join(matched_tokens[:3])})")
    if file_rec["layer"] == "schema":
        score += 2.5
        reasons.append("schema/migration change")
    if file_rec["change_type"] == "deleted":
        score += 1.5
        reasons.append("file deletion")
    churn = file_rec["total_changed"]
    if churn >= 200:
        score += 2.5
        reasons.append(f"high churn ({churn} lines)")
    elif churn >= 80:
        score += 1.2
        reasons.append(f"moderate churn ({churn} lines)")
    return round(score, 2), reasons


def score_pr_risk(diff_text: str, target_max_lines: int = 300) -> dict[str, Any]:
    """Score PR size grade, risk hotspots, and test/docs coverage balance."""
    parsed = parse_unified_diff(diff_text)
    total_changed = parsed["total_changed"]
    grade = _size_bucket(total_changed)

    layer_lines: dict[str, int] = {}
    hotspots: list[dict[str, Any]] = []
    for f in parsed["files"]:
        layer_lines[f["layer"]] = layer_lines.get(f["layer"], 0) + f["total_changed"]
        rscore, reasons = _file_risk_score(f)
        if rscore > 0:
            hotspots.append(
                {
                    "path": f["path"],
                    "layer": f["layer"],
                    "total_changed": f["total_changed"],
                    "risk_score": rscore,
                    "reasons": reasons,
                }
            )
    hotspots.sort(key=lambda item: (-item["risk_score"], -item["total_changed"]))

    code_lines = sum(v for k, v in layer_lines.items() if k not in {"test", "docs"})
    test_lines = layer_lines.get("test", 0)
    test_ratio = round(test_lines / code_lines, 2) if code_lines > 0 else 1.0

    warnings: list[str] = []
    if total_changed > target_max_lines:
        warnings.append(f"Diff changes {total_changed} lines (target <= {target_max_lines}); consider splitting.")
    if code_lines >= 50 and test_lines == 0:
        warnings.append("Production code changed without accompanying test diff.")
    if any(h["risk_score"] >= 3.0 for h in hotspots):
        warnings.append("Sensitive/high-risk paths detected; assign domain reviewer.")

    max_risk = hotspots[0]["risk_score"] if hotspots else 0.0
    if max_risk >= 4.0 or grade in {"XL", "XXL"}:
        risk_level = "high"
    elif max_risk >= 2.0 or grade == "L" or warnings:
        risk_level = "medium"
    else:
        risk_level = "low"

    return {
        "size_grade": grade,
        "risk_level": risk_level,
        "total_changed": total_changed,
        "file_count": parsed["file_count"],
        "layer_lines": layer_lines,
        "test_to_code_ratio": test_ratio,
        "should_split": total_changed > target_max_lines and parsed["file_count"] > 1,
        "hotspots": hotspots[:10],
        "warnings": warnings,
    }


def _group_dir(path: str) -> str:
    parts = path.split("/")
    if len(parts) <= 1:
        return "(root)"
    return "/".join(parts[: min(2, len(parts) - 1)])


def _order_files_by_deps(
    group_files: list[dict[str, Any]],
    file_deps: dict[str, list[str]],
) -> list[dict[str, Any]]:
    by_path = {f["path"]: f for f in group_files}
    remaining = list(by_path.keys())
    key_set = set(remaining)
    placed: set[str] = set()
    ordered: list[dict[str, Any]] = []

    while remaining:
        ready = [
            p for p in remaining
            if all(d in placed for d in file_deps.get(p, []) if d in key_set)
        ]
        if not ready:
            ready = remaining
        ready.sort(key=lambda p: (-by_path[p]["total_changed"], p))
        pick = ready[0]
        ordered.append(by_path[pick])
        placed.add(pick)
        remaining.remove(pick)
    return ordered


def _order_clusters_by_deps(
    cluster_keys: list[str],
    cluster_meta: dict[str, dict[str, Any]],
    dependencies: dict[str, list[str]],
) -> list[str]:
    remaining = list(cluster_keys)
    ordered: list[str] = []
    key_set = set(cluster_keys)
    placed: set[str] = set()

    def sort_key(k: str) -> tuple[int, str]:
        return (_LAYER_PRIORITY.get(cluster_meta[k]["layer"], 2), k)

    while remaining:
        ready = []
        for k in remaining:
            deps = [d for d in dependencies.get(k, []) if d in key_set]
            if all(d in placed for d in deps):
                ready.append(k)
        if not ready:
            ready = remaining
        ready.sort(key=sort_key)
        pick = ready[0]
        ordered.append(pick)
        placed.add(pick)
        remaining.remove(pick)
    return ordered


def plan_stacked_prs(
    diff_text: str,
    max_lines_per_slice: int = 250,
    max_files_per_slice: int = 6,
    dependency_map: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Cluster changed files and partition them into ordered stacked PR slices."""
    if max_lines_per_slice < 20:
        raise ValueError("'max_lines_per_slice' must be >= 20.")
    if max_files_per_slice < 1:
        raise ValueError("'max_files_per_slice' must be >= 1.")

    parsed = parse_unified_diff(diff_text)
    if not parsed["files"]:
        return {
            "slice_count": 0,
            "total_changed": 0,
            "max_lines_per_slice": max_lines_per_slice,
            "slices": [],
        }

    file_deps: dict[str, list[str]] = {
        _clean_diff_path(k): [_clean_diff_path(v) for v in vals]
        for k, vals in (dependency_map or {}).items()
    }

    clusters: dict[str, dict[str, Any]] = {}
    file_to_cluster: dict[str, str] = {}
    for rec in parsed["files"]:
        key = f"{rec['layer']}:{_group_dir(rec['path'])}"
        entry = clusters.setdefault(key, {"layer": rec["layer"], "dir": _group_dir(rec["path"]), "files": [], "lines": 0})
        entry["files"].append(rec)
        entry["lines"] += rec["total_changed"]
        file_to_cluster[rec["path"]] = key

    cluster_deps: dict[str, list[str]] = {}
    for src_path, deps in file_deps.items():
        c_src = file_to_cluster.get(src_path)
        if not c_src:
            continue
        for dep_path in deps:
            c_dep = file_to_cluster.get(dep_path)
            if c_dep and c_dep != c_src:
                cluster_deps.setdefault(c_src, [])
                if c_dep not in cluster_deps[c_src]:
                    cluster_deps[c_src].append(c_dep)

    ordered_keys = _order_clusters_by_deps(list(clusters.keys()), clusters, cluster_deps)
    slices: list[dict[str, Any]] = []
    cur_files: list[dict[str, Any]] = []
    cur_lines = 0
    cur_layers: list[str] = []

    def commit_slice() -> None:
        nonlocal cur_files, cur_lines, cur_layers
        if not cur_files:
            return
        idx = len(slices) + 1
        primary_layer = cur_layers[0] if cur_layers else "core"
        risk_scores = [_file_risk_score(f)[0] for f in cur_files]
        slices.append(
            {
                "slice_id": f"PR-{idx}",
                "order": idx,
                "depends_on": f"PR-{idx - 1}" if idx > 1 else "base",
                "title": f"[{idx}] {primary_layer}: {len(cur_files)} file(s), {cur_lines} lines",
                "primary_layer": primary_layer,
                "layers": sorted(set(cur_layers)),
                "line_count": cur_lines,
                "size_grade": _size_bucket(cur_lines),
                "max_file_risk": max(risk_scores) if risk_scores else 0.0,
                "files": [f["path"] for f in cur_files],
            }
        )
        cur_files = []
        cur_lines = 0
        cur_layers = []

    for ckey in ordered_keys:
        group = clusters[ckey]
        group_files = _order_files_by_deps(group["files"], file_deps)
        if cur_files and (
            cur_lines + group["lines"] > max_lines_per_slice
            or len(cur_files) + len(group_files) > max_files_per_slice
        ):
            commit_slice()

        for frec in group_files:
            if cur_files and (
                cur_lines + frec["total_changed"] > max_lines_per_slice
                or len(cur_files) + 1 > max_files_per_slice
            ):
                commit_slice()
            cur_files.append(frec)
            cur_lines += frec["total_changed"]
            cur_layers.append(frec["layer"])

    commit_slice()
    return {
        "slice_count": len(slices),
        "total_changed": parsed["total_changed"],
        "max_lines_per_slice": max_lines_per_slice,
        "slices": slices,
    }


def render_stack_markdown(
    diff_text: str,
    max_lines_per_slice: int = 250,
    max_files_per_slice: int = 6,
    dependency_map: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Render a stacked PR plan and risk summary as Markdown."""
    risk = score_pr_risk(diff_text, target_max_lines=max_lines_per_slice)
    plan = plan_stacked_prs(
        diff_text,
        max_lines_per_slice=max_lines_per_slice,
        max_files_per_slice=max_files_per_slice,
        dependency_map=dependency_map,
    )
    lines = [
        "## Stacked PR Plan",
        "",
        f"- **Original Size**: `{risk['size_grade']}` ({risk['total_changed']} lines across {risk['file_count']} files)",
        f"- **Risk Level**: `{risk['risk_level']}` | **Test/Code Ratio**: `{risk['test_to_code_ratio']}`",
        f"- **Planned Slices**: {plan['slice_count']} (budget <= {max_lines_per_slice} lines/slice)",
        "",
    ]
    for sl in plan["slices"]:
        lines.append(f"### {sl['slice_id']} — {sl['title']} (`{sl['size_grade']}`, base: `{sl['depends_on']}`)")
        for fpath in sl["files"]:
            lines.append(f"- `{fpath}`")
        lines.append("")
    if risk["warnings"]:
        lines.append("### Review Warnings")
        for warn in risk["warnings"]:
            lines.append(f"- {warn}")
        lines.append("")
    return {
        "plan": plan,
        "risk": risk,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_unified_diff",
        "description": "Parse a unified diff into structured file records, hunks, and churn totals.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
    {
        "name": "score_pr_risk",
        "description": "Grade PR size (XS..XXL), detect sensitive hotspots, and check test/code balance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "target_max_lines": {"type": "integer", "default": 300},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "plan_stacked_prs",
        "description": "Partition an oversized unified diff into ordered stacked PR slices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "max_lines_per_slice": {"type": "integer", "default": 250},
                "max_files_per_slice": {"type": "integer", "default": 6},
                "dependency_map": {"type": "object"},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "render_stack_markdown",
        "description": "Render a stacked PR plan and risk summary as reviewer-friendly Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "max_lines_per_slice": {"type": "integer", "default": 250},
                "max_files_per_slice": {"type": "integer", "default": 6},
                "dependency_map": {"type": "object"},
            },
            "required": ["diff_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "parse_unified_diff":
        return parse_unified_diff(diff_text=args["diff_text"])
    if name == "score_pr_risk":
        return score_pr_risk(
            diff_text=args["diff_text"],
            target_max_lines=int(args.get("target_max_lines", 300)),
        )
    if name == "plan_stacked_prs":
        return plan_stacked_prs(
            diff_text=args["diff_text"],
            max_lines_per_slice=int(args.get("max_lines_per_slice", 250)),
            max_files_per_slice=int(args.get("max_files_per_slice", 6)),
            dependency_map=args.get("dependency_map"),
        )
    if name == "render_stack_markdown":
        return render_stack_markdown(
            diff_text=args["diff_text"],
            max_lines_per_slice=int(args.get("max_lines_per_slice", 250)),
            max_files_per_slice=int(args.get("max_files_per_slice", 6)),
            dependency_map=args.get("dependency_map"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Oversized PR Slicer & Stack Planner MCP plugin")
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
