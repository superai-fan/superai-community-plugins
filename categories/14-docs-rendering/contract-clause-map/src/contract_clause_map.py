"""Contract Clause Map & Diff Checklist (合同条款结构映射与比对清单).

Pure Python 3.12 standard-library plugin providing:
- Hierarchical contract clause tree parsing (numeric, Chinese legal, Article, Markdown)
- Missing-clause checklist auditing against built-in or custom template profiles
- Party obligation and deadline/notice-window extraction
- Zero-CDN side-by-side clause diff HTML report rendering
"""

from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-contract-clause-map"

_PROFILES: dict[str, list[dict[str, Any]]] = {
    "saas": [
        {"key": "scope", "label": "Service Scope & SLA", "required": True, "keywords": ["scope", "service", "sla", "uptime", "服务范围", "可用性"]},
        {"key": "fees", "label": "Fees & Payment Terms", "required": True, "keywords": ["fee", "payment", "invoice", "billing", "费用", "付款", "结算"]},
        {"key": "data_privacy", "label": "Data Protection & Privacy", "required": True, "keywords": ["privacy", "personal data", "gdpr", "数据保护", "隐私", "个人信息"]},
        {"key": "ip", "label": "Intellectual Property", "required": True, "keywords": ["intellectual property", "ownership", "license", "知识产权", "著作权"]},
        {"key": "confidentiality", "label": "Confidentiality", "required": True, "keywords": ["confidential", "non-disclosure", "保密"]},
        {"key": "liability", "label": "Limitation of Liability", "required": True, "keywords": ["liability", "cap", "indemn", "责任限制", "赔偿"]},
        {"key": "termination", "label": "Term & Termination", "required": True, "keywords": ["termination", "renewal", "term", "终止", "解除", "期限"]},
        {"key": "governing_law", "label": "Governing Law & Disputes", "required": True, "keywords": ["governing law", "jurisdiction", "arbitration", "适用法律", "争议", "仲裁"]},
        {"key": "security", "label": "Security & Incident Notice", "required": False, "keywords": ["security", "breach", "incident", "安全", "泄露", "应急"]},
    ],
    "nda": [
        {"key": "definition", "label": "Definition of Confidential Info", "required": True, "keywords": ["confidential information", "definition", "保密信息", "定义"]},
        {"key": "exclusions", "label": "Exclusions", "required": True, "keywords": ["exclusion", "publicly available", "exception", "除外", "例外"]},
        {"key": "obligations", "label": "Non-Disclosure Obligations", "required": True, "keywords": ["protect", "disclose", "shall not", "保密义务", "不得披露"]},
        {"key": "term", "label": "Term & Survival", "required": True, "keywords": ["term", "survival", "duration", "期限", "存续"]},
        {"key": "return", "label": "Return or Destruction", "required": True, "keywords": ["return", "destroy", "destruction", "返还", "销毁"]},
        {"key": "remedies", "label": "Remedies & Injunctive Relief", "required": False, "keywords": ["remedy", "injunctive", "breach", "违约", "救济"]},
        {"key": "governing_law", "label": "Governing Law", "required": True, "keywords": ["governing law", "jurisdiction", "适用法律", "管辖"]},
    ],
    "procurement": [
        {"key": "deliverables", "label": "Deliverables & Specs", "required": True, "keywords": ["deliverable", "specification", "quantity", "交付物", "标的", "规格"]},
        {"key": "acceptance", "label": "Inspection & Acceptance", "required": True, "keywords": ["acceptance", "inspection", "testing", "验收", "检验"]},
        {"key": "pricing", "label": "Price & Payment Schedule", "required": True, "keywords": ["price", "payment", "milestone", "价格", "付款", "里程碑"]},
        {"key": "delivery", "label": "Delivery Schedule & Delay Penalty", "required": True, "keywords": ["delivery", "delay", "liquidated damages", "交货", "逾期", "违约金"]},
        {"key": "warranty", "label": "Warranty & Maintenance", "required": True, "keywords": ["warranty", "defect", "repair", "质保", "保修", "缺陷"]},
        {"key": "force_majeure", "label": "Force Majeure", "required": False, "keywords": ["force majeure", "不可抗力"]},
        {"key": "termination", "label": "Termination", "required": True, "keywords": ["termination", "cancel", "终止", "解除"]},
    ],
}

