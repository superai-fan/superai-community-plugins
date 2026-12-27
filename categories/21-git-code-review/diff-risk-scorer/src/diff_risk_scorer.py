"""Change-Risk & Blast-Radius PR Scorer (diff-risk-scorer).

Pure Python 3.12 stdlib implementation providing:
- File criticality scoring (auth, billing, migration, infra, config, docs, tests)
- Directory Shannon scatter-entropy calculator
- Paired-test gap and historical hotspot overlap scoring
- Mitigation advisor and Markdown PR risk scorecard renderer
"""

from __future__ import annotations

import argparse
import json
import math
from typing import Any

PLUGIN_ID = "superai-diff-risk-scorer"

_CRITICALITY_WEIGHTS: tuple[tuple[str, float], ...] = (
    ("migration", 1.0),
    ("schema", 0.95),
    ("auth", 0.95),
    ("security", 0.95),
    ("crypto", 0.95),
    ("billing", 0.90),
    ("payment", 0.90),
    ("permission", 0.85),
    ("deploy", 0.80),
    ("infra", 0.75),
    ("config", 0.65),
    ("api", 0.60),
)


def _norm_path(path: str) -> str:
    return str(path).replace("\\", "/").strip().lstrip("/")


def _normalize_files(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(files, list) or not files:
        raise ValueError("'files' must be a non-empty list of {path, added, removed} objects.")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(files):
        if not isinstance(raw, dict):
            raise ValueError(f"File entry at index {idx} must be an object.")
        path = _norm_path(str(raw.get("path", "")))
        if not path:
            raise ValueError(f"File entry at index {idx} is missing 'path'.")
        added = max(0, int(raw.get("added", 0) or 0))
        removed = max(0, int(raw.get("removed", 0) or 0))
        norm.append({"path": path, "added": added, "removed": removed, "total": added + removed})
    return norm


def _is_test_or_doc(path: str) -> tuple[bool, bool]:
    low = path.lower()
    is_doc = low.endswith((".md", ".rst", ".txt")) or low.startswith("docs/")
    is_test = low.startswith("tests/") or "/tests/" in low or low.rsplit("/", 1)[-1].startswith("test_")
    return is_test, is_doc


def _file_criticality(path: str) -> float:
    low = path.lower()
    is_test, is_doc = _is_test_or_doc(path)
    if is_doc:
        return 0.05
    if is_test:
        return 0.10
    best = 0.35
    for token, weight in _CRITICALITY_WEIGHTS:
        if token in low:
            best = max(best, weight)
    return best


def _top_dir(path: str) -> str:
    parts = path.split("/")
    if len(parts) <= 1:
        return "(root)"
    return "/".join(parts[: min(2, len(parts) - 1)])


def compute_scatter_entropy(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Shannon entropy of changed lines across directories."""
    norm = _normalize_files(files)
    dir_weights: dict[str, float] = {}
    for f in norm:
        d = _top_dir(f["path"])
        dir_weights[d] = dir_weights.get(d, 0.0) + max(f["total"], 1)

    total = sum(dir_weights.values())
    entropy = 0.0
    for w in dir_weights.values():
        p = w / total
        entropy -= p * math.log2(p)
    max_entropy = math.log2(len(dir_weights)) if len(dir_weights) > 1 else 1.0
    normalized = entropy / max_entropy if max_entropy > 0 else 0.0

    return {
        "directory_count": len(dir_weights),
        "entropy_bits": round(entropy, 3),
        "normalized_entropy": round(min(1.0, normalized), 3),
        "directories": {k: int(v) for k, v in sorted(dir_weights.items())},
    }


def score_change_risk(
    files: list[dict[str, Any]],
    hotspots: list[str] | None = None,
) -> dict[str, Any]:
    """Compute overall 0..100 PR change risk score and factor breakdown."""
    norm = _normalize_files(files)
    hotspot_set = {_norm_path(h) for h in (hotspots or [])}

    total_lines = sum(f["total"] for f in norm)
    total_removed = sum(f["removed"] for f in norm)
    prod_lines = 0
    test_lines = 0
    max_crit = 0.0
    hotspot_hits: list[str] = []

    for f in norm:
        is_test, is_doc = _is_test_or_doc(f["path"])
        if is_test:
            test_lines += f["total"]
        elif not is_doc:
            prod_lines += f["total"]
        max_crit = max(max_crit, _file_criticality(f["path"]))
        if f["path"] in hotspot_set:
            hotspot_hits.append(f["path"])

    scatter = compute_scatter_entropy(files)

    # Factor scores summing up to 100
    size_pts = min(22.0, math.log1p(total_lines) * 3.4)
    crit_pts = max_crit * 28.0
    scatter_pts = scatter["normalized_entropy"] * (16.0 if scatter["directory_count"] >= 2 else 2.0)
    delete_ratio = (total_removed / total_lines) if total_lines > 0 else 0.0
    churn_pts = min(12.0, delete_ratio * 14.0)
    test_gap_pts = 12.0 if (prod_lines >= 30 and test_lines == 0) else (5.0 if prod_lines >= 100 and test_lines < prod_lines * 0.15 else 0.0)
    hotspot_pts = min(10.0, len(hotspot_hits) * 5.0)

    total_score = round(min(100.0, size_pts + crit_pts + scatter_pts + churn_pts + test_gap_pts + hotspot_pts), 1)
    if total_score >= 75.0:
        tier = "critical"
    elif total_score >= 55.0:
        tier = "high"
    elif total_score >= 30.0:
        tier = "medium"
    else:
        tier = "low"

    return {
        "risk_score": total_score,
        "risk_tier": tier,
        "total_lines": total_lines,
        "prod_lines": prod_lines,
        "test_lines": test_lines,
        "directory_count": scatter["directory_count"],
        "hotspot_hits": sorted(hotspot_hits),
        "factors": {
            "size": round(size_pts, 1),
            "criticality": round(crit_pts, 1),
            "scatter": round(scatter_pts, 1),
            "delete_churn": round(churn_pts, 1),
            "missing_tests": round(test_gap_pts, 1),
            "hotspot_overlap": round(hotspot_pts, 1),
        },
    }


def recommend_mitigations(
    files: list[dict[str, Any]],
    hotspots: list[str] | None = None,
) -> dict[str, Any]:
    """Recommend concrete review and rollout mitigations based on risk score."""
    risk = score_change_risk(files, hotspots=hotspots)
    f = risk["factors"]
    actions: list[str] = []

    if risk["risk_tier"] in {"high", "critical"}:
        actions.append("Require at least 2 reviewers including a domain owner.")
        actions.append("Roll out behind a feature flag or canary stage with rollback plan.")
    if f["missing_tests"] >= 5.0:
        actions.append("Add paired unit/integration tests covering modified production code.")
    if f["scatter"] >= 10.0:
        actions.append("Consider splitting PR into smaller single-directory stacked PRs.")
    if f["criticality"] >= 22.0:
        actions.append("Schedule security/schema sign-off before merging.")
    if f["hotspot_overlap"] > 0:
        actions.append(f"Highlight historical hotspot file(s) during review: {', '.join(risk['hotspot_hits'])}.")
    if not actions:
        actions.append("Standard single-reviewer approval is sufficient.")

    min_reviewers = 2 if risk["risk_tier"] in {"high", "critical"} else 1
    return {
        "risk_score": risk["risk_score"],
        "risk_tier": risk["risk_tier"],
        "recommended_min_reviewers": min_reviewers,
        "mitigations": actions,
    }


def render_risk_badge_report(
    files: list[dict[str, Any]],
    hotspots: list[str] | None = None,
    pr_title: str = "Pull Request",
) -> dict[str, Any]:
    """Render a concise Markdown risk assessment scorecard."""
    risk = score_change_risk(files, hotspots=hotspots)
    mit = recommend_mitigations(files, hotspots=hotspots)
    lines = [
        f"## Change-Risk Scorecard: {pr_title}",
        "",
        f"- **Risk Score**: `{risk['risk_score']}/100` (`{risk['risk_tier'].upper()}`)",
        f"- **Min Reviewers**: {mit['recommended_min_reviewers']} | **Lines**: {risk['total_lines']} (prod={risk['prod_lines']}, test={risk['test_lines']})",
        "",
        "### Factor Breakdown",
    ]
    for name, pts in risk["factors"].items():
        lines.append(f"- `{name}`: `{pts}` pts")
    lines.extend(["", "### Recommended Mitigations"])
    for act in mit["mitigations"]:
        lines.append(f"- {act}")

    return {
        "risk": risk,
        "mitigations": mit,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_change_risk",
        "description": "Compute 0..100 PR change risk score and factor breakdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array"},
                "hotspots": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "compute_scatter_entropy",
        "description": "Compute Shannon entropy of changed lines across directories.",
        "inputSchema": {
            "type": "object",
            "properties": {"files": {"type": "array"}},
            "required": ["files"],
        },
    },
    {
        "name": "recommend_mitigations",
        "description": "Suggest review and rollout mitigations tailored to PR risk factors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array"},
                "hotspots": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "render_risk_badge_report",
        "description": "Render a Markdown PR change-risk scorecard and mitigations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array"},
                "hotspots": {"type": "array", "items": {"type": "string"}},
                "pr_title": {"type": "string", "default": "Pull Request"},
            },
            "required": ["files"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "score_change_risk":
        return score_change_risk(files=args["files"], hotspots=args.get("hotspots"))
    if name == "compute_scatter_entropy":
        return compute_scatter_entropy(files=args["files"])
    if name == "recommend_mitigations":
        return recommend_mitigations(files=args["files"], hotspots=args.get("hotspots"))
    if name == "render_risk_badge_report":
        return render_risk_badge_report(
            files=args["files"],
            hotspots=args.get("hotspots"),
            pr_title=str(args.get("pr_title", "Pull Request")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Change-Risk & Blast-Radius PR Scorer MCP plugin")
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
