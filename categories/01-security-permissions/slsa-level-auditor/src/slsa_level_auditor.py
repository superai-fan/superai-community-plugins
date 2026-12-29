"""Offline SLSA v1.0 supply-chain level evaluator for build-pipeline specs."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-slsa-level-auditor"

HEX_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

REQUIREMENTS: tuple[dict[str, Any], ...] = (
    {"id": "B-1.1", "level": 1, "domain": "build", "key": "scripted_build", "effort": "low", "title": "Build process is fully scripted and automated", "action": "Replace manual build steps with versioned CI workflow definitions."},
    {"id": "P-1.1", "level": 1, "domain": "provenance", "key": "provenance_generated", "effort": "low", "title": "Provenance metadata is generated for artifacts", "action": "Emit SLSA v1.0 provenance JSON alongside each release artifact."},
    {"id": "P-1.2", "level": 1, "domain": "provenance", "key": "provenance_available", "effort": "low", "title": "Provenance is published and retrievable", "action": "Attach provenance attestation to release registry or artifact store."},
    {"id": "B-2.1", "level": 2, "domain": "build", "key": "hosted_build_platform", "effort": "medium", "title": "Builds run on managed hosted build service", "action": "Move releases off developer workstations to managed CI runners."},
    {"id": "B-2.2", "level": 2, "domain": "build", "key": "version_controlled_source", "effort": "low", "title": "Source is fetched from immutable version control", "action": "Pin build triggers to commit SHA in protected VCS repository."},
    {"id": "P-2.1", "level": 2, "domain": "provenance", "key": "signed_provenance", "effort": "medium", "title": "Provenance is cryptographically authenticated", "action": "Sign provenance attestations with workload-identity short-lived keys."},
    {"id": "P-2.2", "level": 2, "domain": "provenance", "key": "service_generated_provenance", "effort": "medium", "title": "Control plane generates provenance outside build step", "action": "Generate provenance in the CI control plane, not user scripts."},
    {"id": "I-3.1", "level": 3, "domain": "isolation", "key": "ephemeral_isolated_runners", "effort": "medium", "title": "Each build executes in a fresh ephemeral environment", "action": "Provision single-use VM or container per job and destroy after exit."},
    {"id": "I-3.2", "level": 3, "domain": "isolation", "key": "unforgeable_signing_keys", "effort": "medium", "title": "Signing keys are inaccessible to user build steps", "action": "Keep signing authority isolated inside the control plane."},
    {"id": "I-3.3", "level": 3, "domain": "isolation", "key": "cross_build_cache_isolated", "effort": "medium", "title": "Caches cannot poison release builds across trust boundaries", "action": "Disable shared mutable caches or scope them per protected branch."},
    {"id": "P-3.1", "level": 3, "domain": "provenance", "key": "source_branch_verified", "effort": "low", "title": "Provenance records exact resolved source URI and digest", "action": "Record immutable git tree digest and external parameters in buildDefinition."},
    {"id": "S-4.1", "level": 4, "domain": "source", "key": "two_person_review", "effort": "medium", "title": "Mandatory two-person review before merging changes", "action": "Enable branch protection requiring independent peer approval."},
    {"id": "B-4.1", "level": 4, "domain": "build", "key": "hermetic_build", "effort": "high", "title": "Build declares all inputs and runs without network egress", "action": "Vendor or mirror dependencies by digest and disable build-time egress."},
    {"id": "B-4.2", "level": 4, "domain": "build", "key": "reproducible_output", "effort": "high", "title": "Builds are bit-for-bit reproducible across rebuilds", "action": "Pin toolchains, normalize timestamps, and verify dual-build digests."},
    {"id": "B-4.3", "level": 4, "domain": "build", "key": "parameterless_release_build", "effort": "medium", "title": "Release builds accept no arbitrary user-supplied flags", "action": "Move build arguments into reviewed repository files."},
)

TOOL_SPEC = [
    {
        "name": "evaluate_pipeline_level",
        "description": "Evaluate achieved SLSA v1.0 level (L0-L4) for a build-pipeline capability dict.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "pipeline_name": {"type": "string"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "verify_provenance_statement",
        "description": "Validate structural completeness of a SLSA v1.0 provenance statement JSON object.",
        "input_schema": {
            "type": "object",
            "properties": {
                "statement": {"type": "object"},
                "expected_subject_digest": {"type": "string"},
            },
            "required": ["statement"],
        },
    },
    {
        "name": "generate_gap_roadmap",
        "description": "Generate a phased roadmap of missing requirements to reach a target SLSA level.",
        "input_schema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "target_level": {"type": "integer"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "compare_pipelines",
        "description": "Compare SLSA levels and shared gaps across multiple build pipelines.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pipelines": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["pipelines"],
        },
    },
    {
        "name": "get_level_requirements",
        "description": "List cumulative SLSA requirements and a reference spec template for a target level.",
        "input_schema": {
            "type": "object",
            "properties": {
                "target_level": {"type": "integer"},
            },
        },
    },
]


def _validate_target_level(raw: Any, default: int = 3) -> int:
    lvl = default if raw is None else raw
    if isinstance(lvl, bool) or not isinstance(lvl, int) or not (1 <= lvl <= 4):
        raise ValueError("'target_level' must be an integer between 1 and 4.")
    return lvl


def evaluate_pipeline_level(args: dict[str, Any]) -> dict[str, Any]:
    spec = args.get("spec")
    if not isinstance(spec, dict):
        raise ValueError("'spec' must be a JSON object.")
    pipeline_name = str(args.get("pipeline_name") or "default-pipeline").strip()

    checks: list[dict[str, Any]] = []
    by_level: dict[int, list[bool]] = {1: [], 2: [], 3: [], 4: []}
    domain_totals: dict[str, dict[str, int]] = {}

    for req in REQUIREMENTS:
        passed = bool(spec.get(req["key"], False))
        lvl = req["level"]
        by_level[lvl].append(passed)
        dom = domain_totals.setdefault(req["domain"], {"passed": 0, "total": 0})
        dom["total"] += 1
        if passed:
            dom["passed"] += 1
        checks.append({
            "id": req["id"],
            "level": lvl,
            "domain": req["domain"],
            "key": req["key"],
            "passed": passed,
            "effort": req["effort"],
            "title": req["title"],
        })

    achieved = 0
    level_gates: dict[str, dict[str, Any]] = {}
    for lvl in (1, 2, 3, 4):
        flags = by_level[lvl]
        lvl_pass = all(flags)
        if achieved == lvl - 1 and lvl_pass:
            achieved = lvl
        level_gates[f"L{lvl}"] = {
            "passed_count": sum(1 for x in flags if x),
            "total_count": len(flags),
            "satisfied": lvl_pass,
        }

    total_passed = sum(1 for c in checks if c["passed"])
    score_pct = round((total_passed / len(checks)) * 100.0, 2)
    return {
        "pipeline_name": pipeline_name,
        "achieved_level": achieved,
        "achieved_label": f"L{achieved}",
        "satisfied_count": total_passed,
        "total_requirements": len(checks),
        "completion_pct": score_pct,
        "level_gates": level_gates,
        "domain_summary": domain_totals,
        "checks": checks,
    }


def verify_provenance_statement(args: dict[str, Any]) -> dict[str, Any]:
    stmt = args.get("statement")
    if not isinstance(stmt, dict):
        raise ValueError("'statement' must be a JSON object.")
    expected_digest = str(args.get("expected_subject_digest") or "").strip().lower()

    issues: list[dict[str, str]] = []
    stmt_type = str(stmt.get("_type") or "")
    if "in-toto" not in stmt_type.lower():
        issues.append({"code": "BAD_STATEMENT_TYPE", "severity": "error", "message": "Expected in-toto statement _type."})

    pred_type = str(stmt.get("predicateType") or "")
    if "provenance/v1" not in pred_type.lower():
        issues.append({"code": "BAD_PREDICATE_TYPE", "severity": "error", "message": "Expected SLSA provenance v1 predicateType."})

    subjects = stmt.get("subject")
    matched_expected = None
    if not isinstance(subjects, list) or not subjects:
        issues.append({"code": "MISSING_SUBJECT", "severity": "error", "message": "Provenance statement must declare at least one subject."})
    else:
        valid_sha = False
        for idx, sub in enumerate(subjects):
            if not isinstance(sub, dict):
                issues.append({"code": "INVALID_SUBJECT", "severity": "error", "message": f"Subject[{idx}] must be an object."})
                continue
            dig = sub.get("digest") or {}
            sha = str(dig.get("sha256") or "").strip().lower()
            if not HEX_SHA256_RE.match(sha):
                issues.append({"code": "INVALID_SHA256", "severity": "error", "message": f"Subject[{idx}] missing valid 64-hex sha256 digest."})
            else:
                valid_sha = True
                if expected_digest and sha == expected_digest:
                    matched_expected = True
        if expected_digest and matched_expected is None:
            matched_expected = False
            if valid_sha:
                issues.append({"code": "SUBJECT_DIGEST_MISMATCH", "severity": "error", "message": "Expected subject sha256 digest not found."})

    pred = stmt.get("predicate")
    if not isinstance(pred, dict):
        issues.append({"code": "MISSING_PREDICATE", "severity": "error", "message": "Missing predicate object."})
    else:
        bdef = pred.get("buildDefinition")
        rdet = pred.get("runDetails")
        if not isinstance(bdef, dict):
            issues.append({"code": "MISSING_BUILD_DEF", "severity": "error", "message": "Missing predicate.buildDefinition."})
        else:
            if not bdef.get("buildType"):
                issues.append({"code": "MISSING_BUILD_TYPE", "severity": "error", "message": "Missing buildDefinition.buildType."})
            if not isinstance(bdef.get("externalParameters"), dict):
                issues.append({"code": "MISSING_EXT_PARAMS", "severity": "warning", "message": "Recommend declaring externalParameters."})
        if not isinstance(rdet, dict):
            issues.append({"code": "MISSING_RUN_DETAILS", "severity": "error", "message": "Missing predicate.runDetails."})
        else:
            builder = rdet.get("builder")
            if not isinstance(builder, dict) or not builder.get("id"):
                issues.append({"code": "MISSING_BUILDER_ID", "severity": "error", "message": "Missing runDetails.builder.id."})
            metadata = rdet.get("metadata")
            if not isinstance(metadata, dict) or not metadata.get("invocationId"):
                issues.append({"code": "MISSING_INVOCATION_ID", "severity": "warning", "message": "Recommend recording metadata.invocationId."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": warnings,
        "expected_digest_matched": matched_expected,
        "issues": issues,
    }


def generate_gap_roadmap(args: dict[str, Any]) -> dict[str, Any]:
    spec = args.get("spec")
    target = _validate_target_level(args.get("target_level"), default=3)
    eval_res = evaluate_pipeline_level({"spec": spec})
    current = eval_res["achieved_level"]

    gaps: list[dict[str, Any]] = []
    for req in REQUIREMENTS:
        if req["level"] <= target and not bool(spec.get(req["key"], False)):
            gaps.append({
                "id": req["id"],
                "level": req["level"],
                "domain": req["domain"],
                "key": req["key"],
                "effort": req["effort"],
                "title": req["title"],
                "action": req["action"],
            })

    by_phase: dict[str, list[dict[str, Any]]] = {}
    for lvl in range(1, target + 1):
        lvl_gaps = [g for g in gaps if g["level"] == lvl]
        if lvl_gaps:
            by_phase[f"L{lvl}"] = lvl_gaps

    return {
        "current_level": current,
        "target_level": target,
        "already_met": current >= target,
        "gap_count": len(gaps),
        "phases": by_phase,
        "next_blocking_level": f"L{current + 1}" if current < target else None,
    }


def compare_pipelines(args: dict[str, Any]) -> dict[str, Any]:
    pipelines = args.get("pipelines")
    if not isinstance(pipelines, list) or not pipelines:
        raise ValueError("'pipelines' must be a non-empty list.")

    results: list[dict[str, Any]] = []
    missing_counts: dict[str, int] = {}
    for idx, p in enumerate(pipelines):
        if not isinstance(p, dict):
            raise ValueError(f"Pipeline entry at index {idx} must be an object.")
        name = str(p.get("name") or f"pipeline-{idx + 1}")
        ev = evaluate_pipeline_level({"spec": p.get("spec"), "pipeline_name": name})
        results.append({
            "name": name,
            "achieved_level": ev["achieved_level"],
            "achieved_label": ev["achieved_label"],
            "completion_pct": ev["completion_pct"],
        })
        for chk in ev["checks"]:
            if not chk["passed"]:
                missing_counts[chk["id"]] = missing_counts.get(chk["id"], 0) + 1

    results.sort(key=lambda r: (-r["achieved_level"], -r["completion_pct"], r["name"]))
    top_gaps = sorted(missing_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
    levels = [r["achieved_level"] for r in results]
    return {
        "pipeline_count": len(results),
        "min_level": min(levels),
        "max_level": max(levels),
        "avg_level": round(sum(levels) / len(levels), 2),
        "common_gaps": [{"id": k, "missing_in_pipelines": v} for k, v in top_gaps],
        "pipelines": results,
    }


def get_level_requirements(args: dict[str, Any]) -> dict[str, Any]:
    target = _validate_target_level(args.get("target_level"), default=3)
    reqs = [dict(r) for r in REQUIREMENTS if r["level"] <= target]
    reference_spec = {r["key"]: True for r in reqs}
    return {
        "target_level": target,
        "requirement_count": len(reqs),
        "requirements": reqs,
        "reference_spec": reference_spec,
    }


_HANDLERS = {
    "evaluate_pipeline_level": evaluate_pipeline_level,
    "verify_provenance_statement": verify_provenance_statement,
    "generate_gap_roadmap": generate_gap_roadmap,
    "compare_pipelines": compare_pipelines,
    "get_level_requirements": get_level_requirements,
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
    parser = argparse.ArgumentParser(description="SLSA v1.0 supply-chain level auditor CLI.")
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
