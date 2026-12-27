"""Tender & Bid Document Typesetter (标书精排与合规校验器).

Pure Python 3.12 standard-library plugin providing:
- RFP/bid compliance matrix verification with mandatory/scored risk analysis
- Cross-section consistency auditing for amounts, dates, durations, and warranty terms
- Hierarchical clause numbering (numeric, chinese, legal) and TOC generation
- Zero-CDN, print-ready self-contained HTML bid document rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-bid-doc-typesetter"

_VALID_STATUSES = {"comply", "partial", "deviate", "missing"}
_CHINESE_DIGITS = "零一二三四五六七八九"

_THEMES: dict[str, dict[str, str]] = {
    "corporate": {
        "primary": "#163a5f",
        "accent": "#2b6cb0",
        "bg": "#ffffff",
        "surface": "#f4f7fb",
        "text": "#1a202c",
        "muted": "#4a5568",
        "border": "#cbd5e0",
        "ok": "#1e6f50",
        "warn": "#9c5700",
        "bad": "#9b1c1c",
    },
    "classic": {
        "primary": "#2d3748",
        "accent": "#744210",
        "bg": "#fffdf9",
        "surface": "#f7f3eb",
        "text": "#1f2937",
        "muted": "#5a5f66",
        "border": "#d6cfc2",
        "ok": "#22543d",
        "warn": "#975a16",
        "bad": "#822727",
    },
    "slate": {
        "primary": "#0f172a",
        "accent": "#0f766e",
        "bg": "#ffffff",
        "surface": "#f1f5f9",
        "text": "#0f172a",
        "muted": "#475569",
        "border": "#cbd5e1",
        "ok": "#0f766e",
        "warn": "#b45309",
        "bad": "#b91c1c",
    },
}

_AMOUNT_LABELS = (
    ("total_price", r"(?:总价|总报价|报价总额|投标总价|total\s+price|contract\s+value)"),
    ("bid_bond", r"(?:投标保证金|保证金|bid\s+bond|earnest\s+money)"),
    ("unit_price", r"(?:单价|unit\s+price)"),
)

_DURATION_LABELS = (
    ("delivery_period", r"(?:交货期|工期|交付周期|实施周期|delivery\s+period|lead\s+time)"),
    ("warranty_period", r"(?:质保期|保修期|维护期|warranty\s+period|warranty)"),
    ("bid_validity", r"(?:投标有效期|报价有效期|bid\s+validity|validity\s+period)"),
)

_DATE_LABELS = (
    ("submission_date", r"(?:投标日期|递交日期|提交日期|submission\s+date)"),
    ("deadline_date", r"(?:截止日期|开标日期|deadline|closing\s+date)"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_compliance_matrix",
        "description": "Verify bidder responses against RFP mandatory and scored requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requirements": {
                    "type": "array",
                    "description": "List of requirement dicts with id, title, mandatory, weight, category.",
                    "items": {"type": "object"},
                },
                "responses": {
                    "type": "array",
                    "description": "List of response dicts with req_id, status, section, note.",
                    "items": {"type": "object"},
                },
            },
            "required": ["requirements", "responses"],
        },
    },
    {
        "name": "audit_cross_section_consistency",
        "description": "Audit currency amounts, dates, durations, and warranty terms across sections.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sections": {
                    "type": "array",
                    "description": "List of section dicts with id/title/content.",
                    "items": {"type": "object"},
                },
            },
            "required": ["sections"],
        },
    },
    {
        "name": "number_clauses",
        "description": "Apply hierarchical clause numbering and generate a table of contents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sections": {
                    "type": "array",
                    "description": "Structured section list with level, title, content.",
                    "items": {"type": "object"},
                },
                "markdown": {
                    "type": "string",
                    "description": "Alternative Markdown input with #..#### headings.",
                },
                "style": {
                    "type": "string",
                    "enum": ["numeric", "chinese", "legal"],
                    "default": "numeric",
                },
            },
        },
    },
    {
        "name": "render_print_html",
        "description": "Render a zero-CDN, print-ready HTML bid document with cover page and TOC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metadata": {
                    "type": "object",
                    "description": "Cover metadata: title, subtitle, tender_code, bidder, submission_date.",
                },
                "sections": {
                    "type": "array",
                    "description": "List of section dicts (level, title, content).",
                    "items": {"type": "object"},
                },
                "style": {
                    "type": "string",
                    "enum": ["numeric", "chinese", "legal"],
                    "default": "numeric",
                },
                "theme": {
                    "type": "string",
                    "enum": ["corporate", "classic", "slate"],
                    "default": "corporate",
                },
                "compliance_matrix": {
                    "type": "object",
                    "description": "Optional output from check_compliance_matrix to embed.",
                },
            },
            "required": ["metadata", "sections"],
        },
    },
]


def _int_to_chinese(num: int) -> str:
    if num <= 0:
        return str(num)
    if num < 10:
        return _CHINESE_DIGITS[num]
    if num == 10:
        return "十"
    if num < 20:
        return "十" + _CHINESE_DIGITS[num % 10]
    if num < 100:
        tens, ones = divmod(num, 10)
        return _CHINESE_DIGITS[tens] + "十" + (_CHINESE_DIGITS[ones] if ones else "")
    return str(num)


def _int_to_alpha(num: int) -> str:
    if num <= 0:
        return "a"
    chars: list[str] = []
    cur = num
    while cur > 0:
        cur -= 1
        chars.append(chr(ord("a") + (cur % 26)))
        cur //= 26
    return "".join(reversed(chars))


def _slugify(text: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip().lower()).strip("-")
    return cleaned or fallback


def _normalize_status(raw: str | None) -> str:
    if not raw:
        return "missing"
    val = str(raw).strip().lower()
    aliases = {
        "yes": "comply",
        "compliant": "comply",
        "full": "comply",
        "met": "comply",
        "完全响应": "comply",
        "满足": "comply",
        "响应": "comply",
        "partially": "partial",
        "部分响应": "partial",
        "部分满足": "partial",
        "deviation": "deviate",
        "non_compliant": "deviate",
        "no": "deviate",
        "偏离": "deviate",
        "不满足": "deviate",
        "none": "missing",
        "未响应": "missing",
        "缺失": "missing",
    }
    normalized = aliases.get(val, val)
    return normalized if normalized in _VALID_STATUSES else "missing"


def check_compliance_matrix(
    requirements: list[dict[str, Any]],
    responses: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify bidder responses against RFP mandatory and scored requirements."""
    if not isinstance(requirements, list) or not isinstance(responses, list):
        raise ValueError("requirements and responses must be lists")

    resp_map: dict[str, dict[str, Any]] = {}
    duplicate_responses: list[str] = []
    for item in responses:
        req_id = str(item.get("req_id", "")).strip()
        if not req_id:
            continue
        if req_id in resp_map:
            duplicate_responses.append(req_id)
        resp_map[req_id] = item

    req_ids = {str(r.get("id", "")).strip() for r in requirements if str(r.get("id", "")).strip()}
    orphan_responses = sorted(rid for rid in resp_map if rid not in req_ids)

    rows: list[dict[str, Any]] = []
    total_weight = 0.0
    earned_weight = 0.0
    mandatory_total = 0
    mandatory_passed = 0
    mandatory_issues: list[str] = []
    counts = {"comply": 0, "partial": 0, "deviate": 0, "missing": 0}

    for idx, req in enumerate(requirements, start=1):
        req_id = str(req.get("id") or f"REQ-{idx}").strip()
        title = str(req.get("title", "")).strip() or req_id
        mandatory = bool(req.get("mandatory", False))
        weight = float(req.get("weight", 0.0) or 0.0)
        if weight < 0:
            raise ValueError(f"Negative weight not allowed for {req_id}")
        category = str(req.get("category", "general")).strip()

        resp = resp_map.get(req_id)
        status = _normalize_status(resp.get("status") if resp else None)
        section = str(resp.get("section", "")).strip() if resp else ""
        note = str(resp.get("note", "")).strip() if resp else ""

        counts[status] += 1
        total_weight += weight
        if status == "comply":
            earned_weight += weight
        elif status == "partial":
            earned_weight += weight * 0.5

        if mandatory:
            mandatory_total += 1
            if status == "comply":
                mandatory_passed += 1
            else:
                mandatory_issues.append(f"{req_id} ({status})")

        rows.append(
            {
                "req_id": req_id,
                "title": title,
                "category": category,
                "mandatory": mandatory,
                "weight": weight,
                "status": status,
                "section": section,
                "note": note,
            }
        )

    total = len(requirements)
    coverage_pct = round((counts["comply"] + 0.5 * counts["partial"]) / total * 100.0, 2) if total else 0.0
    score_pct = round(earned_weight / total_weight * 100.0, 2) if total_weight > 0 else coverage_pct

    if mandatory_issues:
        risk_level = "high"
    elif counts["deviate"] > 0 or counts["missing"] > 0:
        risk_level = "medium"
    elif counts["partial"] > 0:
        risk_level = "low"
    else:
        risk_level = "none"

    return {
        "summary": {
            "total_requirements": total,
            "counts": counts,
            "coverage_pct": coverage_pct,
            "score_pct": score_pct,
            "earned_weight": round(earned_weight, 2),
            "total_weight": round(total_weight, 2),
            "mandatory_total": mandatory_total,
            "mandatory_passed": mandatory_passed,
            "mandatory_compliant": not mandatory_issues,
            "risk_level": risk_level,
        },
        "mandatory_issues": mandatory_issues,
        "orphan_responses": orphan_responses,
        "duplicate_responses": sorted(set(duplicate_responses)),
        "matrix": rows,
    }


