"""Open-source repository hygiene and governance maturity scorer (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-repo-health-score"

CATEGORY_WEIGHTS: dict[str, float] = {
    "legal": 15.0,
    "docs": 18.0,
    "security": 20.0,
    "governance": 14.0,
    "ci_testing": 20.0,
    "release": 13.0,
}

CHECK_CATALOG: list[dict[str, Any]] = [
    {
        "id": "license_file",
        "category": "legal",
        "weight": 10.0,
        "effort": "low",
        "title": "LICENSE file",
        "remediation": "Add a standard SPDX license file (e.g., MIT or Apache-2.0) at repository root.",
        "patterns": ["license", "license.md", "license.txt", "copying"],
    },
    {
        "id": "notice_or_citation",
        "category": "legal",
        "weight": 5.0,
        "effort": "low",
        "title": "NOTICE or CITATION metadata",
        "remediation": "Add NOTICE or CITATION.cff if distributing third-party notices or research code.",
        "patterns": ["notice", "notice.md", "citation.cff", "copyright"],
    },
    {
        "id": "readme_file",
        "category": "docs",
        "weight": 10.0,
        "effort": "low",
        "title": "README documentation",
        "remediation": "Add README.md covering purpose, installation, usage examples, and license.",
        "patterns": ["readme.md", "readme.rst", "readme.txt", "readme"],
    },
    {
        "id": "changelog_file",
        "category": "docs",
        "weight": 4.0,
        "effort": "low",
        "title": "CHANGELOG history",
        "remediation": "Maintain CHANGELOG.md following Keep a Changelog or automated release notes.",
        "patterns": ["changelog.md", "changelog.rst", "changelog", "history.md"],
    },
    {
        "id": "architecture_docs",
        "category": "docs",
        "weight": 4.0,
        "effort": "medium",
        "title": "Architecture or API docs",
        "remediation": "Document design decisions or API contracts under docs/.",
        "prefixes": ["docs/"],
    },
    {
        "id": "security_policy",
        "category": "security",
        "weight": 9.0,
        "effort": "low",
        "title": "SECURITY vulnerability policy",
        "remediation": "Add SECURITY.md with disclosure contact, SLA, and supported version matrix.",
        "patterns": ["security.md", ".repo/security.md", "docs/security.md"],
    },
    {
        "id": "lockfile_present",
        "category": "security",
        "weight": 6.0,
        "effort": "medium",
        "title": "Dependency lockfile",
        "remediation": "Commit a deterministic lockfile (uv.lock, poetry.lock, package-lock.json, Cargo.lock, go.sum).",
        "patterns": [
            "uv.lock",
            "poetry.lock",
            "pipfile.lock",
            "requirements.lock",
            "package-lock.json",
            "pnpm-lock.yaml",
            "yarn.lock",
            "cargo.lock",
            "go.sum",
        ],
    },
    {
        "id": "ignore_rules",
        "category": "security",
        "weight": 5.0,
        "effort": "low",
        "title": "Git ignore rules",
        "remediation": "Add .gitignore covering build artifacts, caches, and local secret templates.",
        "patterns": [".gitignore"],
    },
    {
        "id": "contributing_guide",
        "category": "governance",
        "weight": 6.0,
        "effort": "low",
        "title": "CONTRIBUTING guide",
        "remediation": "Add CONTRIBUTING.md detailing local setup, commit style, and PR review workflow.",
        "patterns": ["contributing.md", "docs/contributing.md"],
    },
    {
        "id": "code_of_conduct",
        "category": "governance",
        "weight": 3.0,
        "effort": "low",
        "title": "CODE_OF_CONDUCT policy",
        "remediation": "Add CODE_OF_CONDUCT.md to establish community standards and reporting channels.",
        "patterns": ["code_of_conduct.md", "docs/code_of_conduct.md"],
    },
    {
        "id": "codeowners_file",
        "category": "governance",
        "weight": 5.0,
        "effort": "low",
        "title": "CODEOWNERS routing",
        "remediation": "Add CODEOWNERS to route reviews for critical modules automatically.",
        "patterns": ["codeowners", "docs/codeowners", ".repo/codeowners"],
    },
    {
        "id": "automated_tests",
        "category": "ci_testing",
        "weight": 10.0,
        "effort": "high",
        "title": "Automated test suite",
        "remediation": "Add unit/integration tests under tests/ or spec/ with clear runner configuration.",
        "prefixes": ["tests/", "test/", "spec/", "__tests__/"],
    },
    {
        "id": "ci_pipeline",
        "category": "ci_testing",
        "weight": 7.0,
        "effort": "medium",
        "title": "CI workflow configuration",
        "remediation": "Configure automated lint and test pipelines (e.g., workflows/, .gitlab-ci.yml, Jenkinsfile).",
        "patterns": [".gitlab-ci.yml", "jenkinsfile", "azure-pipelines.yml", ".circleci/config.yml"],
        "contains": ["/workflows/"],
        "prefixes": [".ci/", "ci/"],
    },
    {
        "id": "linter_config",
        "category": "ci_testing",
        "weight": 3.0,
        "effort": "low",
        "title": "Linter or formatter config",
        "remediation": "Commit formatter/linter rules (ruff.toml, pyproject.toml, .eslintrc.json, .editorconfig).",
        "patterns": [
            "ruff.toml",
            ".ruff.toml",
            ".editorconfig",
            ".pre-commit-config.yaml",
            ".eslintrc",
            ".eslintrc.json",
            "biome.json",
            "pyproject.toml",
        ],
    },
    {
        "id": "package_manifest",
        "category": "release",
        "weight": 6.0,
        "effort": "low",
        "title": "Package manifest",
        "remediation": "Provide a package manifest (pyproject.toml, package.json, Cargo.toml, go.mod).",
        "patterns": ["pyproject.toml", "setup.cfg", "package.json", "cargo.toml", "go.mod", "pom.xml"],
    },
    {
        "id": "semver_tags",
        "category": "release",
        "weight": 4.0,
        "effort": "low",
        "title": "SemVer release tagging",
        "remediation": "Tag releases using Semantic Versioning (e.g., v1.0.0) in Git history.",
        "metadata_flag": "has_semver_tags",
    },
    {
        "id": "branch_protection",
        "category": "release",
        "weight": 3.0,
        "effort": "low",
        "title": "Protected default branch",
        "remediation": "Enable branch protection requiring passing CI checks and review approvals.",
        "metadata_flag": "branch_protection_enabled",
    },
]

EFFORT_RANK = {"low": 1, "medium": 2, "high": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_repo_health",
        "description": "Evaluate repository hygiene and governance checks from a declarative file list and metadata flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "metadata": {"type": "object"},
                "repo_name": {"type": "string"},
                "category_weights": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "plan_remediation",
        "description": "Prioritize missing repository hygiene checks by weighted impact and estimated effort.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "metadata": {"type": "object"},
                "target_score": {"type": "number"},
                "category_weights": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "compare_repo_snapshots",
        "description": "Compare baseline and current repository health evaluations to detect fixes and regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "current": {"type": "object"},
            },
            "required": ["baseline", "current"],
        },
    },
    {
        "name": "render_health_scorecard",
        "description": "Render a Markdown repository health scorecard with category breakdown and priority gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "metadata": {"type": "object"},
                "repo_name": {"type": "string"},
                "category_weights": {"type": "object"},
            },
            "required": ["files"],
        },
    },
]


def _normalize_path(path: str) -> str:
    cleaned = str(path).strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/").lower()


def _resolve_weights(overrides: dict[str, Any] | None) -> dict[str, float]:
    weights = dict(CATEGORY_WEIGHTS)
    if not overrides:
        return weights
    for cat, val in overrides.items():
        if cat not in weights:
            raise ValueError(f"Unknown category in category_weights: {cat}")
        fval = float(val)
        if fval < 0:
            raise ValueError(f"Weight for '{cat}' must be non-negative.")
        weights[cat] = fval
    if sum(weights.values()) <= 0:
        raise ValueError("At least one category weight must be greater than zero.")
    return weights


def _grade_for_score(score: float) -> str:
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 60.0:
        return "D"
    return "F"


def _match_check(check: dict[str, Any], norm_files: list[str], metadata: dict[str, Any]) -> tuple[bool, str]:
    if "metadata_flag" in check:
        flag = check["metadata_flag"]
        val = bool(metadata.get(flag, False))
        return val, f"metadata.{flag}={val}"

    patterns = set(check.get("patterns", []))
    prefixes = tuple(check.get("prefixes", []))
    contains = tuple(check.get("contains", []))

    for fpath in norm_files:
        basename = fpath.rsplit("/", 1)[-1]
        if fpath in patterns or basename in patterns:
            return True, f"matched {fpath}"
        if prefixes and fpath.startswith(prefixes):
            return True, f"matched prefix {fpath}"
        if contains and any(token in f"/{fpath}" for token in contains):
            return True, f"matched pattern {fpath}"
    return False, "missing"


def evaluate_repo_health(
    files: list[str],
    metadata: dict[str, Any] | None = None,
    repo_name: str = "repository",
    category_weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate repository hygiene checklist and compute weighted A-F maturity score."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of relative file paths.")
    meta = metadata or {}
    if not isinstance(meta, dict):
        raise ValueError("'metadata' must be a JSON object.")

    weights = _resolve_weights(category_weights)
    norm_files = sorted({_normalize_path(f) for f in files if str(f).strip()})

    cat_earned: dict[str, float] = defaultdict(float)
    cat_possible: dict[str, float] = defaultdict(float)
    checks_out: list[dict[str, Any]] = []

    for check in CHECK_CATALOG:
        passed, evidence = _match_check(check, norm_files, meta)
        cat = check["category"]
        cat_possible[cat] += check["weight"]
        if passed:
            cat_earned[cat] += check["weight"]
        checks_out.append(
            {
                "id": check["id"],
                "category": cat,
                "title": check["title"],
                "weight": check["weight"],
                "effort": check["effort"],
                "passed": passed,
                "evidence": evidence,
                "remediation": check["remediation"],
            }
        )

    total_weight = sum(weights.values())
    overall_score = 0.0
    categories_out: dict[str, dict[str, Any]] = {}
    for cat, cat_w in weights.items():
        possible = cat_possible[cat]
        earned = cat_earned[cat]
        pct = round((earned / possible) * 100.0, 1) if possible > 0 else 0.0
        contribution = round((earned / possible) * (cat_w / total_weight) * 100.0, 2) if possible > 0 else 0.0
        overall_score += contribution
        categories_out[cat] = {
            "score": pct,
            "earned_points": earned,
            "possible_points": possible,
            "weight": cat_w,
            "weighted_contribution": contribution,
        }

    overall_score = round(min(100.0, overall_score), 1)
    passed_count = sum(1 for c in checks_out if c["passed"])
    missing_count = len(checks_out) - passed_count

    return {
        "repo_name": repo_name,
        "overall_score": overall_score,
        "grade": _grade_for_score(overall_score),
        "file_count": len(norm_files),
        "passed_count": passed_count,
        "missing_count": missing_count,
        "categories": categories_out,
        "checks": checks_out,
    }


def plan_remediation(
    files: list[str],
    metadata: dict[str, Any] | None = None,
    target_score: float = 85.0,
    category_weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a prioritized remediation roadmap to reach a target health score."""
    target = max(0.0, min(100.0, float(target_score)))
    report = evaluate_repo_health(files, metadata=metadata, category_weights=category_weights)
    weights = _resolve_weights(category_weights)
    total_w = sum(weights.values())

    cat_possible = {cat: info["possible_points"] for cat, info in report["categories"].items()}
    gaps: list[dict[str, Any]] = []
    for chk in report["checks"]:
        if chk["passed"]:
            continue
        cat = chk["category"]
        gain = (chk["weight"] / cat_possible[cat]) * (weights[cat] / total_w) * 100.0
        roi = gain / EFFORT_RANK[chk["effort"]]
        gaps.append(
            {
                "id": chk["id"],
                "category": cat,
                "title": chk["title"],
                "effort": chk["effort"],
                "estimated_score_gain": round(gain, 2),
                "roi_index": round(roi, 2),
                "remediation": chk["remediation"],
            }
        )

    gaps.sort(key=lambda g: (-g["roi_index"], -g["estimated_score_gain"], EFFORT_RANK[g["effort"]], g["id"]))

    projected = report["overall_score"]
    recommended_for_target: list[str] = []
    for gap in gaps:
        if projected >= target:
            break
        recommended_for_target.append(gap["id"])
        projected = round(min(100.0, projected + gap["estimated_score_gain"]), 1)

    return {
        "current_score": report["overall_score"],
        "current_grade": report["grade"],
        "target_score": target,
        "target_met": report["overall_score"] >= target,
        "projected_score": projected,
        "gap_count": len(gaps),
        "recommended_for_target": recommended_for_target,
        "actions": gaps,
    }


