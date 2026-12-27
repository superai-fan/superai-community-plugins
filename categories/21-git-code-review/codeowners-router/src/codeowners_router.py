"""CODEOWNERS & Review Load Router (codeowners-router).

Pure Python 3.12 stdlib implementation providing:
- Git-precedence CODEOWNERS parser and glob matcher (last-match-wins)
- Team-aware, OOO/load/expertise-sensitive reviewer assignment
- Unowned orphan-path and stale-rule ownership auditor
- Review queue load-imbalance analyzer and rebalancing advisor
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import re
from typing import Any

PLUGIN_ID = "superai-codeowners-router"


@dataclass(frozen=True)
class OwnerRule:
    """Single parsed CODEOWNERS rule."""

    line_no: int
    pattern: str
    owners: tuple[str, ...]
    section: str | None
    regex_pattern: str


def _normalize_path(path: str) -> str:
    cleaned = path.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _glob_to_regex(pattern: str) -> str:
    """Translate a Git CODEOWNERS glob pattern into a full-match regex string."""
    raw = pattern.strip()
    anchored = raw.startswith("/")
    dir_only = raw.endswith("/")

    if anchored:
        raw = raw[1:]
    elif "/" in raw.rstrip("/"):
        anchored = True

    if dir_only:
        raw = raw[:-1]

    parts: list[str] = []
    idx = 0
    length = len(raw)
    while idx < length:
        ch = raw[idx]
        if ch == "*":
            if idx + 1 < length and raw[idx + 1] == "*":
                if idx + 2 < length and raw[idx + 2] == "/":
                    parts.append("(?:.*/)?")
                    idx += 3
                    continue
                parts.append(".*")
                idx += 2
                continue
            parts.append("[^/]*")
            idx += 1
        elif ch == "?":
            parts.append("[^/]")
            idx += 1
        elif ch == "[":
            end = raw.find("]", idx + 1)
            if end == -1:
                parts.append(re.escape(ch))
                idx += 1
            else:
                body = raw[idx + 1 : end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                parts.append(f"[{body}]")
                idx = end + 1
        else:
            parts.append(re.escape(ch))
            idx += 1

    core = "".join(parts)
    if raw == "*":
        return "^.+$"
    prefix = "^" if anchored else "^(?:.*/)?"
    if dir_only:
        return f"{prefix}{core}/.+$"
    return f"{prefix}{core}(?:/.*)?$"


def parse_codeowners(codeowners: str) -> tuple[list[OwnerRule], list[dict[str, Any]]]:
    """Parse CODEOWNERS text into ordered rules plus syntax/warning diagnostics."""
    if not isinstance(codeowners, str):
        raise ValueError("'codeowners' must be a string.")

    rules: list[OwnerRule] = []
    warnings: list[dict[str, Any]] = []
    current_section: str | None = None
    seen_patterns: dict[str, int] = {}

    for line_no, raw_line in enumerate(codeowners.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        section_match = re.fullmatch(r"\^?\[([^\[\]]+)\](?:\[\d+\])?(.*)", stripped)
        if section_match:
            current_section = section_match.group(1).strip()
            continue

        tokens = stripped.split()
        pattern = tokens[0]
        owners = tuple(tokens[1:])
        if not owners:
            warnings.append(
                {
                    "line": line_no,
                    "type": "empty_owners",
                    "pattern": pattern,
                    "message": f"Rule '{pattern}' clears ownership (no owners listed).",
                }
            )
        if pattern in seen_patterns:
            warnings.append(
                {
                    "line": line_no,
                    "type": "duplicate_pattern",
                    "pattern": pattern,
                    "message": f"Pattern '{pattern}' overrides earlier rule at line {seen_patterns[pattern]}.",
                }
            )
        seen_patterns[pattern] = line_no
        rules.append(
            OwnerRule(
                line_no=line_no,
                pattern=pattern,
                owners=owners,
                section=current_section,
                regex_pattern=_glob_to_regex(pattern),
            )
        )

    return rules, warnings


def match_codeowners(codeowners: str, paths: list[str]) -> dict[str, Any]:
    """Match file paths against CODEOWNERS rules using last-match-wins precedence."""
    if not isinstance(paths, list):
        raise ValueError("'paths' must be a list of file paths.")
    rules, warnings = parse_codeowners(codeowners)

    matches: list[dict[str, Any]] = []
    owner_summary: dict[str, list[str]] = {}
    unowned: list[str] = []

    for raw_path in paths:
        norm = _normalize_path(str(raw_path))
        winning: OwnerRule | None = None
        for rule in rules:
            if re.fullmatch(rule.regex_pattern, norm):
                winning = rule
        if winning and winning.owners:
            owners_list = list(winning.owners)
            matches.append(
                {
                    "path": norm,
                    "owned": True,
                    "owners": owners_list,
                    "matched_pattern": winning.pattern,
                    "matched_line": winning.line_no,
                    "section": winning.section,
                }
            )
            for owner in owners_list:
                owner_summary.setdefault(owner, []).append(norm)
        else:
            unowned.append(norm)
            matches.append(
                {
                    "path": norm,
                    "owned": False,
                    "owners": [],
                    "matched_pattern": winning.pattern if winning else None,
                    "matched_line": winning.line_no if winning else None,
                    "section": winning.section if winning else None,
                }
            )

    return {
        "matches": matches,
        "owner_summary": owner_summary,
        "unowned_paths": unowned,
        "total_paths": len(paths),
        "owned_count": len(paths) - len(unowned),
        "rule_count": len(rules),
        "warnings": warnings,
    }


def _expand_owners(owners: list[str], teams: dict[str, list[str]]) -> list[str]:
    expanded: list[str] = []
    for owner in owners:
        members = teams.get(owner)
        if members:
            for member in members:
                if member not in expanded:
                    expanded.append(member)
        elif owner not in expanded:
            expanded.append(owner)
    return expanded


def _path_expertise_bonus(
    candidate: str,
    file_path: str,
    expertise: dict[str, list[str]],
) -> float:
    hints = expertise.get(candidate, [])
    best = 0.0
    for prefix in hints:
        norm_prefix = _normalize_path(prefix)
        if norm_prefix and file_path.startswith(norm_prefix):
            best = max(best, 2.0 + len(norm_prefix) / 100.0)
    return best


def route_reviewers(
    codeowners: str,
    changed_files: list[str | dict[str, Any]],
    teams: dict[str, list[str]] | None = None,
    ooo: list[str] | None = None,
    current_load: dict[str, int | float] | None = None,
    expertise: dict[str, list[str]] | None = None,
    authors: list[str] | None = None,
    min_reviewers: int = 1,
    max_per_reviewer: int = 4,
    fallback_pool: list[str] | None = None,
) -> dict[str, Any]:
    """Assign optimal reviewers respecting ownership, OOO, author exclusion, load, and expertise."""
    if not isinstance(changed_files, list):
        raise ValueError("'changed_files' must be a list.")
    if min_reviewers < 1:
        raise ValueError("'min_reviewers' must be >= 1.")

    team_map = teams or {}
    ooo_set = set(ooo or [])
    author_set = set(authors or [])
    load_map: dict[str, float] = {k: float(v) for k, v in (current_load or {}).items()}
    exp_map = expertise or {}
    fallback = fallback_pool or []

    file_records: list[tuple[str, float]] = []
    for entry in changed_files:
        if isinstance(entry, str):
            file_records.append((_normalize_path(entry), 10.0))
        elif isinstance(entry, dict):
            path_val = _normalize_path(str(entry.get("path", "")))
            weight = float(entry.get("lines_changed", entry.get("weight", 10.0)))
            file_records.append((path_val, max(weight, 1.0)))
        else:
            raise ValueError("Each item in 'changed_files' must be a path string or object.")

    matched = match_codeowners(codeowners, [p for p, _ in file_records])
    file_assignments: list[dict[str, Any]] = []
    reviewer_files: dict[str, list[str]] = {}
    assigned_counts: dict[str, int] = {}
    unassigned_files: list[str] = []

    for (path_val, weight), match_info in zip(file_records, matched["matches"]):
        raw_candidates = _expand_owners(match_info["owners"], team_map)
        if not raw_candidates:
            raw_candidates = _expand_owners(fallback, team_map)

        eligible = [
            cand
            for cand in raw_candidates
            if cand not in ooo_set
            and cand not in author_set
            and assigned_counts.get(cand, 0) < max_per_reviewer
        ]

        if not eligible and fallback:
            for cand in _expand_owners(fallback, team_map):
                if cand not in ooo_set and cand not in author_set and cand not in eligible:
                    if assigned_counts.get(cand, 0) < max_per_reviewer:
                        eligible.append(cand)

        scored: list[tuple[float, str, dict[str, Any]]] = []
        for cand in eligible:
            base_load = load_map.get(cand, 0.0)
            session_load = float(assigned_counts.get(cand, 0)) * 1.5
            bonus = _path_expertise_bonus(cand, path_val, exp_map)
            score = base_load + session_load - bonus
            scored.append(
                (
                    score,
                    cand,
                    {
                        "reviewer": cand,
                        "score": round(score, 3),
                        "base_load": base_load,
                        "expertise_bonus": round(bonus, 3),
                    },
                )
            )
        scored.sort(key=lambda item: (item[0], item[1]))
        chosen = [item[1] for item in scored[:min_reviewers]]
        rationale = [item[2] for item in scored[:min_reviewers]]

        if not chosen:
            unassigned_files.append(path_val)
        else:
            for rev in chosen:
                assigned_counts[rev] = assigned_counts.get(rev, 0) + 1
                load_map[rev] = load_map.get(rev, 0.0) + max(weight / 100.0, 0.25)
                reviewer_files.setdefault(rev, []).append(path_val)

        file_assignments.append(
            {
                "path": path_val,
                "weight": weight,
                "owners": match_info["owners"],
                "assigned": chosen,
                "rationale": rationale,
            }
        )

    all_reviewers = sorted(reviewer_files.keys())
    return {
        "recommended_reviewers": all_reviewers,
        "assignments": file_assignments,
        "reviewer_files": reviewer_files,
        "unassigned_files": unassigned_files,
        "skipped_ooo": sorted(ooo_set),
        "excluded_authors": sorted(author_set),
        "warnings": matched["warnings"],
    }


def audit_orphan_paths(
    codeowners: str,
    repo_paths: list[str],
    churn_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Audit repository paths for missing ownership and directory coverage metrics."""
    if not isinstance(repo_paths, list):
        raise ValueError("'repo_paths' must be a list of file paths.")

    matched = match_codeowners(codeowners, repo_paths)
    churn_map = {_normalize_path(k): int(v) for k, v in (churn_counts or {}).items()}

    dir_totals: dict[str, int] = {}
    dir_owned: dict[str, int] = {}
    orphan_details: list[dict[str, Any]] = []

    for item in matched["matches"]:
        path_val = item["path"]
        top_dir = path_val.split("/", 1)[0] if "/" in path_val else "(root)"
        dir_totals[top_dir] = dir_totals.get(top_dir, 0) + 1
        if item["owned"]:
            dir_owned[top_dir] = dir_owned.get(top_dir, 0) + 1
        else:
            orphan_details.append(
                {
                    "path": path_val,
                    "directory": top_dir,
                    "churn": churn_map.get(path_val, 0),
                    "reason": "explicitly_cleared" if item["matched_pattern"] else "no_matching_rule",
                }
            )

    orphan_details.sort(key=lambda rec: (-rec["churn"], rec["path"]))
    coverage_by_dir: dict[str, dict[str, Any]] = {}
    for dname in sorted(dir_totals):
        tot = dir_totals[dname]
        own = dir_owned.get(dname, 0)
        coverage_by_dir[dname] = {
            "total": tot,
            "owned": own,
            "unowned": tot - own,
            "coverage_pct": round((own / tot) * 100.0, 1) if tot else 100.0,
        }

    total_files = len(repo_paths)
    coverage_pct = round((matched["owned_count"] / total_files) * 100.0, 1) if total_files else 100.0
    return {
        "total_paths": total_files,
        "owned_count": matched["owned_count"],
        "orphan_count": len(orphan_details),
        "coverage_pct": coverage_pct,
        "orphan_paths": orphan_details,
        "coverage_by_directory": coverage_by_dir,
        "rule_warnings": matched["warnings"],
    }