def _parse_amount(num_str: str, multiplier_str: str, currency_hint: str) -> tuple[float, str]:
    clean_num = num_str.replace(",", "").replace(" ", "")
    value = float(clean_num)
    mult = multiplier_str.strip().lower()
    if mult in ("亿", "hundred million"):
        value *= 1e8
    elif mult in ("万",):
        value *= 1e4
    elif mult in ("k", "千"):
        value *= 1e3
    elif mult in ("m", "million", "百万"):
        value *= 1e6

    hint = currency_hint.strip().upper()
    if hint in ("$", "USD", "美元"):
        currency = "USD"
    elif hint in ("€", "EUR", "欧元"):
        currency = "EUR"
    else:
        currency = "CNY"
    return round(value, 2), currency


def _normalize_date(text: str) -> str | None:
    m_iso = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
    if m_iso:
        return f"{int(m_iso.group(1)):04d}-{int(m_iso.group(2)):02d}-{int(m_iso.group(3)):02d}"
    m_zh = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", text)
    if m_zh:
        return f"{int(m_zh.group(1)):04d}-{int(m_zh.group(2)):02d}-{int(m_zh.group(3)):02d}"
    return None


def _normalize_duration_days(amount: float, unit: str) -> tuple[float, str]:
    u = unit.strip().lower()
    if u in ("年", "year", "years", "yr", "yrs"):
        return round(amount * 365.0, 1), f"{amount:g}y ({round(amount * 365):d}d)"
    if u in ("个月", "月", "month", "months", "mo"):
        return round(amount * 30.0, 1), f"{amount:g}m ({round(amount * 30):d}d)"
    if u in ("周", "week", "weeks"):
        return round(amount * 7.0, 1), f"{amount:g}w ({round(amount * 7):d}d)"
    return round(amount, 1), f"{amount:g}d"