_OBLIGATION_PAT = r"\b(?:shall\s+not|must\s+not|shall|must|agrees?\s+to|is\s+required\s+to|is\s+obligated\s+to|will\s+promptly)\b|(?:不得|应当|须|必须|承诺|有义务)"
_DEADLINE_PAT = r"(?:within|no\s+later\s+than|at\s+least|prior\s+to|before|after)\s+(\d+\s*(?:business\s+days?|calendar\s+days?|days?|weeks?|months?|years?|hours?))|(?:在?\d+\s*(?:个?工作日|自然日|日|天|周|个月|年|小时)(?:内|前|之前|以上)?)"
_DATE_PAT = r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b|\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日?"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_clause_tree",
        "description": "Parse contract text into a hierarchical clause tree and flat clause list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Raw contract text or Markdown."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "check_clause_checklist",
        "description": "Audit contract text against built-in (saas/nda/procurement) or custom clause checklists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Raw contract text."},
                "profile": {"type": "string", "enum": ["saas", "nda", "procurement"], "default": "saas"},
                "custom_checklist": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "extract_obligations_deadlines",
        "description": "Extract mandatory party obligations, notice windows, durations, and dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Raw contract text."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_clause_diff_html",
        "description": "Compare two contract versions and render zero-CDN side-by-side clause diff HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_text": {"type": "string", "description": "Baseline contract text."},
                "new_text": {"type": "string", "description": "Revised contract text."},
                "title": {"type": "string", "default": "Contract Clause Comparison"},
            },
            "required": ["old_text", "new_text"],
        },
    },
]


def _match_heading(line: str) -> tuple[int, str, str] | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 140:
        return None
    m_md = re.match(r"^(#{1,4})\s+(.+?)\s*$", stripped)
    if m_md:
        title = m_md.group(2).strip()
        num_m = re.match(r"^((?:\d+(?:\.\d+)*)|第[零一二三四五六七八九十百\d]+[章节条款]|Article\s+\d+)\s*[.、:：\s]\s*(.*)$", title, re.IGNORECASE)
        if num_m:
            return len(m_md.group(1)), num_m.group(1).strip(), num_m.group(2).strip() or title
        return len(m_md.group(1)), f"H{len(m_md.group(1))}", title

    m_zh_chap = re.match(r"^(第[零一二三四五六七八九十百\d]+章)\s*(.*)$", stripped)
    if m_zh_chap:
        return 1, m_zh_chap.group(1), m_zh_chap.group(2).strip() or m_zh_chap.group(1)

    m_zh_art = re.match(r"^(第[零一二三四五六七八九十百\d]+[条款])\s*(.*)$", stripped)
    if m_zh_art:
        return 1, m_zh_art.group(1), m_zh_art.group(2).strip() or m_zh_art.group(1)

    m_en_art = re.match(r"^(Article\s+\d+|Section\s+\d+(?:\.\d+)*)\s*[.:–—-]?\s*(.*)$", stripped, re.IGNORECASE)
    if m_en_art:
        num = m_en_art.group(1).strip()
        lv = 1 if num.lower().startswith("article") else min(4, num.count(".") + 1)
        return lv, num, m_en_art.group(2).strip() or num

    m_num = re.match(r"^(\d+(?:\.\d+){1,3}|\d+[.)、])\s+(.+)$", stripped)
    if m_num:
        num = m_num.group(1).rstrip(".)、")
        title = m_num.group(2).strip()
        if len(title) <= 90 and not title.endswith((".", "。", ";", "；")):
            return min(4, num.count(".") + 1), num, title
    return None


