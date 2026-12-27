"""Git History Bus-Factor & Churn Analyzer (commit-graph-stats).

Pure Python 3.12 stdlib implementation providing:
- Repository and directory bus-factor calculation and knowledge-silo detection
- Code churn hotspot scoring across files and authors
- Temporal file-coupling discovery using co-change support and confidence
- Prioritized onboarding risk report builder
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from typing import Any

PLUGIN_ID = "superai-commit-graph-stats"


def _norm_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _normalize_commits(commits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(commits, list) or not commits:
        raise ValueError("'commits' must be a non-empty list of commit objects.")
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(commits):
        if not isinstance(raw, dict):
            raise ValueError(f"Commit entry at index {idx} must be an object.")
        author = str(raw.get("author", "")).strip() or "unknown"
        files_raw = raw.get("files") or []
        file_entries: list[dict[str, Any]] = []
        for fitem in files_raw:
            if isinstance(fitem, str):
                p = _norm_path(fitem)
                if p:
                    file_entries.append({"path": p, "added": 0, "removed": 0})
            elif isinstance(fitem, dict):
                p = _norm_path(str(fitem.get("path", "")))
                if p:
                    file_entries.append(
                        {
                            "path": p,
                            "added": max(0, int(fitem.get("added", 0) or 0)),
                            "removed": max(0, int(fitem.get("removed", 0) or 0)),
                        }
                    )
        normalized.append(
            {
                "sha": str(raw.get("sha") or f"c{idx + 1}"),
                "author": author,
                "date": str(raw.get("date") or ""),
                "files": file_entries,
            }
        )
    return normalized


def _bus_factor_from_counts(counts: Counter[str], coverage_ratio: float = 0.5) -> int:
    total = sum(counts.values())
    if total == 0:
        return 0
    threshold = total * coverage_ratio
    cumulative = 0
    factor = 0
    for _, count in counts.most_common():
        cumulative += count
        factor += 1
        if cumulative >= threshold:
            break
    return factor


def _top_dir(path: str) -> str:
    return path.split("/", 1)[0] if "/" in path else "(root)"


def compute_bus_factor(
    commits: list[dict[str, Any]],
    coverage_ratio: float = 0.5,
    silo_threshold_pct: float = 80.0,
) -> dict[str, Any]:
    """Compute repository and directory bus factor and detect single-author silos."""
    if not (0.1 <= coverage_ratio <= 1.0):
        raise ValueError("'coverage_ratio' must be between 0.1 and 1.0.")
    norm = _normalize_commits(commits)

    repo_authors: Counter[str] = Counter()
    dir_authors: dict[str, Counter[str]] = {}
    file_authors: dict[str, Counter[str]] = {}

    for commit in norm:
        author = commit["author"]
        repo_authors[author] += 1
        seen_dirs: set[str] = set()
        seen_files: set[str] = set()
        for fentry in commit["files"]:
            fpath = fentry["path"]
            if fpath not in seen_files:
                seen_files.add(fpath)
                file_authors.setdefault(fpath, Counter())[author] += 1
            dname = _top_dir(fpath)
            if dname not in seen_dirs:
                seen_dirs.add(dname)
                dir_authors.setdefault(dname, Counter())[author] += 1

    total_commits = len(norm)
    author_shares = [
        {
            "author": author,
            "commits": count,
            "share_pct": round((count / total_commits) * 100.0, 1),
        }
        for author, count in repo_authors.most_common()
    ]

    directory_factors: dict[str, dict[str, Any]] = {}
    for dname in sorted(dir_authors):
        dcounts = dir_authors[dname]
        top_author, top_hits = dcounts.most_common(1)[0]
        dtot = sum(dcounts.values())
        directory_factors[dname] = {
            "bus_factor": _bus_factor_from_counts(dcounts, coverage_ratio),
            "author_count": len(dcounts),
            "touch_count": dtot,
            "top_author": top_author,
            "top_author_share_pct": round((top_hits / dtot) * 100.0, 1),
        }

    silos: list[dict[str, Any]] = []
    for fpath, fcounts in file_authors.items():
        ftot = sum(fcounts.values())
        top_author, top_hits = fcounts.most_common(1)[0]
        share = (top_hits / ftot) * 100.0
        if share >= silo_threshold_pct:
            silos.append(
                {
                    "path": fpath,
                    "sole_or_dominant_author": top_author,
                    "share_pct": round(share, 1),
                    "commits": ftot,
                    "author_count": len(fcounts),
                }
            )
    silos.sort(key=lambda item: (-item["commits"], -item["share_pct"], item["path"]))

    repo_bf = _bus_factor_from_counts(repo_authors, coverage_ratio)
    return {
        "total_commits": total_commits,
        "author_count": len(repo_authors),
        "bus_factor": repo_bf,
        "coverage_ratio": coverage_ratio,
        "author_shares": author_shares,
        "directory_bus_factors": directory_factors,
        "knowledge_silos": silos,
        "silo_count": len(silos),
    }


def analyze_code_churn(
    commits: list[dict[str, Any]],
    top_n: int = 15,
) -> dict[str, Any]:
    """Rank files by commit frequency, line churn, and author spread."""
    if top_n < 1:
        raise ValueError("'top_n' must be >= 1.")
    norm = _normalize_commits(commits)

    stats: dict[str, dict[str, Any]] = {}
    for commit in norm:
        author = commit["author"]
        for fentry in commit["files"]:
            path = fentry["path"]
            rec = stats.setdefault(
                path,
                {"path": path, "commits": 0, "added": 0, "removed": 0, "authors": set()},
            )
            rec["commits"] += 1
            rec["added"] += fentry["added"]
            rec["removed"] += fentry["removed"]
            rec["authors"].add(author)

    hotspots: list[dict[str, Any]] = []
    for rec in stats.values():
        total_lines = rec["added"] + rec["removed"]
        author_count = len(rec["authors"])
        churn_score = round(rec["commits"] * 1.5 + math.log1p(total_lines) * 1.2 + author_count * 0.5, 2)
        hotspots.append(
            {
                "path": rec["path"],
                "commits": rec["commits"],
                "added": rec["added"],
                "removed": rec["removed"],
                "total_lines_changed": total_lines,
                "author_count": author_count,
                "churn_score": churn_score,
            }
        )
    hotspots.sort(key=lambda item: (-item["churn_score"], -item["commits"], item["path"]))

    total_lines_all = sum(h["total_lines_changed"] for h in hotspots)
    return {
        "file_count": len(hotspots),
        "total_lines_changed": total_lines_all,
        "hotspots": hotspots[:top_n],
    }


def detect_temporal_coupling(
    commits: list[dict[str, Any]],
    min_cochanges: int = 2,
    min_confidence: float = 0.5,
    max_files_per_commit: int = 25,
) -> dict[str, Any]:
    """Discover file pairs that frequently change together inside the same commit."""
    if min_cochanges < 1:
        raise ValueError("'min_cochanges' must be >= 1.")
    norm = _normalize_commits(commits)

    file_commits: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    skipped_bulk = 0

    for commit in norm:
        paths = sorted({f["path"] for f in commit["files"]})
        if len(paths) > max_files_per_commit:
            skipped_bulk += 1
            continue
        for p in paths:
            file_commits[p] += 1
        for i in range(len(paths)):
            for j in range(i + 1, len(paths)):
                pair_counts[(paths[i], paths[j])] += 1

    coupled_pairs: list[dict[str, Any]] = []
    for (fa, fb), cochanges in pair_counts.items():
        if cochanges < min_cochanges:
            continue
        conf_a_to_b = cochanges / file_commits[fa]
        conf_b_to_a = cochanges / file_commits[fb]
        max_conf = max(conf_a_to_b, conf_b_to_a)
        if max_conf < min_confidence:
            continue
        coupled_pairs.append(
            {
                "file_a": fa,
                "file_b": fb,
                "cochanges": cochanges,
                "confidence_a_to_b": round(conf_a_to_b, 3),
                "confidence_b_to_a": round(conf_b_to_a, 3),
                "coupling_strength": round(max_conf, 3),
            }
        )

    coupled_pairs.sort(key=lambda item: (-item["cochanges"], -item["coupling_strength"], item["file_a"]))
    return {
        "evaluated_commits": len(norm) - skipped_bulk,
        "skipped_bulk_commits": skipped_bulk,
        "pair_count": len(coupled_pairs),
        "pairs": coupled_pairs,
    }


def build_onboarding_risk_report(
    commits: list[dict[str, Any]],
    coverage_ratio: float = 0.5,
    min_cochanges: int = 2,
) -> dict[str, Any]:
    """Synthesize bus factor, churn, and temporal coupling into an onboarding risk report."""
    bf = compute_bus_factor(commits, coverage_ratio=coverage_ratio)
    churn = analyze_code_churn(commits, top_n=10)
    coupling = detect_temporal_coupling(commits, min_cochanges=min_cochanges)

    silo_paths = {s["path"] for s in bf["knowledge_silos"]}
    hotspot_silos = [h for h in churn["hotspots"] if h["path"] in silo_paths]

    risk_points = 0
    if bf["bus_factor"] <= 1:
        risk_points += 3
    elif bf["bus_factor"] == 2:
        risk_points += 1
    if hotspot_silos:
        risk_points += 2
    if coupling["pair_count"] >= 3:
        risk_points += 1

    risk_level = "high" if risk_points >= 4 else ("medium" if risk_points >= 2 else "low")
    recommendations: list[str] = []
    if bf["bus_factor"] <= 1:
        recommendations.append("Pair-review active modules to raise bus factor above 1.")
    if hotspot_silos:
        top_names = ", ".join(h["path"] for h in hotspot_silos[:3])
        recommendations.append(f"Document high-churn single-owner files: {top_names}.")
    if coupling["pairs"]:
        p0 = coupling["pairs"][0]
        recommendations.append(f"Investigate frequent co-change coupling between {p0['file_a']} and {p0['file_b']}.")
    if not recommendations:
        recommendations.append("Ownership and coupling appear balanced across contributors.")

    return {
        "onboarding_risk": risk_level,
        "risk_points": risk_points,
        "bus_factor": bf["bus_factor"],
        "hotspot_silos": hotspot_silos,
        "coupled_pair_count": coupling["pair_count"],
        "recommendations": recommendations,
        "summary": {
            "bus_factor_report": bf,
            "churn_report": churn,
            "coupling_report": coupling,
        },
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_bus_factor",
        "description": "Calculate repository and directory bus factor and detect single-author knowledge silos.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "coverage_ratio": {"type": "number", "default": 0.5},
                "silo_threshold_pct": {"type": "number", "default": 80.0},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "analyze_code_churn",
        "description": "Identify high-churn hotspot files by commit frequency, line delta, and author count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "top_n": {"type": "integer", "default": 15},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "detect_temporal_coupling",
        "description": "Find file pairs that frequently change together within the same commits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "min_cochanges": {"type": "integer", "default": 2},
                "min_confidence": {"type": "number", "default": 0.5},
                "max_files_per_commit": {"type": "integer", "default": 25},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "build_onboarding_risk_report",
        "description": "Synthesize bus factor, churn hotspots, and temporal coupling into an onboarding risk report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "coverage_ratio": {"type": "number", "default": 0.5},
                "min_cochanges": {"type": "integer", "default": 2},
            },
            "required": ["commits"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "compute_bus_factor":
        return compute_bus_factor(
            commits=args["commits"],
            coverage_ratio=float(args.get("coverage_ratio", 0.5)),
            silo_threshold_pct=float(args.get("silo_threshold_pct", 80.0)),
        )
    if name == "analyze_code_churn":
        return analyze_code_churn(
            commits=args["commits"],
            top_n=int(args.get("top_n", 15)),
        )
    if name == "detect_temporal_coupling":
        return detect_temporal_coupling(
            commits=args["commits"],
            min_cochanges=int(args.get("min_cochanges", 2)),
            min_confidence=float(args.get("min_confidence", 0.5)),
            max_files_per_commit=int(args.get("max_files_per_commit", 25)),
        )
    if name == "build_onboarding_risk_report":
        return build_onboarding_risk_report(
            commits=args["commits"],
            coverage_ratio=float(args.get("coverage_ratio", 0.5)),
            min_cochanges=int(args.get("min_cochanges", 2)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Git History Bus-Factor & Churn Analyzer MCP plugin")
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