def audit_cross_section_consistency(sections: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract and compare amounts, dates, and durations across bid document sections."""
    if not isinstance(sections, list):
        raise ValueError("sections must be a list")

    observations: dict[str, list[dict[str, Any]]] = defaultdict(list)

    amt_pattern = r"(CNY|RMB|USD|EUR|¥|￥|\$|€)?\s*([\d,]+(?:\.\d+)?)\s*(亿|万|千|百万|million|k|m)?\s*(元|人民币|美元|欧元|CNY|RMB|USD|EUR)?"
    dur_pattern = r"(\d+(?:\.\d+)?)\s*(个?工作日|自然日|天|日|周|个月|月|年|days?|weeks?|months?|years?|yr|yrs|mo)"

    for idx, sec in enumerate(sections, start=1):
        sec_id = str(sec.get("id") or f"S{idx}").strip()
        sec_title = str(sec.get("title", sec_id)).strip()
        content = str(sec.get("content", ""))
        lines = re.split(r"[\n。；;]+", content)

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue

            for key, label_pat in _AMOUNT_LABELS:
                m_lbl = re.search(label_pat, line, re.IGNORECASE)
                if not m_lbl:
                    continue
                tail = line[m_lbl.end() : m_lbl.end() + 48]
                m_amt = re.search(amt_pattern, tail, re.IGNORECASE)
                if m_amt and m_amt.group(2):
                    currency_hint = m_amt.group(1) or m_amt.group(4) or "CNY"
                    norm_val, currency = _parse_amount(m_amt.group(2), m_amt.group(3) or "", currency_hint)
                    observations[key].append(
                        {
                            "section_id": sec_id,
                            "section_title": sec_title,
                            "raw": m_amt.group(0).strip(),
                            "normalized": f"{currency} {norm_val:.2f}",
                            "kind": "amount",
                        }
                    )

            for key, label_pat in _DURATION_LABELS:
                m_lbl = re.search(label_pat, line, re.IGNORECASE)
                if not m_lbl:
                    continue
                tail = line[m_lbl.end() : m_lbl.end() + 40]
                m_dur = re.search(dur_pattern, tail, re.IGNORECASE)
                if m_dur:
                    days, display = _normalize_duration_days(float(m_dur.group(1)), m_dur.group(2))
                    observations[key].append(
                        {
                            "section_id": sec_id,
                            "section_title": sec_title,
                            "raw": m_dur.group(0).strip(),
                            "normalized": f"{days:.1f}d",
                            "display": display,
                            "kind": "duration",
                        }
                    )

            for key, label_pat in _DATE_LABELS:
                m_lbl = re.search(label_pat, line, re.IGNORECASE)
                if not m_lbl:
                    continue
                tail = line[m_lbl.end() : m_lbl.end() + 32]
                norm_date = _normalize_date(tail)
                if norm_date:
                    observations[key].append(
                        {
                            "section_id": sec_id,
                            "section_title": sec_title,
                            "raw": tail.strip()[:20],
                            "normalized": norm_date,
                            "kind": "date",
                        }
                    )

    conflicts: list[dict[str, Any]] = []
    consistent_fields: list[str] = []
    for field, entries in sorted(observations.items()):
        distinct = sorted({e["normalized"] for e in entries})
        if len(distinct) > 1:
            conflicts.append(
                {
                    "field": field,
                    "distinct_values": distinct,
                    "occurrences": entries,
                    "severity": "error" if field in ("total_price", "bid_bond", "deadline_date") else "warning",
                }
            )
        else:
            consistent_fields.append(field)

    return {
        "consistent": len(conflicts) == 0,
        "conflict_count": len(conflicts),
        "checked_fields": sorted(observations.keys()),
        "consistent_fields": consistent_fields,
        "conflicts": conflicts,
        "observations": dict(observations),
    }


def _parse_markdown_sections(markdown: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    body_lines: list[str] = []

    def _flush() -> None:
        nonlocal current, body_lines
        if current is not None:
            current["content"] = "\n".join(body_lines).strip()
            sections.append(current)
            body_lines = []

    for line in markdown.splitlines():
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            _flush()
            current = {"level": len(m.group(1)), "title": m.group(2).strip(), "content": ""}
        elif current is not None:
            body_lines.append(line)
        elif line.strip():
            current = {"level": 1, "title": "Overview", "content": ""}
            body_lines.append(line)
    _flush()
    return sections


def _format_clause_number(counters: list[int], level: int, style: str) -> str:
    active = counters[:level]
    if style == "chinese":
        if level == 1:
            return f"第{_int_to_chinese(active[0])}章"
        if level == 2:
            return f"{active[0]}.{active[1]}"
        if level == 3:
            return f"（{_int_to_chinese(active[2])}）"
        return f"{active[3]}）"
    if style == "legal":
        if level == 1:
            return f"Article {active[0]}"
        if level == 2:
            return f"{active[0]}.{active[1]}"
        if level == 3:
            return f"{active[0]}.{active[1]}.{_int_to_alpha(active[2])}"
        return f"{active[0]}.{active[1]}.{_int_to_alpha(active[2])}.{active[3]}"
    return ".".join(str(n) for n in active)


def number_clauses(
    sections: list[dict[str, Any]] | None = None,
    markdown: str | None = None,
    style: str = "numeric",
) -> dict[str, Any]:
    """Apply hierarchical clause numbering and build an anchored table of contents."""
    if style not in ("numeric", "chinese", "legal"):
        raise ValueError(f"Unsupported numbering style: {style}")

    raw_sections = sections if sections is not None else (_parse_markdown_sections(markdown or ""))
    if not isinstance(raw_sections, list):
        raise ValueError("sections must be a list")

    counters = [0, 0, 0, 0, 0, 0]
    numbered: list[dict[str, Any]] = []
    toc: list[dict[str, Any]] = []
    used_anchors: set[str] = set()

    for idx, sec in enumerate(raw_sections, start=1):
        level = int(sec.get("level", 1))
        if level < 1:
            level = 1
        elif level > 6:
            level = 6

        counters[level - 1] += 1
        for deeper in range(level, 6):
            counters[deeper] = 0

        title = str(sec.get("title", "")).strip() or f"Section {idx}"
        content = str(sec.get("content", ""))
        clause_no = _format_clause_number(counters, level, style)
        anchor_base = _slugify(f"{clause_no}-{title}", f"sec-{idx}")
        anchor = anchor_base
        suffix = 2
        while anchor in used_anchors:
            anchor = f"{anchor_base}-{suffix}"
            suffix += 1
        used_anchors.add(anchor)

        heading_text = f"{clause_no} {title}"
        numbered.append(
            {
                "index": idx,
                "level": level,
                "clause_number": clause_no,
                "title": title,
                "heading": heading_text,
                "anchor": anchor,
                "content": content,
            }
        )
        toc.append(
            {
                "level": level,
                "clause_number": clause_no,
                "title": title,
                "anchor": anchor,
                "href": f"#{anchor}",
            }
        )

    return {
        "style": style,
        "section_count": len(numbered),
        "toc": toc,
        "sections": numbered,
    }


def _render_body_blocks(content: str) -> str:
    if not content.strip():
        return ""
    blocks: list[str] = []
    list_items: list[str] = []

    def _flush_list() -> None:
        nonlocal list_items
        if list_items:
            joined = "".join(f"<li>{html.escape(item)}</li>" for item in list_items)
            blocks.append(f"<ul>{joined}</ul>")
            list_items = []

    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            _flush_list()
            continue
        if stripped.startswith(("- ", "* ", "• ")):
            list_items.append(stripped[2:].strip())
        else:
            _flush_list()
            blocks.append(f"<p>{html.escape(stripped)}</p>")
    _flush_list()
    return "\n".join(blocks)


def render_print_html(
    metadata: dict[str, Any],
    sections: list[dict[str, Any]],
    style: str = "numeric",
    theme: str = "corporate",
    compliance_matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a zero-CDN, print-ready HTML bid document with cover page and TOC."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    palette = _THEMES[theme]

    numbered = number_clauses(sections=sections, style=style)
    title = str(metadata.get("title", "Bid Response Document")).strip()
    subtitle = str(metadata.get("subtitle", "")).strip()
    tender_code = str(metadata.get("tender_code", "N/A")).strip()
    bidder = str(metadata.get("bidder", "N/A")).strip()
    submission_date = str(metadata.get("submission_date", "")).strip()

    toc_html = "\n".join(
        f'<li class="toc-l{item["level"]}"><a href="{html.escape(item["href"])}">'
        f'<span class="toc-num">{html.escape(item["clause_number"])}</span> '
        f'{html.escape(item["title"])}</a></li>'
        for item in numbered["toc"]
    )

    body_parts: list[str] = []
    for sec in numbered["sections"]:
        tag = f"h{min(sec['level'] + 1, 6)}"
        body_parts.append(
            f'<section class="bid-section level-{sec["level"]}" id="{html.escape(sec["anchor"])}">'
            f'<{tag}><span class="clause-num">{html.escape(sec["clause_number"])}</span> '
            f'{html.escape(sec["title"])}</{tag}>'
            f'{_render_body_blocks(sec["content"])}'
            f"</section>"
        )

    matrix_html = ""
    if compliance_matrix and isinstance(compliance_matrix.get("matrix"), list):
        summary = compliance_matrix.get("summary", {})
        rows_html = []
        for row in compliance_matrix["matrix"]:
            status = str(row.get("status", "missing"))
            badge_cls = "ok" if status == "comply" else ("warn" if status == "partial" else "bad")
            mandatory_txt = "Yes" if row.get("mandatory") else "No"
            rows_html.append(
                "<tr>"
                f"<td>{html.escape(str(row.get('req_id', '')))}</td>"
                f"<td>{html.escape(str(row.get('title', '')))}</td>"
                f"<td>{mandatory_txt}</td>"
                f'<td><span class="badge {badge_cls}">{html.escape(status.upper())}</span></td>'
                f"<td>{html.escape(str(row.get('section', '')))}</td>"
                f"<td>{html.escape(str(row.get('note', '')))}</td>"
                "</tr>"
            )
        matrix_html = (
            '<section class="bid-section page-break" id="compliance-matrix">'
            "<h2>Compliance Matrix / 响应合规矩阵</h2>"
            f'<p class="meta-note">Coverage: {html.escape(str(summary.get("coverage_pct", 0)))}% | '
            f'Score: {html.escape(str(summary.get("score_pct", 0)))}% | '
            f'Risk: {html.escape(str(summary.get("risk_level", "unknown"))).upper()}</p>'
            '<table class="matrix-table"><thead><tr>'
            "<th>ID</th><th>Requirement</th><th>Mandatory</th><th>Status</th><th>Section</th><th>Note</th>"
            "</tr></thead><tbody>"
            + "".join(rows_html)
            + "</tbody></table></section>"
        )

    css = f"""
    :root {{
      --primary: {palette['primary']};
      --accent: {palette['accent']};
      --bg: {palette['bg']};
      --surface: {palette['surface']};
      --text: {palette['text']};
      --muted: {palette['muted']};
      --border: {palette['border']};
      --ok: {palette['ok']};
      --warn: {palette['warn']};
      --bad: {palette['bad']};
    }}
    @page {{ size: A4; margin: 18mm 16mm; }}
    * {{ box-sizing: border-box; }}
    body {{ font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; color: var(--text); background: var(--bg); margin: 0; line-height: 1.65; }}
    .cover {{ min-height: 82vh; display: flex; flex-direction: column; justify-content: center; padding: 3rem; border-top: 8px solid var(--primary); background: var(--surface); page-break-after: always; }}
    .cover h1 {{ color: var(--primary); font-size: 2.2rem; margin: 0 0 0.5rem 0; }}
    .cover .subtitle {{ color: var(--muted); font-size: 1.15rem; margin-bottom: 2rem; }}
    .cover dl {{ display: grid; grid-template-columns: 160px 1fr; gap: 0.45rem 1rem; border-top: 1px solid var(--border); padding-top: 1.2rem; }}
    .cover dt {{ font-weight: 600; color: var(--primary); }}
    .content {{ max-width: 900px; margin: 0 auto; padding: 2rem; }}
    .toc {{ background: var(--surface); border: 1px solid var(--border); padding: 1.25rem 1.5rem; margin-bottom: 2rem; page-break-after: always; }}
    .toc h2 {{ margin-top: 0; color: var(--primary); }}
    .toc ul {{ list-style: none; padding-left: 0; margin: 0; }}
    .toc li {{ margin: 0.25rem 0; }}
    .toc li.toc-l2 {{ padding-left: 1.25rem; }}
    .toc li.toc-l3 {{ padding-left: 2.5rem; font-size: 0.95em; }}
    .toc li.toc-l4 {{ padding-left: 3.5rem; font-size: 0.9em; }}
    .toc a {{ color: var(--text); text-decoration: none; }}
    .toc-num {{ color: var(--accent); font-weight: 600; }}
    .bid-section {{ margin-bottom: 1.4rem; page-break-inside: avoid; }}
    .bid-section h2, .bid-section h3, .bid-section h4 {{ color: var(--primary); border-bottom: 1px solid var(--border); padding-bottom: 0.25rem; }}
    .clause-num {{ color: var(--accent); margin-right: 0.35rem; }}
    .matrix-table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; margin-top: 0.75rem; }}
    .matrix-table th, .matrix-table td {{ border: 1px solid var(--border); padding: 0.45rem 0.6rem; text-align: left; vertical-align: top; }}
    .matrix-table th {{ background: var(--primary); color: #ffffff; }}
    .badge {{ display: inline-block; padding: 0.1rem 0.45rem; border-radius: 3px; font-size: 0.78rem; font-weight: 600; color: #ffffff; }}
    .badge.ok {{ background: var(--ok); }}
    .badge.warn {{ background: var(--warn); }}
    .badge.bad {{ background: var(--bad); }}
    .meta-note {{ color: var(--muted); font-size: 0.9rem; }}
    .page-break {{ page-break-before: always; }}
    @media print {{ body {{ background: #ffffff; }} .content {{ padding: 0; max-width: none; }} }}
    """

    doc_html = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(title)}</title>"
        f"<style>{css}</style></head><body>"
        '<div class="content">'
        '<header class="cover">'
        f"<h1>{html.escape(title)}</h1>"
        f'<div class="subtitle">{html.escape(subtitle)}</div>'
        "<dl>"
        f"<dt>Tender Code</dt><dd>{html.escape(tender_code)}</dd>"
        f"<dt>Bidder</dt><dd>{html.escape(bidder)}</dd>"
        f"<dt>Submission Date</dt><dd>{html.escape(submission_date or 'TBD')}</dd>"
        f"<dt>Numbering Style</dt><dd>{html.escape(style)}</dd>"
        "</dl></header>"
        f'<nav class="toc"><h2>Table of Contents / 目录</h2><ul>{toc_html}</ul></nav>'
        + "\n".join(body_parts)
        + matrix_html
        + "</div></body></html>"
    )

    return {
        "title": title,
        "theme": theme,
        "style": style,
        "section_count": numbered["section_count"],
        "html_bytes": len(doc_html.encode("utf-8")),
        "html": doc_html,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "check_compliance_matrix":
        return check_compliance_matrix(
            requirements=args.get("requirements", []),
            responses=args.get("responses", []),
        )
    if name == "audit_cross_section_consistency":
        return audit_cross_section_consistency(sections=args.get("sections", []))
    if name == "number_clauses":
        return number_clauses(
            sections=args.get("sections"),
            markdown=args.get("markdown"),
            style=args.get("style", "numeric"),
        )
    if name == "render_print_html":
        return render_print_html(
            metadata=args.get("metadata", {}),
            sections=args.get("sections", []),
            style=args.get("style", "numeric"),
            theme=args.get("theme", "corporate"),
            compliance_matrix=args.get("compliance_matrix"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Tender & Bid Document Typesetter CLI")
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