def analyze_review_load(
    open_reviews: dict[str, int | float],
    overload_threshold: float = 5.0,
    capacity: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Analyze reviewer workload balance, overload alerts, and rebalancing moves."""
    if not isinstance(open_reviews, dict) or not open_reviews:
        raise ValueError("'open_reviews' must be a non-empty mapping of reviewer -> load.")

    cap_map = {k: float(v) for k, v in (capacity or {}).items()}
    entries: list[dict[str, Any]] = []
    ratios: list[float] = []

    for reviewer, raw_load in sorted(open_reviews.items()):
        load = float(raw_load)
        if load < 0:
            raise ValueError(f"Load for '{reviewer}' cannot be negative.")
        cap = cap_map.get(reviewer, float(overload_threshold))
        if cap <= 0:
            raise ValueError(f"Capacity for '{reviewer}' must be positive.")
        util = load / cap
        ratios.append(util)
        status = "overloaded" if load > cap else ("busy" if util >= 0.8 else "healthy")
        entries.append(
            {
                "reviewer": reviewer,
                "load": load,
                "capacity": cap,
                "utilization_pct": round(util * 100.0, 1),
                "status": status,
            }
        )

    values = [item["load"] for item in entries]
    mean_load = sum(values) / len(values)
    max_load = max(values)
    min_load = min(values)
    imbalance_ratio = round(max_load / min_load, 2) if min_load > 0 else (round(max_load, 2) if max_load > 0 else 1.0)

    overloaded = [item for item in entries if item["status"] == "overloaded"]
    underloaded = sorted(
        [item for item in entries if item["load"] < item["capacity"]],
        key=lambda item: item["load"] / item["capacity"],
    )

    suggestions: list[dict[str, Any]] = []
    for donor in overloaded:
        excess = donor["load"] - donor["capacity"]
        for receiver in underloaded:
            if excess <= 0:
                break
            headroom = receiver["capacity"] - receiver["load"]
            if headroom <= 0 or receiver["reviewer"] == donor["reviewer"]:
                continue
            move = round(min(excess, headroom), 2)
            suggestions.append(
                {
                    "from": donor["reviewer"],
                    "to": receiver["reviewer"],
                    "shift_load": move,
                }
            )
            excess -= move
            receiver["load"] += move

    return {
        "reviewer_count": len(entries),
        "total_load": round(sum(values), 2),
        "mean_load": round(mean_load, 2),
        "imbalance_ratio": imbalance_ratio,
        "overloaded_reviewers": [item["reviewer"] for item in overloaded],
        "members": entries,
        "rebalance_suggestions": suggestions,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_codeowners",
        "description": "Match file paths against CODEOWNERS rules using Git last-match-wins precedence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "codeowners": {"type": "string"},
                "paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["codeowners", "paths"],
        },
    },
    {
        "name": "route_reviewers",
        "description": "Assign reviewers balancing ownership, team expansion, OOO, author exclusion, load, and expertise.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "codeowners": {"type": "string"},
                "changed_files": {"type": "array"},
                "teams": {"type": "object"},
                "ooo": {"type": "array", "items": {"type": "string"}},
                "current_load": {"type": "object"},
                "expertise": {"type": "object"},
                "authors": {"type": "array", "items": {"type": "string"}},
                "min_reviewers": {"type": "integer", "default": 1},
                "max_per_reviewer": {"type": "integer", "default": 4},
                "fallback_pool": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["codeowners", "changed_files"],
        },
    },
    {
        "name": "audit_orphan_paths",
        "description": "Audit repository paths for missing ownership and directory coverage percentages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "codeowners": {"type": "string"},
                "repo_paths": {"type": "array", "items": {"type": "string"}},
                "churn_counts": {"type": "object"},
            },
            "required": ["codeowners", "repo_paths"],
        },
    },
    {
        "name": "analyze_review_load",
        "description": "Analyze reviewer workload balance, overload alerts, and rebalancing suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "open_reviews": {"type": "object"},
                "overload_threshold": {"type": "number", "default": 5.0},
                "capacity": {"type": "object"},
            },
            "required": ["open_reviews"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "match_codeowners":
        return match_codeowners(codeowners=args["codeowners"], paths=args["paths"])
    if name == "route_reviewers":
        return route_reviewers(
            codeowners=args["codeowners"],
            changed_files=args["changed_files"],
            teams=args.get("teams"),
            ooo=args.get("ooo"),
            current_load=args.get("current_load"),
            expertise=args.get("expertise"),
            authors=args.get("authors"),
            min_reviewers=int(args.get("min_reviewers", 1)),
            max_per_reviewer=int(args.get("max_per_reviewer", 4)),
            fallback_pool=args.get("fallback_pool"),
        )
    if name == "audit_orphan_paths":
        return audit_orphan_paths(
            codeowners=args["codeowners"],
            repo_paths=args["repo_paths"],
            churn_counts=args.get("churn_counts"),
        )
    if name == "analyze_review_load":
        return analyze_review_load(
            open_reviews=args["open_reviews"],
            overload_threshold=float(args.get("overload_threshold", 5.0)),
            capacity=args.get("capacity"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="CODEOWNERS & Review Load Router MCP plugin")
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