def parse_clause_tree(text: str) -> dict[str, Any]:
    """Parse raw contract text into a flat clause list and nested tree."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    flat: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    body: list[str] = []

    def _flush() -> None:
        nonlocal cur, body
        if cur is not None:
            cur["body"] = "\n".join(body).strip()
            cur["word_count"] = len(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", cur["body"]))
            flat.append(cur)
            body = []

    for line in text.replace("\r\n", "\n").splitlines():
        head = _match_heading(line)
        if head is not None:
            _flush()
            lv, number, title = head
            cur = {
                "id": f"C{len(flat) + 1}",
                "level": lv,
                "number": number,
                "title": title,
                "body": "",
                "children": [],
            }
        elif cur is not None:
            body.append(line)
        elif line.strip():
            cur = {
                "id": "C1",
                "level": 1,
                "number": "Preamble",
                "title": "Preamble",
                "body": "",
                "children": [],
            }
            body.append(line)
    _flush()

    tree: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = []
    for clause in flat:
        node = {
            "id": clause["id"],
            "level": clause["level"],
            "number": clause["number"],
            "title": clause["title"],
            "word_count": clause["word_count"],
            "children": [],
        }
        while stack and stack[-1]["level"] >= node["level"]:
            stack.pop()
        if stack:
            stack[-1]["children"].append(node)
        else:
            tree.append(node)
        stack.append(node)

    flat_out = [{k: v for k, v in c.items() if k != "children"} for c in flat]
    return {
        "clause_count": len(flat_out),
        "top_level_count": len(tree),
        "clauses": flat_out,
        "tree": tree,
    }


def check_clause_checklist(
    text: str,
    profile: str = "saas",
    custom_checklist: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verify contract coverage against a built-in profile or custom checklist."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if custom_checklist is not None:
        checklist = custom_checklist
        profile_name = "custom"
    else:
        if profile not in _PROFILES:
            raise ValueError(f"Unsupported profile: {profile}")
        checklist = _PROFILES[profile]
        profile_name = profile

    parsed = parse_clause_tree(text)
    full_lower = text.lower()
    results: list[dict[str, Any]] = []
    missing_required: list[str] = []
    missing_optional: list[str] = []
    present_count = 0

    for item in checklist:
        key = str(item.get("key", "")).strip() or "item"
        label = str(item.get("label", key)).strip()
        required = bool(item.get("required", True))
        keywords = [str(k).lower().strip() for k in (item.get("keywords") or []) if str(k).strip()]
        if not keywords:
            keywords = [key.lower(), label.lower()]

        matched_clauses: list[str] = []
        matched_keywords: list[str] = []
        for kw in keywords:
            if kw in full_lower:
                matched_keywords.append(kw)
        for clause in parsed["clauses"]:
            hay = f"{clause['title']} {clause['body']}".lower()
            if any(kw in hay for kw in keywords):
                matched_clauses.append(f"{clause['number']} {clause['title']}".strip())

        found = len(matched_keywords) > 0
        if found:
            present_count += 1
        elif required:
            missing_required.append(label)
        else:
            missing_optional.append(label)

        results.append(
            {
                "key": key,
                "label": label,
                "required": required,
                "present": found,
                "matched_keywords": matched_keywords,
                "matched_clauses": matched_clauses[:3],
            }
        )

    total = len(checklist)
    coverage_pct = round((present_count / total) * 100.0, 2) if total else 0.0
    if len(missing_required) >= 3:
        risk_level = "high"
    elif missing_required:
        risk_level = "medium"
    elif missing_optional:
        risk_level = "low"
    else:
        risk_level = "none"

    return {
        "profile": profile_name,
        "clause_count": parsed["clause_count"],
        "total_items": total,
        "present_count": present_count,
        "coverage_pct": coverage_pct,
        "risk_level": risk_level,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "items": results,
    }


def _detect_actor(sentence: str) -> str:
    lower = sentence.lower()
    for label, pat in (
        ("Supplier/Provider", r"\b(?:supplier|provider|vendor|licensor|contractor)\b|(?:乙方|供应商|服务商|卖方)"),
        ("Customer/Client", r"\b(?:customer|client|buyer|licensee)\b|(?:甲方|客户|买方|采购方)"),
        ("Both Parties", r"\b(?:both\s+parties|each\s+party|the\s+parties)\b|(?:双方|各方|任何一方)"),
    ):
        if re.search(pat, lower):
            return label
    return "Unspecified"


def extract_obligations_deadlines(text: str) -> dict[str, Any]:
    """Extract mandatory party obligations, notice/deadline durations, and dates."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    parsed = parse_clause_tree(text)
    obligations: list[dict[str, Any]] = []
    deadlines: list[dict[str, Any]] = []
    explicit_dates: list[dict[str, Any]] = []

    for clause in parsed["clauses"]:
        ref = f"{clause['number']} {clause['title']}".strip()
        sentences = re.split(r"(?<=[.!?。；;])\s+|\n+", clause["body"])
        for raw_sent in sentences:
            sent = raw_sent.strip()
            if len(sent) < 6:
                continue
            m_ob = re.search(_OBLIGATION_PAT, sent, re.IGNORECASE)
            d_matches = [m.group(0).strip() for m in re.finditer(_DEADLINE_PAT, sent, re.IGNORECASE)]
            date_matches = [m.group(0).strip() for m in re.finditer(_DATE_PAT, sent)]
            actor = _detect_actor(sent)

            if m_ob:
                obligations.append(
                    {
                        "clause": ref,
                        "actor": actor,
                        "trigger": m_ob.group(0),
                        "polarity": "prohibition" if re.search(r"not|不得", m_ob.group(0), re.IGNORECASE) else "duty",
                        "text": sent[:240],
                        "deadlines": d_matches,
                    }
                )
            for dm in d_matches:
                deadlines.append({"clause": ref, "actor": actor, "term": dm, "context": sent[:180]})
            for dt in date_matches:
                explicit_dates.append({"clause": ref, "date": dt, "context": sent[:180]})

    return {
        "obligation_count": len(obligations),
        "deadline_count": len(deadlines),
        "date_count": len(explicit_dates),
        "obligations": obligations,
        "deadlines": deadlines,
        "explicit_dates": explicit_dates,
    }


