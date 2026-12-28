"""Pure-stdlib marketplace plugin submission weighted review scorecard."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-review-score"

_EXACT_KEYS: frozenset[str] = frozenset({
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
})
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_manifest_quality",
        "description": "Score a plugin manifest for completeness, bilingual summaries, and intent tags (0-100).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "score_docs_and_spec",
        "description": "Score documentation completeness and TOOL_SPEC hygiene (0-100).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "has_license": {"type": "boolean"},
                "readme": {"type": "string"},
                "tool_spec": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["has_license", "readme", "tool_spec"],
        },
    },
    {
        "name": "score_safety_and_tests",
        "description": "Score safety audit findings, test count/pass rate, and effective LOC (0-100).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "red_findings": {"type": "integer"},
                "yellow_findings": {"type": "integer"},
                "tests_passed": {"type": "integer"},
                "tests_total": {"type": "integer"},
                "effective_loc": {"type": "integer"},
            },
            "required": ["red_findings", "tests_passed", "tests_total", "effective_loc"],
        },
    },
    {
        "name": "evaluate_submission",
        "description": "Run weighted review evaluation returning overall score, grade, blockers, and verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "submission": {"type": "object"},
            },
            "required": ["submission"],
        },
    },
    {
        "name": "batch_triage_submissions",
        "description": "Evaluate, rank, and triage multiple plugin submissions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "submissions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["submissions"],
        },
    },
]


def score_manifest_quality(manifest: dict[str, Any]) -> dict[str, Any]:
    """Score manifest contract quality (0-100)."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    score = 100
    notes: list[str] = []
    blockers: list[str] = []
    keys = set(manifest.keys())
    if keys != _EXACT_KEYS:
        score -= 30
        missing = sorted(_EXACT_KEYS - keys)
        extra = sorted(keys - _EXACT_KEYS)
        blockers.append(f"Manifest keys mismatch (missing={missing}, extra={extra})")

    tags = manifest.get("intent_tags") or []
    if not isinstance(tags, list) or not (6 <= len(tags) <= 10):
        score -= 15
        notes.append("intent_tags should have 6-10 entries")
    else:
        has_zh = any(_CJK_RE.search(str(t)) for t in tags)
        has_en = any(not _CJK_RE.search(str(t)) for t in tags)
        if not (has_en and has_zh):
            score -= 10
            notes.append("intent_tags should include both EN and ZH terms")

    s_en = str(manifest.get("summary_en", ""))
    s_zh = str(manifest.get("summary_zh", ""))
    if len(s_en) < 20 or len(s_en) > 280:
        score -= 10
        notes.append("summary_en length out of preferred range [20, 280]")
    if len(s_zh) < 12 or len(s_zh) > 200:
        score -= 10
        notes.append("summary_zh length out of preferred range [12, 200]")
    if manifest.get("license") != "MIT":
        score -= 15
        notes.append("Non-MIT license requires legal review")
    if manifest.get("zero_trust_verified") is not True:
        score -= 20
        blockers.append("zero_trust_verified must be true")

    return {"score": max(0, score), "blockers": blockers, "notes": notes}


def score_docs_and_spec(
    has_license: bool,
    readme: str,
    tool_spec: list[dict[str, Any]],
) -> dict[str, Any]:
    """Score documentation completeness and TOOL_SPEC hygiene (0-100)."""
    if not isinstance(readme, str):
        raise ValueError("readme must be a string")
    if not isinstance(tool_spec, list):
        raise ValueError("tool_spec must be a list")
    score = 100
    notes: list[str] = []
    blockers: list[str] = []

    if not has_license:
        score -= 25
        blockers.append("Missing LICENSE file")
    if len(readme.strip()) < 100:
        score -= 20
        notes.append("README is too brief (<100 chars)")
    if not _CJK_RE.search(readme):
        score -= 10
        notes.append("README should include Chinese documentation")
    if "cli" not in readme.lower() and "--tool" not in readme:
        score -= 10
        notes.append("README lacks CLI usage example")
    if len(tool_spec) < 4:
        score -= 15
        notes.append(f"TOOL_SPEC defines only {len(tool_spec)} tools (recommend 4-5)")
    for entry in tool_spec:
        if not isinstance(entry, dict) or not entry.get("name") or not entry.get("description"):
            score -= 10
            notes.append("TOOL_SPEC contains entry missing name or description")
            break
    return {"score": max(0, score), "blockers": blockers, "notes": notes}


