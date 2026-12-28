"""Feedback Triage QA: bug-report completeness, severity calibration, and clarifying-question drafts."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-feedback-triag-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "grade_bug_report",
        "description": "Grade a bug report or feedback ticket for repro steps, expected/actual, version/env, and evidence.",
        "parameters": {
            "type": "object",
            "properties": {"report": {"type": "object", "description": "Dict with id, title, body, optional claimed_severity."}},
            "required": ["report"],
        },
    },
    {
        "name": "calibrate_severity",
        "description": "Compare claimed severity against objective outage, security, data-loss, or cosmetic signals.",
        "parameters": {
            "type": "object",
            "properties": {
                "claimed_severity": {"type": "string", "description": "Claimed level (critical/high/medium/low/p0..p3)."},
                "body": {"type": "string", "description": "Report description text."},
            },
            "required": ["body"],
        },
    },
    {
        "name": "draft_clarifying_questions",
        "description": "Generate targeted follow-up questions for missing bug-report fields.",
        "parameters": {
            "type": "object",
            "properties": {
                "report": {"type": "object", "description": "Bug report dict."},
                "lang": {"type": "string", "enum": ["en", "zh"], "description": "Question language (default en)."},
            },
            "required": ["report"],
        },
    },
    {
        "name": "audit_feedback_batch",
        "description": "Summarize triage readiness, average score, and top missing fields across a batch of reports.",
        "parameters": {
            "type": "object",
            "properties": {"reports": {"type": "array", "description": "List of bug report dicts."}},
            "required": ["reports"],
        },
    },
    {
        "name": "render_triage_report",
        "description": "Render combined Markdown or JSON triage completeness report with clarifying prompts.",
        "parameters": {
            "type": "object",
            "properties": {
                "reports": {"type": "array", "description": "List of bug report dicts."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["reports"],
        },
    },
]

_REPRO_RE = re.compile(
    r"(?:\bsteps?\s+to\s+reproduce\b|\brepro\b|\bsteps?\s*:|(?:^|[\s.;:。；：])1[.)]\s+\S|\bwhen\s+i\s+click\b|复现步骤|重现步骤|操作步骤)",
    re.IGNORECASE,
)
_EXPECTED_RE = re.compile(r"(?:\b(?:expected|should\s+(?:be|return|show|have)|supposed\s+to)\b|预期|期望|应该)", re.IGNORECASE)
_ACTUAL_RE = re.compile(r"(?:\b(?:actual|instead|observed|returns?|shows?\s+error|crashes?|fails?)\b|实际|结果却是|报错|崩溃)", re.IGNORECASE)
_ENV_RE = re.compile(r"(?:\bv?\d+\.\d+(?:\.\d+)?\b|\b(?:linux|macos|windows|ubuntu|ios|android|chrome|firefox|safari|edge|python|node|staging|prod|production)\b|版本|环境|浏览器|系统)", re.IGNORECASE)
_EVIDENCE_RE = re.compile(r"(?:\b(?:traceback|stack\s*trace|http\s*[45]\d\d|err_[a-z0-9_]+|screenshot|log|request[-_\s]?id)\b|截图|日志|堆栈|错误码)", re.IGNORECASE)

_CRIT_SIGNAL_RE = re.compile(r"(?:\b(?:outage|down\s+for\s+all|data\s+loss|corruption|security\s+breach|unauthorized\s+access|payment\s+blocked|cannot\s+login\s+for\s+anyone)\b|全面宕机|数据丢失|安全漏洞|越权|无法登录|支付中断)", re.IGNORECASE)
_HIGH_SIGNAL_RE = re.compile(r"(?:\b(?:crash(?:es|ing)?|500|502|503|broken\s+in\s+prod|major\s+feature|no\s+workaround|blocked)\b|崩溃|阻塞|无临时方案|生产环境异常)", re.IGNORECASE)
_LOW_SIGNAL_RE = re.compile(r"(?:\b(?:typo|cosmetic|minor\s+ui|alignment|color|tooltip|spacing|nice\s+to\s+have)\b|错别字|样式|对齐|配色|文案微调)", re.IGNORECASE)
_SEV_ORDER = {"critical": 4, "sev0": 4, "sev1": 4, "p0": 4, "high": 3, "p1": 3, "medium": 2, "p2": 2, "normal": 2, "low": 1, "p3": 1, "p4": 1}
_SEV_NAME = {4: "critical", 3: "high", 2: "medium", 1: "low"}
_QUESTIONS_EN = {
    "repro_steps": "Could you share exact numbered steps to reproduce the issue?",
    "expected_actual": "What did you expect to happen, and what happened instead?",
    "environment": "Which app version, OS/browser, and environment (prod/staging) are affected?",
    "evidence": "Please attach an error code, log snippet, or request ID from the failure.",
}
_QUESTIONS_ZH = {
    "repro_steps": "请补充可重现该问题的编号操作步骤？",
    "expected_actual": "请说明预期结果与实际出现的结果分别是什么？",
    "environment": "请补充受影响的版本号、操作系统/浏览器及环境（生产/预发）？",
    "evidence": "请附上错误码、关键日志片段或请求 ID？",
}


def calibrate_severity(body: str, claimed_severity: str = "") -> dict[str, Any]:
    if not isinstance(body, str):
        raise ValueError("body must be a string.")
    claimed_raw = str(claimed_severity or "").strip().lower()
    claimed_rank = _SEV_ORDER.get(claimed_raw, 0)

    if _CRIT_SIGNAL_RE.search(body):
        suggested_rank, signal = 4, "critical_impact_signal"
    elif _HIGH_SIGNAL_RE.search(body):
        suggested_rank, signal = 3, "high_impact_signal"
    elif _LOW_SIGNAL_RE.search(body):
        suggested_rank, signal = 1, "cosmetic_or_minor_signal"
    else:
        suggested_rank, signal = 2, "default_medium"

    if claimed_rank == 0:
        status = "unassigned"
    elif claimed_rank < suggested_rank:
        status = "understated"
    elif claimed_rank - suggested_rank >= 2:
        status = "inflated"
    else:
        status = "aligned"

    return {
        "claimed_severity": claimed_raw or None,
        "suggested_severity": _SEV_NAME[suggested_rank],
        "signal": signal,
        "status": status,
    }


def grade_bug_report(report: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(report, dict):
        raise ValueError("report must be an object.")
    rid = str(report.get("id") or "BUG-1").strip()
    title = str(report.get("title") or "").strip()
    body = str(report.get("body") or report.get("description") or "").strip()
    combined = f"{title}\n{body}"

    has_repro = bool(_REPRO_RE.search(combined))
    has_exp = bool(_EXPECTED_RE.search(combined))
    has_act = bool(_ACTUAL_RE.search(combined))
    has_exp_act = has_exp and has_act
    has_env = bool(_ENV_RE.search(combined)) or bool(report.get("version") or report.get("environment"))
    has_ev = bool(_EVIDENCE_RE.search(combined)) or bool(report.get("logs") or report.get("attachments"))

    score = (
        (30.0 if has_repro else 0.0)
        + (25.0 if has_exp_act else (10.0 if (has_exp or has_act) else 0.0))
        + (25.0 if has_env else 0.0)
        + (20.0 if has_ev else 0.0)
    )
    missing: list[str] = []
    if not has_repro:
        missing.append("repro_steps")
    if not has_exp_act:
        missing.append("expected_actual")
    if not has_env:
        missing.append("environment")
    if not has_ev:
        missing.append("evidence")

    sev = calibrate_severity(combined, str(report.get("claimed_severity") or report.get("severity") or ""))
    tier = "triage_ready" if score >= 75 else ("needs_info" if score >= 40 else "incomplete")
    return {
        "id": rid,
        "title": title[:90],
        "score": score,
        "tier": tier,
        "checks": {
            "repro_steps": has_repro,
            "expected_actual": has_exp_act,
            "environment": has_env,
            "evidence": has_ev,
        },
        "missing": missing,
        "severity_check": sev,
    }


def draft_clarifying_questions(report: dict[str, Any], lang: str = "en") -> dict[str, Any]:
    graded = grade_bug_report(report)
    bank = _QUESTIONS_ZH if str(lang).strip().lower() == "zh" else _QUESTIONS_EN
    questions = [bank[key] for key in graded["missing"] if key in bank]
    return {
        "id": graded["id"],
        "tier": graded["tier"],
        "question_count": len(questions),
        "questions": questions,
    }


def audit_feedback_batch(reports: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(reports, list) or not reports:
        raise ValueError("reports must be a non-empty list.")
    graded = [grade_bug_report(r) for r in reports]
    n = len(graded)
    ready = sum(1 for g in graded if g["tier"] == "triage_ready")
    avg = round(sum(g["score"] for g in graded) / n, 1)
    missing_counts = Counter(m for g in graded for m in g["missing"])
    return {
        "report_count": n,
        "triage_ready_count": ready,
        "triage_ready_ratio": round(ready / n, 3),
        "avg_score": avg,
        "top_missing_fields": dict(missing_counts.most_common(4)),
        "reports": graded,
    }


def render_triage_report(reports: list[dict[str, Any]], output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    batch = audit_feedback_batch(reports)
    if fmt == "json":
        return {"format": "json", "report": batch}
    lines = [
        "# Feedback Triage QA Report",
        "",
        f"- **Reports Audited**: {batch['report_count']} (triage-ready {batch['triage_ready_count']}, avg score {batch['avg_score']})",
        "",
        "| ID | Score | Tier | Severity | Missing |",
        "| --- | --- | --- | --- | --- |",
    ]
    for g in batch["reports"]:
        miss = ", ".join(g["missing"]) or "none"
        sev = f"{g['severity_check']['suggested_severity']} ({g['severity_check']['status']})"
        lines.append(f"| {g['id']} | {g['score']} | `{g['tier']}` | {sev} | {miss} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": batch}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "grade_bug_report":
            res = grade_bug_report(params.get("report"))
        elif name == "calibrate_severity":
            res = calibrate_severity(params.get("body", ""), params.get("claimed_severity", ""))
        elif name == "draft_clarifying_questions":
            res = draft_clarifying_questions(params.get("report"), params.get("lang", "en"))
        elif name == "audit_feedback_batch":
            res = audit_feedback_batch(params.get("reports", []))
        elif name == "render_triage_report":
            res = render_triage_report(params.get("reports", []), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Feedback Triage QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