def _norm_clause_key(clause: dict[str, Any]) -> str:
    base = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", " ", clause["title"].lower()).strip()
    return base or clause["number"].lower()


def _inline_word_diff(old_body: str, new_body: str) -> tuple[str, str]:
    old_tokens = old_body.split()
    new_tokens = new_body.split()
    if len(old_tokens) <= 1 and len(new_tokens) <= 1 and (len(old_body) > 12 or len(new_body) > 12):
        old_tokens = list(old_body)
        new_tokens = list(new_body)
        sep = ""
    else:
        sep = " "
    sm = difflib.SequenceMatcher(None, old_tokens, new_tokens)
    left_parts: list[str] = []
    right_parts: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        l_seg = html.escape(sep.join(old_tokens[i1:i2]))
        r_seg = html.escape(sep.join(new_tokens[j1:j2]))
        if tag == "equal":
            left_parts.append(l_seg)
            right_parts.append(r_seg)
        elif tag == "delete":
            left_parts.append(f'<del class="diff-del">{l_seg}</del>')
        elif tag == "insert":
            right_parts.append(f'<ins class="diff-add">{r_seg}</ins>')
        elif tag == "replace":
            left_parts.append(f'<del class="diff-del">{l_seg}</del>')
            right_parts.append(f'<ins class="diff-add">{r_seg}</ins>')
    return sep.join(left_parts), sep.join(right_parts)