def compare_repo_snapshots(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Compare two evaluate_repo_health outputs to highlight fixes and regressions."""
    if not isinstance(baseline, dict) or not isinstance(current, dict):
        raise ValueError("Both 'baseline' and 'current' must be evaluation objects.")
    base_checks = {c["id"]: c for c in baseline.get("checks", []) if isinstance(c, dict) and "id" in c}
    curr_checks = {c["id"]: c for c in current.get("checks", []) if isinstance(c, dict) and "id" in c}

    fixed: list[str] = []
    regressed: list[str] = []
    unchanged_missing: list[str] = []

    for cid in sorted(set(base_checks) | set(curr_checks)):
        b_pass = bool(base_checks.get(cid, {}).get("passed", False))
        c_pass = bool(curr_checks.get(cid, {}).get("passed", False))
        if not b_pass and c_pass:
            fixed.append(cid)
        elif b_pass and not c_pass:
            regressed.append(cid)
        elif not b_pass and not c_pass:
            unchanged_missing.append(cid)

    base_score = float(baseline.get("overall_score", 0.0))
    curr_score = float(current.get("overall_score", 0.0))
    delta = round(curr_score - base_score, 1)

    return {
        "baseline_score": base_score,
        "current_score": curr_score,
        "score_delta": delta,
        "baseline_grade": baseline.get("grade", _grade_for_score(base_score)),
        "current_grade": current.get("grade", _grade_for_score(curr_score)),
        "trend": "improved" if delta > 0 else ("regressed" if delta < 0 else "unchanged"),
        "fixed_checks": fixed,
        "regressed_checks": regressed,
        "unchanged_missing": unchanged_missing,
    }


def render_health_scorecard(
    files: list[str],
    metadata: dict[str, Any] | None = None,
    repo_name: str = "repository",
    category_weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a Markdown scorecard summarizing grades, categories, and top remediations."""
    report = evaluate_repo_health(files, metadata=metadata, repo_name=repo_name, category_weights=category_weights)
    remed = plan_remediation(files, metadata=metadata, category_weights=category_weights)

    lines = [
        f"# Repository Health Scorecard: {repo_name}",
        "",
        f"- Overall Score: **{report['overall_score']} / 100** (Grade **{report['grade']}**)",
        f"- Checks Passed: **{report['passed_count']} / {report['passed_count'] + report['missing_count']}**",
        f"- Indexed Files: **{report['file_count']}**",
        "",
        "## Category Breakdown / 维度评分",
        "",
        "| Category | Score | Weight | Contribution |",
        "| --- | ---: | ---: | ---: |",
    ]
    for cat, info in report["categories"].items():
        lines.append(f"| {cat} | {info['score']}% | {info['weight']} | {info['weighted_contribution']} |")

    lines.append("")
    if remed["actions"]:
        lines.append("## Priority Remediations / 优先整改项")
        lines.append("")
        lines.append("| Check | Category | Effort | Est. Gain | Action |")
        lines.append("| --- | --- | --- | ---: | --- |")
        for action in remed["actions"][:8]:
            lines.append(
                f"| {action['title']} | {action['category']} | {action['effort']} | +{action['estimated_score_gain']} | {action['remediation']} |"
            )
    else:
        lines.append("## Priority Remediations / 优先整改项")
        lines.append("")
        lines.append("All hygiene checks passed.")

    return {
        "repo_name": repo_name,
        "overall_score": report["overall_score"],
        "grade": report["grade"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for repo-health-score."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "evaluate_repo_health":
        return evaluate_repo_health(
            files=args.get("files", []),
            metadata=args.get("metadata"),
            repo_name=str(args.get("repo_name", "repository")),
            category_weights=args.get("category_weights"),
        )
    if name == "plan_remediation":
        return plan_remediation(
            files=args.get("files", []),
            metadata=args.get("metadata"),
            target_score=float(args.get("target_score", 85.0)),
            category_weights=args.get("category_weights"),
        )
    if name == "compare_repo_snapshots":
        return compare_repo_snapshots(
            baseline=args.get("baseline", {}),
            current=args.get("current", {}),
        )
    if name == "render_health_scorecard":
        return render_health_scorecard(
            files=args.get("files", []),
            metadata=args.get("metadata"),
            repo_name=str(args.get("repo_name", "repository")),
            category_weights=args.get("category_weights"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="repo_health_score", description="Repo hygiene and governance scorer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