def score_safety_and_tests(
    red_findings: int,
    tests_passed: int,
    tests_total: int,
    effective_loc: int,
    yellow_findings: int = 0,
) -> dict[str, Any]:
    """Score safety audit and testing metrics (0-100)."""
    if red_findings < 0 or yellow_findings < 0 or tests_passed < 0 or tests_total < 0 or effective_loc < 0:
        raise ValueError("Metrics must be non-negative integers")
    safety = 100
    tests = 100
    blockers: list[str] = []
    notes: list[str] = []

    if red_findings > 0:
        safety = 0
        blockers.append(f"{red_findings} RED security audit finding(s)")
    elif yellow_findings > 2:
        safety = max(60, 100 - (yellow_findings - 2) * 10)
        notes.append(f"{yellow_findings} YELLOW audit warnings warrant review")

    if tests_total == 0:
        tests = 0
        blockers.append("No pytest tests provided")
    else:
        pass_rate = tests_passed / tests_total
        if pass_rate < 1.0:
            tests -= int((1.0 - pass_rate) * 60)
            blockers.append(f"Only {tests_passed}/{tests_total} tests passed")
        if tests_total < 8:
            tests -= 20
            notes.append(f"Only {tests_total} tests (target >= 8)")

    if effective_loc < 220:
        tests -= 25
        blockers.append(f"effective_loc {effective_loc} below minimum 220")

    return {
        "safety_score": max(0, safety),
        "test_score": max(0, tests),
        "score": round(max(0, safety) * 0.6 + max(0, tests) * 0.4, 1),
        "blockers": blockers,
        "notes": notes,
    }


def evaluate_submission(submission: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a full plugin submission into weighted score, grade, and verdict."""
    if not isinstance(submission, dict):
        raise ValueError("submission must be an object")
    manifest = submission.get("manifest") or {}
    m_res = score_manifest_quality(manifest)
    d_res = score_docs_and_spec(
        bool(submission.get("has_license", True)),
        str(submission.get("readme", "")),
        submission.get("tool_spec") or [],
    )
    st_res = score_safety_and_tests(
        red_findings=int(submission.get("red_findings", 0)),
        yellow_findings=int(submission.get("yellow_findings", 0)),
        tests_passed=int(submission.get("tests_passed", 0)),
        tests_total=int(submission.get("tests_total", 0)),
        effective_loc=int(submission.get("effective_loc", 0)),
    )

    overall = round(
        m_res["score"] * 0.25
        + d_res["score"] * 0.25
        + st_res["safety_score"] * 0.30
        + st_res["test_score"] * 0.20,
        1,
    )
    blockers = m_res["blockers"] + d_res["blockers"] + st_res["blockers"]
    notes = m_res["notes"] + d_res["notes"] + st_res["notes"]

    if blockers:
        verdict = "hold"
    elif overall >= 85.0:
        verdict = "approve"
    else:
        verdict = "revise"

    if overall >= 90:
        grade = "A"
    elif overall >= 80:
        grade = "B"
    elif overall >= 70:
        grade = "C"
    elif overall >= 60:
        grade = "D"
    else:
        grade = "F"

    return {
        "plugin_id": str(manifest.get("id", "unknown")),
        "overall_score": overall,
        "grade": grade,
        "verdict": verdict,
        "dimensions": {
            "manifest": m_res["score"],
            "docs_spec": d_res["score"],
            "safety": st_res["safety_score"],
            "tests": st_res["test_score"],
        },
        "blockers": blockers,
        "notes": notes,
    }


def batch_triage_submissions(submissions: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate and rank multiple plugin submissions."""
    if not isinstance(submissions, list):
        raise ValueError("submissions must be a list of objects")
    reports = [evaluate_submission(sub) for sub in submissions]
    reports.sort(key=lambda r: (-r["overall_score"], r["plugin_id"]))
    counts = {"approve": 0, "revise": 0, "hold": 0}
    for r in reports:
        counts[r["verdict"]] += 1
    return {
        "total": len(reports),
        "summary": counts,
        "submissions": reports,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "score_manifest_quality":
            res = score_manifest_quality(args["manifest"])
        elif tool_name == "score_docs_and_spec":
            res = score_docs_and_spec(bool(args["has_license"]), args["readme"], args["tool_spec"])
        elif tool_name == "score_safety_and_tests":
            res = score_safety_and_tests(
                int(args["red_findings"]),
                int(args["tests_passed"]),
                int(args["tests_total"]),
                int(args["effective_loc"]),
                yellow_findings=int(args.get("yellow_findings", 0)),
            )
        elif tool_name == "evaluate_submission":
            res = evaluate_submission(args["submission"])
        elif tool_name == "batch_triage_submissions":
            res = batch_triage_submissions(args["submissions"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marketplace plugin review scorecard")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