def render_clause_diff_html(
    old_text: str,
    new_text: str,
    title: str = "Contract Clause Comparison",
) -> dict[str, Any]:
    """Compare two contract versions and render zero-CDN side-by-side clause diff HTML."""
    old_clauses = parse_clause_tree(old_text)["clauses"]
    new_clauses = parse_clause_tree(new_text)["clauses"]

    old_map = {_norm_clause_key(c): c for c in old_clauses}
    new_map = {_norm_clause_key(c): c for c in new_clauses}

    ordered_keys: list[str] = []
    for c in old_clauses:
        k = _norm_clause_key(c)
        if k not in ordered_keys:
            ordered_keys.append(k)
    for c in new_clauses:
        k = _norm_clause_key(c)
        if k not in ordered_keys:
            ordered_keys.append(k)

    summary = {"added": 0, "removed": 0, "modified": 0, "unchanged": 0}
    rows_html: list[str] = []
    changes: list[dict[str, str]] = []

    for key in ordered_keys:
        oc = old_map.get(key)
        nc = new_map.get(key)
        if oc and not nc:
            status = "removed"
            left_html = html.escape(oc["body"])
            right_html = '<span class="muted">— Removed —</span>'
            label = f"{oc['number']} {oc['title']}".strip()
        elif nc and not oc:
            status = "added"
            left_html = '<span class="muted">— Added —</span>'
            right_html = html.escape(nc["body"])
            label = f"{nc['number']} {nc['title']}".strip()
        elif oc and nc and oc["body"].strip() == nc["body"].strip():
            status = "unchanged"
            left_html = html.escape(oc["body"])
            right_html = html.escape(nc["body"])
            label = f"{nc['number']} {nc['title']}".strip()
        else:
            status = "modified"
            left_html, right_html = _inline_word_diff(oc["body"] if oc else "", nc["body"] if nc else "")
            label = f"{nc['number']} {nc['title']}".strip() if nc else key

        summary[status] += 1
        changes.append({"clause": label, "status": status})
        rows_html.append(
            f'<tr class="row-{status}">'
            f'<td class="col-clause">{html.escape(label)}<div><span class="badge {status}">{status.upper()}</span></div></td>'
            f'<td class="col-body">{left_html}</td>'
            f'<td class="col-body">{right_html}</td>'
            "</tr>"
        )

    safe_title = html.escape(title)
    css = """
    * { box-sizing: border-box; }
    body { font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; margin: 0; padding: 24px; background: #f8fafc; color: #0f172a; }
    h1 { margin: 0 0 8px 0; font-size: 1.5rem; }
    .stats { display: flex; gap: 12px; margin-bottom: 16px; font-size: 0.9rem; }
    .stat { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.9rem; }
    th, td { border: 1px solid #cbd5e1; padding: 10px 12px; vertical-align: top; text-align: left; }
    th { background: #163a5f; color: #ffffff; }
    .col-clause { width: 22%; font-weight: 600; }
    .col-body { width: 39%; line-height: 1.55; white-space: pre-wrap; }
    .badge { display: inline-block; margin-top: 4px; padding: 2px 6px; border-radius: 3px; font-size: 0.72rem; color: #ffffff; }
    .badge.added { background: #15803d; }
    .badge.removed { background: #b91c1c; }
    .badge.modified { background: #b45309; }
    .badge.unchanged { background: #64748b; }
    del.diff-del { background: #fee2e2; color: #991b1b; text-decoration: line-through; padding: 0 2px; }
    ins.diff-add { background: #dcfce7; color: #166534; text-decoration: none; padding: 0 2px; }
    .muted { color: #64748b; font-style: italic; }
    .row-added { background: #f0fdf4; }
    .row-removed { background: #fef2f2; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><h1>{safe_title}</h1>"
        f'<div class="stats">'
        f'<div class="stat">Added: <strong>{summary["added"]}</strong></div>'
        f'<div class="stat">Removed: <strong>{summary["removed"]}</strong></div>'
        f'<div class="stat">Modified: <strong>{summary["modified"]}</strong></div>'
        f'<div class="stat">Unchanged: <strong>{summary["unchanged"]}</strong></div>'
        f"</div>"
        "<table><thead><tr><th>Clause</th><th>Baseline</th><th>Revised</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></body></html>"
    )
    return {
        "summary": summary,
        "change_count": summary["added"] + summary["removed"] + summary["modified"],
        "changes": changes,
        "html_bytes": len(doc.encode("utf-8")),
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_clause_tree":
        return parse_clause_tree(text=args.get("text", ""))
    if name == "check_clause_checklist":
        return check_clause_checklist(
            text=args.get("text", ""),
            profile=args.get("profile", "saas"),
            custom_checklist=args.get("custom_checklist"),
        )
    if name == "extract_obligations_deadlines":
        return extract_obligations_deadlines(text=args.get("text", ""))
    if name == "render_clause_diff_html":
        return render_clause_diff_html(
            old_text=args.get("old_text", ""),
            new_text=args.get("new_text", ""),
            title=args.get("title", "Contract Clause Comparison"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Contract Clause Map & Diff Checklist CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
