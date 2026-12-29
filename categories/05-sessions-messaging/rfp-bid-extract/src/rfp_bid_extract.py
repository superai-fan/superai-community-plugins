"""RFP Bid Extract: MUST/SHOULD/MAY requirement miner, compliance matrix, and bid-readiness scorer."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rfp-bid-extract"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_rfp_requirements",
        "description": "Extract MUST/SHOULD/MAY normative requirements with section references and suggested owners.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "RFP/RFI document or thread text."}},
            "required": ["text"],
        },
    },
    {
        "name": "build_compliance_matrix",
        "description": "Combine extracted RFP requirements with team response statuses (comply/partial/gap/tbd).",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "RFP/RFI source text."},
                "responses": {"type": "object", "description": "Optional map of section/req_id -> {status, owner, note}."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "detect_submission_gaps",
        "description": "Flag unanswered or non-compliant mandatory (MUST) requirements blocking bid submission.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "RFP/RFI text."},
                "responses": {"type": "object", "description": "Optional response map."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "score_bid_readiness",
        "description": "Compute weighted bid-readiness score (0-100) and go/conditional_go/no_go verdict.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "RFP/RFI text."},
                "responses": {"type": "object", "description": "Optional response map."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_rfp_matrix_report",
        "description": "Render compliance matrix and readiness verdict as Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "RFP/RFI text."},
                "responses": {"type": "object", "description": "Optional response map."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["text"],
        },
    },
]

_SECTION_RE = re.compile(r"^\s*(?:Section\s+|§\s*)?(\d+(?:\.\d+){0,3})[.):\s-]+(.+)$", re.IGNORECASE)
_MUST_RE = re.compile(r"(?:\b(?:MUST|SHALL|REQUIRED|MANDATORY|MUST\s+NOT|SHALL\s+NOT)\b|必须|须|不得|强制要求|必选)", re.IGNORECASE)
_SHOULD_RE = re.compile(r"(?:\b(?:SHOULD|RECOMMENDED|EXPECTED\s+TO|PREFERRED)\b|应当|建议|优先支持|期望)", re.IGNORECASE)
_MAY_RE = re.compile(r"(?:\b(?:MAY|OPTIONAL|NICE\s+TO\s+HAVE|CAN\s+OPTIONALLY)\b|可以|可选|视情况)", re.IGNORECASE)
_DOMAIN_OWNERS: list[tuple[str, re.Pattern[str]]] = [
    ("security", re.compile(r"(?:\b(?:sso|mfa|saml|oauth|encrypt\w*|soc\s*2|iso|gdpr|audit\s+log|rbac|pen[\s-]?test)\b|加密|审计日志|单点登录|权限|安全|合规)", re.IGNORECASE)),
    ("legal", re.compile(r"(?:\b(?:indemnif\w*|liability|governing\s+law|insurance|warranty|ip\s+rights|dpa|termination)\b|赔偿|责任|管辖|保修|知识产权|违约)", re.IGNORECASE)),
    ("ops", re.compile(r"(?:\b(?:sla|uptime|rto|rpo|backup|failover|multi[\s-]?region|support\s+hours|24x7)\b|可用性|备份|容灾|多活|运维|响应时间)", re.IGNORECASE)),
    ("finance", re.compile(r"(?:\b(?:pricing|invoice|net\s*\d+|billing|currency|discount|payment\s+terms)\b|报价|发票|付款|账期|价格)", re.IGNORECASE)),
]
_LEVEL_WEIGHT = {"MUST": 3.0, "SHOULD": 1.5, "MAY": 0.5}
_STATUS_CREDIT = {"comply": 1.0, "yes": 1.0, "met": 1.0, "partial": 0.5, "roadmap": 0.35, "gap": 0.0, "no": 0.0, "tbd": 0.0}


def _infer_owner(text: str) -> str:
    for owner, pattern in _DOMAIN_OWNERS:
        if pattern.search(text):
            return owner
    return "product"


def _classify_level(text: str) -> str | None:
    if _MUST_RE.search(text):
        return "MUST"
    if _SHOULD_RE.search(text):
        return "SHOULD"
    if _MAY_RE.search(text):
        return "MAY"
    return None


def extract_rfp_requirements(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    reqs: list[dict[str, Any]] = []
    cur_section = "0"
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        sec_m = _SECTION_RE.match(line)
        if sec_m:
            cur_section = sec_m.group(1)
            body = sec_m.group(2).strip()
        else:
            body = line
        level = _classify_level(body)
        if not level:
            continue
        req_id = f"REQ-{len(reqs) + 1:02d}"
        reqs.append({
            "req_id": req_id,
            "section": cur_section,
            "line": line_no,
            "level": level,
            "owner": _infer_owner(body),
            "text": body[:180],
        })
    counts = Counter(r["level"] for r in reqs)
    return {
        "requirement_count": len(reqs),
        "level_counts": {"MUST": counts["MUST"], "SHOULD": counts["SHOULD"], "MAY": counts["MAY"]},
        "requirements": reqs,
    }


def build_compliance_matrix(text: str, responses: dict[str, Any] | None = None) -> dict[str, Any]:
    extracted = extract_rfp_requirements(text)
    resp_map = responses if isinstance(responses, dict) else {}
    rows: list[dict[str, Any]] = []

    for r in extracted["requirements"]:
        match = resp_map.get(r["req_id"]) or resp_map.get(r["section"]) or {}
        if isinstance(match, str):
            status = match.strip().lower()
            owner = r["owner"]
            note = ""
        elif isinstance(match, dict):
            status = str(match.get("status") or "tbd").strip().lower()
            owner = str(match.get("owner") or r["owner"]).strip()
            note = str(match.get("note") or "").strip()
        else:
            status, owner, note = "tbd", r["owner"], ""
        if status not in _STATUS_CREDIT:
            status = "tbd"
        rows.append({
            **r,
            "owner": owner,
            "status": status,
            "note": note,
        })
    status_counts = Counter(row["status"] for row in rows)
    return {
        "row_count": len(rows),
        "level_counts": extracted["level_counts"],
        "status_counts": dict(status_counts),
        "matrix": rows,
    }


def detect_submission_gaps(text: str, responses: dict[str, Any] | None = None) -> dict[str, Any]:
    built = build_compliance_matrix(text, responses=responses)
    must_gaps = [r for r in built["matrix"] if r["level"] == "MUST" and _STATUS_CREDIT[r["status"]] < 1.0]
    should_gaps = [r for r in built["matrix"] if r["level"] == "SHOULD" and r["status"] in {"gap", "no", "tbd"}]
    return {
        "must_gap_count": len(must_gaps),
        "should_gap_count": len(should_gaps),
        "compliant_for_submit": len(must_gaps) == 0 and built["row_count"] > 0,
        "must_gaps": must_gaps,
        "should_gaps": should_gaps,
    }


def score_bid_readiness(text: str, responses: dict[str, Any] | None = None) -> dict[str, Any]:
    built = build_compliance_matrix(text, responses=responses)
    gaps = detect_submission_gaps(text, responses=responses)
    if not built["matrix"]:
        return {"readiness_score": 0.0, "verdict": "no_go", "must_gap_count": 0, "row_count": 0}
    total_w = sum(_LEVEL_WEIGHT[r["level"]] for r in built["matrix"])
    earned_w = sum(_LEVEL_WEIGHT[r["level"]] * _STATUS_CREDIT[r["status"]] for r in built["matrix"])
    score = round((earned_w / max(0.1, total_w)) * 100.0, 1)
    if gaps["must_gap_count"] == 0 and score >= 75.0:
        verdict = "go"
    elif gaps["must_gap_count"] <= 1 and score >= 50.0:
        verdict = "conditional_go"
    else:
        verdict = "no_go"
    return {
        "readiness_score": score,
        "verdict": verdict,
        "row_count": built["row_count"],
        "must_gap_count": gaps["must_gap_count"],
        "should_gap_count": gaps["should_gap_count"],
    }


def render_rfp_matrix_report(text: str, responses: dict[str, Any] | None = None, output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    built = build_compliance_matrix(text, responses=responses)
    readiness = score_bid_readiness(text, responses=responses)
    payload = {"readiness": readiness, "matrix": built}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# RFP Compliance Matrix Report",
        "",
        f"- **Bid Readiness**: `{readiness['verdict'].upper()}` (score {readiness['readiness_score']})",
        f"- **Requirements**: {built['row_count']} (MUST {built['level_counts']['MUST']} | SHOULD {built['level_counts']['SHOULD']} | MAY {built['level_counts']['MAY']})",
        f"- **Mandatory Gaps**: {readiness['must_gap_count']}",
        "",
        "| ID | Sec | Level | Owner | Status | Requirement |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in built["matrix"]:
        lines.append(f"| {r['req_id']} | {r['section']} | `{r['level']}` | {r['owner']} | {r['status']} | {r['text'][:55]} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_rfp_requirements":
            res = extract_rfp_requirements(params.get("text", ""))
        elif name == "build_compliance_matrix":
            res = build_compliance_matrix(params.get("text", ""), params.get("responses"))
        elif name == "detect_submission_gaps":
            res = detect_submission_gaps(params.get("text", ""), params.get("responses"))
        elif name == "score_bid_readiness":
            res = score_bid_readiness(params.get("text", ""), params.get("responses"))
        elif name == "render_rfp_matrix_report":
            res = render_rfp_matrix_report(params.get("text", ""), params.get("responses"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RFP Bid Extract CLI")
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
