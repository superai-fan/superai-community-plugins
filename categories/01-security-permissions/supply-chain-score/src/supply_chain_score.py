"""OpenSSF-Scorecard-inspired repository supply-chain hygiene scorer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-supply-chain-score"

CHECKS: tuple[dict[str, Any], ...] = (
    {"id": "branch-protection", "risk": "critical", "weight": 10, "effort": "low", "title": "Branch protection enforces reviews and status checks", "remediation": "Enable branch protection with status checks and block force pushes."},
    {"id": "token-permissions", "risk": "high", "weight": 8, "effort": "low", "title": "CI workflows declare least-privilege read-only default token", "remediation": "Set top-level workflow permissions to read-all and elevate per job."},
    {"id": "pinned-dependencies", "risk": "high", "weight": 8, "effort": "medium", "title": "CI actions and base images are pinned by immutable digest", "remediation": "Pin third-party actions and container base images to commit SHA or digest."},
    {"id": "code-review", "risk": "high", "weight": 8, "effort": "low", "title": "Recent changes receive independent human review", "remediation": "Require >= 1 peer approval (2 for critical release branches)."},
    {"id": "sast", "risk": "high", "weight": 7, "effort": "medium", "title": "Static application security testing runs in CI", "remediation": "Add automated SAST checks blocking high-severity findings."},
    {"id": "lockfile-present", "risk": "medium", "weight": 6, "effort": "low", "title": "Deterministic dependency lockfile is committed", "remediation": "Commit lockfile and enforce frozen/locked installs in CI."},
    {"id": "dependency-update-tool", "risk": "medium", "weight": 6, "effort": "low", "title": "Automated dependency update bot is configured", "remediation": "Enable scheduled dependency PRs with grouped security updates."},
    {"id": "signed-releases", "risk": "high", "weight": 7, "effort": "medium", "title": "Release artifacts include cryptographic signatures or provenance", "remediation": "Publish signed attestations alongside release packages."},
    {"id": "security-policy", "risk": "medium", "weight": 5, "effort": "low", "title": "SECURITY disclosure policy exists and is current", "remediation": "Add SECURITY.md with reporting channel and SLA targets."},
    {"id": "binary-artifacts", "risk": "high", "weight": 7, "effort": "medium", "title": "No unverified checked-in binary executables", "remediation": "Remove committed binaries and build artifacts from source in CI."},
    {"id": "fuzzing", "risk": "medium", "weight": 5, "effort": "high", "title": "Continuous fuzzing targets parser or untrusted inputs", "remediation": "Add continuous fuzzing harness for parsers and decoders."},
    {"id": "license-declared", "risk": "low", "weight": 4, "effort": "low", "title": "Recognized SPDX license file is present", "remediation": "Commit standard LICENSE file matching package metadata."},
)

TOOL_SPEC = [
    {
        "name": "list_checks",
        "description": "List supply-chain hygiene checks, weights, risk tiers, and remediation guidance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "risk": {"type": "string"},
            },
        },
    },
    {
        "name": "score_repository",
        "description": "Score a repository metadata dict on a 0-10 weighted supply-chain hygiene scale.",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string"},
                "metadata": {"type": "object"},
            },
            "required": ["metadata"],
        },
    },
    {
        "name": "generate_roadmap",
        "description": "Generate a prioritized remediation roadmap to reach a target weighted score.",
        "input_schema": {
            "type": "object",
            "properties": {
                "metadata": {"type": "object"},
                "target_score": {"type": "number"},
            },
            "required": ["metadata"],
        },
    },
    {
        "name": "score_portfolio",
        "description": "Aggregate supply-chain hygiene scores across multiple repositories.",
        "input_schema": {
            "type": "object",
            "properties": {
                "repositories": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["repositories"],
        },
    },
    {
        "name": "diff_scorecards",
        "description": "Compare previous and current repository metadata scorecards for drift and gains.",
        "input_schema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
]


def _score_check(check_id: str, meta: dict[str, Any]) -> tuple[float, str]:
    if check_id == "branch-protection":
        if not meta.get("branch_protected", False):
            return 0.0, "Default branch protection is disabled."
        pts = 6.0
        if meta.get("status_checks_required", False):
            pts += 2.0
        if not meta.get("allow_force_push", True):
            pts += 2.0
        return pts, "Branch protection enabled." if pts == 10.0 else "Partial branch protection settings."
    if check_id == "token-permissions":
        return (10.0, "CI tokens default to read-only.") if meta.get("read_only_ci_token", False) else (0.0, "CI workflows use overly permissive default token.")
    if check_id == "pinned-dependencies":
        ratio = max(0.0, min(1.0, float(meta.get("pinned_actions_ratio", 0.0))))
        return round(ratio * 10.0, 2), f"{round(ratio * 100, 1)}% of CI dependencies pinned."
    if check_id == "code-review":
        revs = int(meta.get("required_reviews", 0))
        if revs >= 2:
            return 10.0, "Requires >= 2 reviews."
        if revs == 1:
            return 7.0, "Requires 1 review."
        return 0.0, "No mandatory peer review."
    if check_id == "sast":
        return (10.0, "SAST enabled in CI.") if meta.get("sast_enabled", False) else (0.0, "SAST not detected.")
    if check_id == "lockfile-present":
        return (10.0, "Lockfile present.") if meta.get("lockfile_present", False) else (0.0, "No lockfile declared.")
    if check_id == "dependency-update-tool":
        return (10.0, "Automated dependency updater enabled.") if meta.get("dep_update_bot", False) else (0.0, "No automated dependency update bot.")
    if check_id == "signed-releases":
        if meta.get("signed_releases", False) and meta.get("provenance_enabled", False):
            return 10.0, "Releases are signed with provenance."
        if meta.get("signed_releases", False) or meta.get("provenance_enabled", False):
            return 6.0, "Partial release signing/provenance."
        return 0.0, "Unsigned release artifacts."
    if check_id == "security-policy":
        return (10.0, "SECURITY policy declared.") if meta.get("security_policy", False) else (0.0, "Missing SECURITY policy.")
    if check_id == "binary-artifacts":
        count = max(0, int(meta.get("binary_artifact_count", 0)))
        if count == 0:
            return 10.0, "No committed binary artifacts."
        return max(0.0, round(10.0 - count * 3.0, 2)), f"Found {count} committed binary artifact(s)."
    if check_id == "fuzzing":
        return (10.0, "Continuous fuzzing configured.") if meta.get("fuzzing_enabled", False) else (0.0, "Fuzzing not configured.")
    if check_id == "license-declared":
        return (10.0, "SPDX license declared.") if meta.get("license_declared", False) else (0.0, "No recognized license declared.")
    return 0.0, "Unknown check."


def _letter_grade(score: float) -> str:
    if score >= 8.5:
        return "A"
    if score >= 7.0:
        return "B"
    if score >= 5.5:
        return "C"
    if score >= 4.0:
        return "D"
    return "F"


def list_checks(args: dict[str, Any]) -> dict[str, Any]:
    risk = str(args.get("risk") or "all").strip().lower()
    if risk not in ("all", "critical", "high", "medium", "low"):
        raise ValueError(f"Unknown risk tier '{risk}'.")
    selected = [dict(c) for c in CHECKS if risk == "all" or c["risk"] == risk]
    return {"risk_filter": risk, "count": len(selected), "checks": selected}


def score_repository(args: dict[str, Any]) -> dict[str, Any]:
    meta = args.get("metadata")
    if not isinstance(meta, dict):
        raise ValueError("'metadata' must be a JSON object.")
    repo = str(args.get("repo") or "default-repo").strip()

    results: list[dict[str, Any]] = []
    total_weight = sum(c["weight"] for c in CHECKS)
    weighted_sum = 0.0
    for c in CHECKS:
        score, reason = _score_check(c["id"], meta)
        weighted_sum += score * c["weight"]
        results.append({
            "id": c["id"],
            "risk": c["risk"],
            "weight": c["weight"],
            "effort": c["effort"],
            "score": score,
            "max_score": 10.0,
            "passed": score >= 8.0,
            "reason": reason,
            "remediation": c["remediation"],
        })

    final_score = round(weighted_sum / total_weight, 2) if total_weight > 0 else 0.0
    return {
        "repo": repo,
        "weighted_score": final_score,
        "grade": _letter_grade(final_score),
        "passed_checks": sum(1 for r in results if r["passed"]),
        "total_checks": len(results),
        "checks": results,
    }


def generate_roadmap(args: dict[str, Any]) -> dict[str, Any]:
    target = float(args.get("target_score", 8.0))
    if target < 0.0 or target > 10.0:
        raise ValueError("'target_score' must be between 0 and 10.")
    sc = score_repository({"metadata": args.get("metadata")})
    total_weight = sum(c["weight"] for c in CHECKS)
    effort_rank = {"low": 1, "medium": 2, "high": 3}

    candidates = []
    for r in sc["checks"]:
        if r["score"] >= 10.0:
            continue
        gain = round(((10.0 - r["score"]) * r["weight"]) / total_weight, 3)
        candidates.append({
            "id": r["id"],
            "risk": r["risk"],
            "effort": r["effort"],
            "current_score": r["score"],
            "score_gain": gain,
            "remediation": r["remediation"],
        })
    candidates.sort(key=lambda x: (-x["score_gain"], effort_rank.get(x["effort"], 2), x["id"]))

    running = sc["weighted_score"]
    plan = []
    for item in candidates:
        if running >= target:
            break
        running = min(10.0, round(running + item["score_gain"], 3))
        plan.append({**item, "projected_score_after": round(running, 2)})

    return {
        "current_score": sc["weighted_score"],
        "target_score": target,
        "already_met": sc["weighted_score"] >= target,
        "projected_score": round(running, 2),
        "step_count": len(plan),
        "steps": plan,
    }


def score_portfolio(args: dict[str, Any]) -> dict[str, Any]:
    repos = args.get("repositories")
    if not isinstance(repos, list) or not repos:
        raise ValueError("'repositories' must be a non-empty list.")
    entries = []
    gap_counts: dict[str, int] = {}
    for idx, item in enumerate(repos):
        if not isinstance(item, dict):
            raise ValueError(f"Repository at index {idx} must be an object.")
        sc = score_repository({"repo": item.get("repo") or f"repo-{idx + 1}", "metadata": item.get("metadata")})
        entries.append({"repo": sc["repo"], "weighted_score": sc["weighted_score"], "grade": sc["grade"], "passed_checks": sc["passed_checks"]})
        for chk in sc["checks"]:
            if not chk["passed"]:
                gap_counts[chk["id"]] = gap_counts.get(chk["id"], 0) + 1

    scores = [e["weighted_score"] for e in entries]
    entries.sort(key=lambda e: (e["weighted_score"], e["repo"]))
    common_gaps = sorted(gap_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
    return {
        "repo_count": len(entries),
        "avg_score": round(sum(scores) / len(scores), 2),
        "min_score": min(scores),
        "max_score": max(scores),
        "common_gaps": [{"id": k, "failing_repos": v} for k, v in common_gaps],
        "repositories": entries,
    }


def diff_scorecards(args: dict[str, Any]) -> dict[str, Any]:
    before = score_repository({"metadata": args.get("before")})
    after = score_repository({"metadata": args.get("after")})
    bmap = {c["id"]: c["score"] for c in before["checks"]}
    amap = {c["id"]: c["score"] for c in after["checks"]}

    improved = []
    regressed = []
    for cid in sorted(amap.keys()):
        delta = round(amap[cid] - bmap[cid], 2)
        if delta > 0:
            improved.append({"id": cid, "from": bmap[cid], "to": amap[cid], "delta": delta})
        elif delta < 0:
            regressed.append({"id": cid, "from": bmap[cid], "to": amap[cid], "delta": delta})

    total_delta = round(after["weighted_score"] - before["weighted_score"], 2)
    return {
        "before_score": before["weighted_score"],
        "after_score": after["weighted_score"],
        "delta": total_delta,
        "status": "regressed" if regressed else ("improved" if total_delta > 0 else "stable"),
        "improved": improved,
        "regressed": regressed,
    }


_HANDLERS = {
    "list_checks": list_checks,
    "score_repository": score_repository,
    "generate_roadmap": generate_roadmap,
    "score_portfolio": score_portfolio,
    "diff_scorecards": diff_scorecards,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Supply-chain hygiene scorecard CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
