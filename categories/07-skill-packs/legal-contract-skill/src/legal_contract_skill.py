"""Pure-Python stdlib engine for the SuperAI Contract Clause Checklist Skill.

NOTE: Educational checklist tool only. Outputs are NOT legal advice.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-legal-contract-skill"
DISCLAIMER_EN = "Educational checklist only — NOT legal advice. Consult qualified legal counsel before signing."
DISCLAIMER_ZH = "仅用于通俗语言条款自查与风险提示，不构成正式法律意见。签署前请咨询持证律师。"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_clauses",
        "description": "Analyze contract text against a plain-language 9-category clause checklist (not legal advice).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "highlight_redlines",
        "description": "Highlight common contract redline risk phrases with plain-language explanations (not legal advice).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_bilingual_summary",
        "description": "Generate an English and Chinese plain-language contract checklist summary (not legal advice).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "contract_title": {"type": "string"},
            },
            "required": ["text"],
        },
    },
]

# (key, label_en, label_zh, pattern, guidance_en, guidance_zh)
_CLAUSE_CHECKS: tuple[tuple[str, str, str, re.Pattern[str], str, str], ...] = (
    (
        "liability",
        "Limitation of Liability",
        "责任限制",
        re.compile(r"\b(?:liability|liable|indemnif\w*|consequential\s+damages)\b|责任限制|赔偿责任|违约责任|间接损失", re.IGNORECASE),
        "Check whether liability is capped (e.g., fees paid in 12 months) and mutual.",
        "核查是否约定责任上限（如过去 12 个月费用总额）及双方对等。",
    ),
    (
        "ip",
        "Intellectual Property",
        "知识产权",
        re.compile(r"\b(?:intellectual\s+property|copyright|patent|trademark|work\s+made\s+for\s+hire|license)\b|知识产权|著作权|专利|商标|归属|授权许可", re.IGNORECASE),
        "Separate pre-existing background IP from newly created deliverables.",
        "区分既有背景知识产权与本次交付成果的归属与许可范围。",
    ),
    (
        "payment",
        "Payment Terms",
        "付款与发票",
        re.compile(r"\b(?:payment|invoice|fee|fees|net\s+\d+|refund|taxes?)\b|付款|费用|结算|发票|逾期|退款|税费", re.IGNORECASE),
        "Confirm milestones, invoice timing, accepted currency, late fees, and taxes.",
        "确认付款节点、开票周期、币种、逾期违约金及含税口径。",
    ),
    (
        "termination",
        "Termination & Exit",
        "终止与退出",
        re.compile(r"\b(?:terminate|termination|notice\s+period|cure\s+period|exit)\b|解除|终止|提前通知|补救期|退场", re.IGNORECASE),
        "Verify notice period, opportunity to cure breach, refunds, and data export.",
        "核对提前通知期、违约补救期、费用结算及数据导出安排。",
    ),
    (
        "confidentiality",
        "Confidentiality",
        "保密义务",
        re.compile(r"\b(?:confidential|confidentiality|non-disclosure|nda|trade\s+secret)\b|保密|商业秘密|不得披露|保密期限", re.IGNORECASE),
        "Check scope, standard carve-outs, and how long secrecy survives after exit.",
        "检查保密范围、常见例外情形及合同终止后的存续期限。",
    ),
    (
        "dispute_resolution",
        "Governing Law & Disputes",
        "法律适用与争议解决",
        re.compile(r"\b(?:governing\s+law|jurisdiction|arbitration|court|venue)\b|争议解决|管辖|仲裁|适用法律|法院", re.IGNORECASE),
        "Confirm governing law, forum location, and whether arbitration applies.",
        "明确适用法律、管辖法院或仲裁机构地点。",
    ),
    (
        "warranty",
        "Warranties & SLA",
        "保证与服务等级",
        re.compile(r"\b(?:warranty|warranties|sla|uptime|as-is|disclaimer)\b|保证|担保|服务等级|可用性|按现状", re.IGNORECASE),
        "Review whether core deliverables carry reasonable performance commitments.",
        "确认核心交付物是否具备合理的质量保证或 SLA 承诺。",
    ),
    (
        "force_majeure",
        "Force Majeure",
        "不可抗力",
        re.compile(r"\b(?:force\s+majeure|act\s+of\s+god)\b|不可抗力|自然灾害|战争", re.IGNORECASE),
        "Ensure notice duties and termination rights exist for prolonged disruption.",
        "确认发生不可抗力时的通知义务及长期无法履行时的解除权。",
    ),
    (
        "data_privacy",
        "Data Protection & Privacy",
        "数据保护与隐私",
        re.compile(r"\b(?:personal\s+data|privacy|gdpr|data\s+protection|security\s+breach|data\s+processing)\b|个人信息|数据安全|隐私|数据处理|泄露通知", re.IGNORECASE),
        "Clarify data handling, breach notification timing, and deletion upon exit.",
        "明确数据处理边界、泄露通知时限及合作结束后的删除义务。",
    ),
)

# (code, severity, pattern, reason_en, prompt_en)
_REDLINE_RULES: tuple[tuple[str, str, re.Pattern[str], str, str], ...] = (
    (
        "unlimited_liability",
        "high",
        re.compile(r"\b(?:unlimited\s+liability|without\s+(?:any\s+)?cap\s+on\s+liability)\b|无限连带责任|无限责任|赔偿无上限", re.IGNORECASE),
        "Exposes a party to uncapped financial loss beyond the contract value.",
        "Ask counsel about capping direct damages to a reasonable multiple of fees paid.",
    ),
    (
        "unilateral_amendment",
        "high",
        re.compile(r"\b(?:modify|amend|change)\s+(?:this\s+agreement|these\s+terms)\s+at\s+any\s+time\b|单方随时修改|有权单方面变更条款", re.IGNORECASE),
        "Allows one side to alter binding terms without mutual written consent.",
        "Request prior notice and mutual written agreement (or penalty-free exit) for material changes.",
    ),
    (
        "unilateral_termination",
        "medium",
        re.compile(r"\b(?:terminate\s+at\s+any\s+time\s+without\s+notice|immediate\s+termination\s+without\s+cause)\b|随时无理由单方解除|无需通知即可终止", re.IGNORECASE),
        "Creates sudden operational risk with no transition window.",
        "Negotiate a reasonable advance notice window and pro-rata refund of prepaid fees.",
    ),
    (
        "auto_renewal",
        "medium",
        re.compile(r"\b(?:auto(?:matically)?\s+renew(?:s|al)?|evergreen\s+term)\b|自动续期|自动续费", re.IGNORECASE),
        "Can lock you into another billing cycle if cancellation deadlines are missed.",
        "Ask for advance renewal reminders or opt-in renewal confirmation.",
    ),
    (
        "broad_ip_assignment",
        "high",
        re.compile(r"\b(?:irrevocably\s+assigns?\s+all\s+intellectual\s+property|all\s+pre-existing\s+and\s+future\s+ip)\b|全部知识产权均无条件转让|包含既有知识产权", re.IGNORECASE),
        "May transfer pre-existing tools, libraries, or core know-how unintentionally.",
        "Carve out pre-existing background IP and limit assignment to paid deliverables.",
    ),
    (
        "asymmetric_indemnity",
        "medium",
        re.compile(r"\b(?:solely\s+indemnif\w*|hold\s+harmless\s+from\s+all\s+claims)\b|单方承担全部赔偿|使对方免受一切索赔", re.IGNORECASE),
        "Shifts broad third-party claim exposure onto one party only.",
        "Consider narrowing scope to third-party claims caused by the party's breach or negligence.",
    ),
    (
        "perpetual_exclusivity",
        "medium",
        re.compile(r"\b(?:perpetual\s+exclusiv\w*|non-compete\s+for\s+\d+\s+years)\b|永久独家|排他性永久", re.IGNORECASE),
        "Restricts future business relationships indefinitely or for an extended period.",
        "Tie exclusivity to clear geographic, product, minimum-purchase, and time bounds.",
    ),
    (
        "high_late_penalty",
        "low",
        re.compile(r"\b(?:penalty\s+of\s+\d+(?:\.\d+)?%\s+per\s+day)\b|每日违约金|按日.{0,4}千分之|按日.{0,4}百分之", re.IGNORECASE),
        "Daily compounding penalties can escalate quickly on disputed invoices.",
        "Clarify grace periods, dispute holds, and a total cap on late charges.",
    ),
)


def _snippet(text: str, start: int, end: int, pad: int = 40) -> str:
    left = max(0, start - pad)
    right = min(len(text), end + pad)
    return text[left:right].replace("\n", " ").strip()


def analyze_clauses(text: str) -> dict[str, Any]:
    """Check contract text against 9 foundational plain-language clause categories."""
    raw = str(text)
    if not raw.strip():
        raise ValueError("text must be a non-empty string")

    present: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for key, label_en, label_zh, pattern, g_en, g_zh in _CLAUSE_CHECKS:
        match = pattern.search(raw)
        if match:
            present.append({
                "key": key,
                "label_en": label_en,
                "label_zh": label_zh,
                "status": "found",
                "excerpt": _snippet(raw, match.start(), match.end()),
                "guidance_en": g_en,
                "guidance_zh": g_zh,
            })
        else:
            missing.append({
                "key": key,
                "label_en": label_en,
                "label_zh": label_zh,
                "status": "missing",
                "guidance_en": g_en,
                "guidance_zh": g_zh,
            })

    coverage_pct = round((len(present) / len(_CLAUSE_CHECKS)) * 100.0, 1)
    return {
        "total_categories": len(_CLAUSE_CHECKS),
        "found_count": len(present),
        "missing_count": len(missing),
        "coverage_pct": coverage_pct,
        "found_clauses": present,
        "missing_clauses": missing,
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_zh": DISCLAIMER_ZH,
    }


def highlight_redlines(text: str) -> dict[str, Any]:
    """Scan contract text for common redline risk phrases."""
    raw = str(text)
    if not raw.strip():
        raise ValueError("text must be a non-empty string")

    findings: list[dict[str, Any]] = []
    for code, severity, pattern, reason, prompt in _REDLINE_RULES:
        for match in pattern.finditer(raw):
            line_no = raw.count("\n", 0, match.start()) + 1
            findings.append({
                "code": code,
                "severity": severity,
                "line": line_no,
                "matched_text": match.group(0),
                "excerpt": _snippet(raw, match.start(), match.end()),
                "reason_en": reason,
                "negotiation_prompt": prompt,
            })

    sev_counts = Counter(f["severity"] for f in findings)
    risk_posture = (
        "HIGH"
        if sev_counts.get("high", 0) > 0
        else "MEDIUM"
        if sev_counts.get("medium", 0) > 0
        else "LOW"
    )
    return {
        "risk_posture": risk_posture,
        "redline_count": len(findings),
        "severity_counts": {
            "high": sev_counts.get("high", 0),
            "medium": sev_counts.get("medium", 0),
            "low": sev_counts.get("low", 0),
        },
        "findings": findings,
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_zh": DISCLAIMER_ZH,
    }


def build_bilingual_summary(text: str, contract_title: str = "Contract Draft") -> dict[str, Any]:
    """Generate a bilingual English + Chinese executive checklist summary."""
    title = str(contract_title).strip() or "Contract Draft"
    clause_report = analyze_clauses(text)
    redline_report = highlight_redlines(text)

    found_en = ", ".join(c["label_en"] for c in clause_report["found_clauses"]) or "None detected"
    missing_en = ", ".join(c["label_en"] for c in clause_report["missing_clauses"]) or "None"
    found_zh = "、".join(c["label_zh"] for c in clause_report["found_clauses"]) or "暂未识别"
    missing_zh = "、".join(c["label_zh"] for c in clause_report["missing_clauses"]) or "无"

    questions_en = [
        f"Confirm whether '{c['label_en']}' is intentionally omitted or defined in an attached schedule."
        for c in clause_report["missing_clauses"][:3]
    ] + [f"Review redline '{f['code']}' on line {f['line']}: {f['negotiation_prompt']}" for f in redline_report["findings"][:3]]

    summary_en = (
        f"Summary for '{title}': {clause_report['found_count']}/{clause_report['total_categories']} "
        f"core clause categories detected ({clause_report['coverage_pct']}%). "
        f"Risk posture: {redline_report['risk_posture']} ({redline_report['redline_count']} redline signal(s)). "
        f"Covered: {found_en}. Missing: {missing_en}. {DISCLAIMER_EN}"
    )
    summary_zh = (
        f"《{title}》自查摘要：共识别 {clause_report['found_count']}/{clause_report['total_categories']} 项核心条款"
        f"（覆盖率 {clause_report['coverage_pct']}%），风险提示等级：{redline_report['risk_posture']}"
        f"（发现 {redline_report['redline_count']} 处红线信号）。"
        f"已识别：{found_zh}。待核查缺失：{missing_zh}。{DISCLAIMER_ZH}"
    )

    return {
        "contract_title": title,
        "coverage_pct": clause_report["coverage_pct"],
        "risk_posture": redline_report["risk_posture"],
        "redline_count": redline_report["redline_count"],
        "summary_en": summary_en,
        "summary_zh": summary_zh,
        "questions_for_counsel": questions_en,
        "disclaimer_en": DISCLAIMER_EN,
        "disclaimer_zh": DISCLAIMER_ZH,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH tool calls with a uniform response envelope."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "analyze_clauses":
            return {"ok": True, "result": analyze_clauses(text=args["text"])}
        if tool_name == "highlight_redlines":
            return {"ok": True, "result": highlight_redlines(text=args["text"])}
        if tool_name == "build_bilingual_summary":
            return {
                "ok": True,
                "result": build_bilingual_summary(
                    text=args["text"],
                    contract_title=args.get("contract_title", "Contract Draft"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI Contract Clause Checklist Skill CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1

    response = handle_tool(parsed.tool, arguments)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
