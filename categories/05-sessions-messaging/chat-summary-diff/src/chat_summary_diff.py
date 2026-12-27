"""Chat Summary Diff: rolling-summary vs transcript auditor for dropped facts, drift, and polarity flips."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chat-summary-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_salient_facts",
        "description": "Extract decisions, numeric metrics, dates, and polarity statements from EN/ZH text.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Transcript or summary text."}},
            "required": ["text"],
        },
    },
    {
        "name": "audit_summary_coverage",
        "description": "Compare a summary against its source transcript to identify retained and dropped facts.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Full source transcript text."},
                "summary": {"type": "string", "description": "Generated or rolling summary text."},
            },
            "required": ["transcript", "summary"],
        },
    },
    {
        "name": "detect_summary_drift",
        "description": "Detect numerical drift, ungrounded numbers, and polarity flips between source and summary.",
        "parameters": {
            "type": "object",
            "properties": {
                "source_text": {"type": "string", "description": "Source transcript or earlier summary."},
                "summary_text": {"type": "string", "description": "Newer summary to audit."},
            },
            "required": ["source_text", "summary_text"],
        },
    },
    {
        "name": "score_compression_quality",
        "description": "Score compression ratio against target bounds alongside fact retention and factual fidelity.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Source transcript text."},
                "summary": {"type": "string", "description": "Summary text."},
                "target_min_ratio": {"type": "number", "description": "Lower ideal compression ratio (default 0.12)."},
                "target_max_ratio": {"type": "number", "description": "Upper ideal compression ratio (default 0.45)."},
            },
            "required": ["transcript", "summary"],
        },
    },
    {
        "name": "render_summary_audit_report",
        "description": "Audit one or more rolling summary iterations against a transcript and render Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Full source transcript."},
                "summaries": {"type": "array", "description": "List of rolling summary strings in chronological order."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["transcript", "summaries"],
        },
    },
]

_DECISION_RE = re.compile(r"(?:\b(?:decided|decision|agreed|approved|confirmed|adopted|chosen|will\s+ship|resolved|set\s+to)\b|决定|决策|同意|确认|通过|采用|定为|已敲定)", re.IGNORECASE)
_DATE_RE = re.compile(r"(?:\b20\d{2}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b(?:by\s+)?(?:monday|tuesday|wednesday|thursday|friday|tomorrow|eod|eow)\b|明天|下周[一二三四五六日天]?|周[一二三四五六日天]|月底)", re.IGNORECASE)
_NUM_UNIT_RE = re.compile(r"(?<![A-Za-z0-9-])(\d+(?:\.\d+)?)\s*(ms|s|sec|seconds|m|min|minutes|h|hr|hours|d|days|kb|mb|gb|%|usd|k|m)?\b", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]")
_POS_RE = re.compile(r"(?:\b(?:allow|enable|keep|adopt|approve|include|ship|supported|pass|yes)\b|允许|启用|保留|采用|批准|支持|通过)", re.IGNORECASE)
_NEG_RE = re.compile(r"(?:\b(?:forbid|disable|drop|reject|exclude|remove|block|cancel|defer|no\s+longer|not\s+allow)\b|禁止|禁用|放弃|拒绝|移除|阻塞|取消|推迟|不允许)", re.IGNORECASE)
_STOP = {"the", "and", "for", "with", "that", "this", "from", "was", "are", "were", "will", "have", "has", "been", "into", "set", "decided", "decision", "agreed"}


def _keywords(text: str) -> set[str]:
    lowered = text.lower()
    out: set[str] = set()
    cjk: list[str] = []
    for tok in _TOKEN_RE.findall(lowered):
        if len(tok) == 1 and "\u4e00" <= tok <= "\u9fff":
            cjk.append(tok)
            continue
        if cjk:
            out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
            cjk.clear()
        if len(tok) >= 2 and tok not in _STOP and not tok.isdigit():
            out.add(tok)
    if cjk:
        out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
    return out


def _unit_family(unit: str) -> tuple[str, float]:
    u = unit.lower()
    if u == "ms":
        return "time", 0.001
    if u in {"s", "sec", "seconds"}:
        return "time", 1.0
    if u in {"m", "min", "minutes"}:
        return "time", 60.0
    if u in {"h", "hr", "hours"}:
        return "time", 3600.0
    if u in {"d", "days"}:
        return "time", 86400.0
    if u == "kb":
        return "size", 1.0
    if u == "mb":
        return "size", 1024.0
    if u == "gb":
        return "size", 1048576.0
    if u == "%":
        return "percent", 1.0
    if u == "usd":
        return "currency", 1.0
    return "scalar", 1.0


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _polarity(clause: str) -> str:
    pos = bool(_POS_RE.search(clause))
    neg = bool(_NEG_RE.search(clause))
    if neg and not pos:
        return "negative"
    if pos and not neg:
        return "positive"
    return "neutral"


def extract_salient_facts(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    clauses = [c.strip() for c in re.split(r"[.;。；\n]+", text) if c.strip()]
    decisions: list[dict[str, Any]] = []
    numbers: list[dict[str, Any]] = []
    dates: list[str] = []
    polar_statements: list[dict[str, Any]] = []

    for clause in clauses:
        kw = sorted(_keywords(clause))[:10]
        pol = _polarity(clause)
        if _DECISION_RE.search(clause):
            decisions.append({"text": clause[:140], "keywords": kw, "polarity": pol})
        if pol != "neutral":
            polar_statements.append({"text": clause[:140], "keywords": kw, "polarity": pol})
        for d in _DATE_RE.findall(clause):
            norm_d = d.strip().lower()
            if norm_d not in dates:
                dates.append(norm_d)
        for num_s, unit in _NUM_UNIT_RE.findall(clause):
            if len(num_s) == 4 and num_s.startswith("20") and not unit:
                continue
            fam, mult = _unit_family(unit)
            numbers.append({
                "raw": f"{num_s}{unit}".strip(),
                "value": float(num_s),
                "unit": unit.lower(),
                "unit_family": fam,
                "normalized": round(float(num_s) * mult, 4),
                "context": clause[:100],
                "keywords": kw,
            })

    return {
        "char_count": len(text.strip()),
        "decision_count": len(decisions),
        "number_count": len(numbers),
        "date_count": len(dates),
        "decisions": decisions,
        "numbers": numbers,
        "dates": sorted(set(dates)),
        "polar_statements": polar_statements,
    }


def audit_summary_coverage(transcript: str, summary: str) -> dict[str, Any]:
    if not isinstance(transcript, str) or not isinstance(summary, str):
        raise ValueError("transcript and summary must be strings.")
    if not transcript.strip():
        raise ValueError("transcript must be non-empty.")
    src = extract_salient_facts(transcript)
    summ = extract_salient_facts(summary)
    summ_lower = summary.lower()
    summ_kw = _keywords(summary)

    retained_decisions: list[str] = []
    dropped_decisions: list[str] = []
    for dec in src["decisions"]:
        dkw = set(dec["keywords"])
        overlap = len(dkw & summ_kw) / len(dkw) if dkw else 0.0
        if overlap >= 0.45:
            retained_decisions.append(dec["text"])
        else:
            dropped_decisions.append(dec["text"])

    summ_nums = {(n["unit_family"], n["normalized"]) for n in summ["numbers"]}
    retained_numbers: list[str] = []
    dropped_numbers: list[str] = []
    for n in src["numbers"]:
        key = (n["unit_family"], n["normalized"])
        if key in summ_nums or n["raw"].lower() in summ_lower:
            retained_numbers.append(n["raw"])
        else:
            dropped_numbers.append(n["raw"])

    retained_dates = [d for d in src["dates"] if d in summ_lower]
    dropped_dates = [d for d in src["dates"] if d not in summ_lower]

    total_facts = len(src["decisions"]) + len(src["numbers"]) + len(src["dates"])
    retained_total = len(retained_decisions) + len(retained_numbers) + len(retained_dates)
    retention_score = round((retained_total / total_facts) * 100.0, 1) if total_facts else 100.0
    comp_ratio = round(len(summary.strip()) / max(1, len(transcript.strip())), 4)

    return {
        "compression_ratio": comp_ratio,
        "retention_score": retention_score,
        "total_source_facts": total_facts,
        "retained_fact_count": retained_total,
        "retained_decisions": retained_decisions,
        "dropped_decisions": dropped_decisions,
        "retained_numbers": retained_numbers,
        "dropped_numbers": dropped_numbers,
        "retained_dates": retained_dates,
        "dropped_dates": dropped_dates,
    }


def detect_summary_drift(source_text: str, summary_text: str) -> dict[str, Any]:
    if not isinstance(source_text, str) or not isinstance(summary_text, str):
        raise ValueError("source_text and summary_text must be strings.")
    src = extract_salient_facts(source_text)
    summ = extract_salient_facts(summary_text)

    numeric_drifts: list[dict[str, Any]] = []
    ungrounded_numbers: list[dict[str, Any]] = []
    src_norm_set = {(n["unit_family"], n["normalized"]) for n in src["numbers"]}

    for sn in summ["numbers"]:
        key = (sn["unit_family"], sn["normalized"])
        if key in src_norm_set:
            continue
        skw = set(sn["keywords"])
        matched_drift = None
        for on in src["numbers"]:
            if on["unit_family"] != sn["unit_family"]:
                continue
            ov = _jaccard(skw, set(on["keywords"]))
            if ov >= 0.25:
                matched_drift = {
                    "source_value": on["raw"],
                    "summary_value": sn["raw"],
                    "unit_family": sn["unit_family"],
                    "topic_overlap": round(ov, 3),
                    "context": sn["context"],
                }
                break
        if matched_drift:
            numeric_drifts.append(matched_drift)
        else:
            ungrounded_numbers.append({"value": sn["raw"], "context": sn["context"]})

    polarity_flips: list[dict[str, Any]] = []
    for sp in summ["polar_statements"]:
        skw = set(sp["keywords"])
        for op in src["polar_statements"]:
            if sp["polarity"] == op["polarity"]:
                continue
            ov = _jaccard(skw, set(op["keywords"]))
            if ov >= 0.25:
                polarity_flips.append({
                    "source_polarity": op["polarity"],
                    "summary_polarity": sp["polarity"],
                    "topic_overlap": round(ov, 3),
                    "source_text": op["text"],
                    "summary_text": sp["text"],
                })

    drift_count = len(numeric_drifts) + len(ungrounded_numbers) + len(polarity_flips)
    fidelity = max(0.0, 100.0 - len(numeric_drifts) * 28.0 - len(polarity_flips) * 35.0 - len(ungrounded_numbers) * 18.0)
    return {
        "drift_count": drift_count,
        "fidelity_score": round(fidelity, 1),
        "numeric_drifts": numeric_drifts,
        "ungrounded_numbers": ungrounded_numbers,
        "polarity_flips": polarity_flips,
    }


def score_compression_quality(
    transcript: str,
    summary: str,
    target_min_ratio: float = 0.12,
    target_max_ratio: float = 0.45,
) -> dict[str, Any]:
    cov = audit_summary_coverage(transcript, summary)
    drift = detect_summary_drift(transcript, summary)
    ratio = cov["compression_ratio"]
    if ratio < target_min_ratio:
        brevity_score = max(20.0, 100.0 - ((target_min_ratio - ratio) / max(0.01, target_min_ratio)) * 80.0)
        ratio_status = "too_terse"
    elif ratio > target_max_ratio:
        brevity_score = max(20.0, 100.0 - ((ratio - target_max_ratio) / max(0.05, 1.0 - target_max_ratio)) * 80.0)
        ratio_status = "verbose"
    else:
        brevity_score = 100.0
        ratio_status = "optimal"

    overall = round(cov["retention_score"] * 0.45 + drift["fidelity_score"] * 0.40 + brevity_score * 0.15, 1)
    grade = "A" if overall >= 90 else ("B" if overall >= 80 else ("C" if overall >= 70 else ("D" if overall >= 60 else "F")))
    return {
        "compression_ratio": ratio,
        "ratio_status": ratio_status,
        "retention_score": cov["retention_score"],
        "fidelity_score": drift["fidelity_score"],
        "brevity_score": round(brevity_score, 1),
        "overall_score": overall,
        "grade": grade,
        "dropped_fact_count": len(cov["dropped_decisions"]) + len(cov["dropped_numbers"]) + len(cov["dropped_dates"]),
        "drift_count": drift["drift_count"],
    }


def render_summary_audit_report(
    transcript: str,
    summaries: list[str],
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    if not isinstance(summaries, list) or not summaries:
        raise ValueError("summaries must be a non-empty list of strings.")

    iterations: list[dict[str, Any]] = []
    prev_text = transcript
    for idx, summ in enumerate(summaries, start=1):
        qual = score_compression_quality(transcript, str(summ))
        cov = audit_summary_coverage(transcript, str(summ))
        drift_src = detect_summary_drift(transcript, str(summ))
        drift_prev = detect_summary_drift(prev_text, str(summ)) if idx > 1 else None
        iterations.append({
            "iteration": idx,
            "quality": qual,
            "coverage": cov,
            "drift_vs_transcript": drift_src,
            "drift_vs_prev": drift_prev,
        })
        prev_text = str(summ)

    if fmt == "json":
        return {"format": "json", "report": {"iterations": iterations}}

    lines = ["# Rolling Summary Audit Report", "", "| Iter | Compression | Retention | Fidelity | Overall | Grade | Drifts |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for it in iterations:
        q = it["quality"]
        lines.append(f"| {it['iteration']} | {q['compression_ratio']} ({q['ratio_status']}) | {q['retention_score']} | {q['fidelity_score']} | {q['overall_score']} | {q['grade']} | {q['drift_count']} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": {"iterations": iterations}}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_salient_facts":
            res = extract_salient_facts(params.get("text", ""))
        elif name == "audit_summary_coverage":
            res = audit_summary_coverage(params.get("transcript", ""), params.get("summary", ""))
        elif name == "detect_summary_drift":
            res = detect_summary_drift(params.get("source_text", ""), params.get("summary_text", ""))
        elif name == "score_compression_quality":
            res = score_compression_quality(
                params.get("transcript", ""), params.get("summary", ""),
                float(params.get("target_min_ratio", 0.12)), float(params.get("target_max_ratio", 0.45)),
            )
        elif name == "render_summary_audit_report":
            res = render_summary_audit_report(params.get("transcript", ""), params.get("summaries", []), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chat Summary Diff CLI")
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
