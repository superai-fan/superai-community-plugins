"""FAQ Drift Watch: question-vs-FAQ matching, uncovered intents, confidence drift, and stale term audit."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-faq-drift-watch"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_questions_to_faq",
        "description": "Score live user questions against an FAQ knowledge base and flag uncovered queries.",
        "parameters": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "description": "List of FAQ objects with id, question, answer, optional tags."},
                "questions": {"type": "array", "description": "List of question strings or objects with text."},
                "min_confidence": {"type": "number", "description": "Minimum score to count as covered (default 0.30)."},
            },
            "required": ["faqs", "questions"],
        },
    },
    {
        "name": "find_uncovered_intents",
        "description": "Cluster uncovered questions into recurring intent gaps and suggest new FAQ topics.",
        "parameters": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "description": "FAQ entries."},
                "questions": {"type": "array", "description": "Live user questions."},
                "min_confidence": {"type": "number", "description": "Coverage confidence threshold (default 0.30)."},
                "cluster_threshold": {"type": "number", "description": "Similarity threshold to group gaps (default 0.35)."},
            },
            "required": ["faqs", "questions"],
        },
    },
    {
        "name": "detect_confidence_drift",
        "description": "Compare baseline vs recent question batches against the FAQ to detect declining match confidence.",
        "parameters": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "description": "FAQ entries."},
                "baseline_questions": {"type": "array", "description": "Earlier baseline question batch."},
                "recent_questions": {"type": "array", "description": "Recent question batch."},
                "min_confidence": {"type": "number", "description": "Coverage threshold (default 0.30)."},
            },
            "required": ["faqs", "baseline_questions", "recent_questions"],
        },
    },
    {
        "name": "flag_stale_faq_terms",
        "description": "Flag FAQ articles mentioning deprecated terms or lagging behind live question vocabulary.",
        "parameters": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "description": "FAQ entries."},
                "deprecated_terms": {"type": "array", "description": "Deprecated product/API terms to flag."},
                "term_replacements": {"type": "object", "description": "Optional map of old term -> replacement."},
            },
            "required": ["faqs"],
        },
    },
    {
        "name": "render_drift_report",
        "description": "Render combined Markdown or JSON FAQ drift and refresh recommendation report.",
        "parameters": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "description": "FAQ entries."},
                "baseline_questions": {"type": "array", "description": "Baseline questions."},
                "recent_questions": {"type": "array", "description": "Recent questions."},
                "deprecated_terms": {"type": "array", "description": "Optional deprecated terms."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["faqs", "recent_questions"],
        },
    },
]

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]")
_STOP = {
    "how", "what", "where", "when", "why", "can", "does", "the", "and", "for",
    "with", "that", "this", "you", "your", "our", "from", "use", "get", "are",
    "is", "to", "in", "on", "of", "my", "do", "we", "如何", "怎么", "什么", "请问", "可以", "吗",
}


def _stem(tok: str) -> str:
    if tok.isascii() and tok.isalpha() and len(tok) > 4:
        for suf in ("ing", "ed", "es"):
            if tok.endswith(suf) and len(tok) - len(suf) >= 4:
                return tok[: -len(suf)]
        if tok.endswith("s") and not tok.endswith("ss"):
            return tok[:-1]
    return tok


def _tokens(text: str) -> set[str]:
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
        if len(tok) >= 2 and tok not in _STOP:
            out.add(_stem(tok))
    if cjk:
        out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
    return out


def _sim(q_tok: set[str], faq_tok: set[str]) -> float:
    if not q_tok or not faq_tok:
        return 0.0
    inter = len(q_tok & faq_tok)
    if inter == 0:
        return 0.0
    jac = inter / len(q_tok | faq_tok)
    q_cov = inter / len(q_tok)
    return round(min(1.0, 0.55 * q_cov + 0.45 * jac), 4)


def _q_text(entry: Any) -> str:
    if isinstance(entry, dict):
        return str(entry.get("text") or entry.get("question") or "").strip()
    return str(entry).strip()


def _index_faqs(faqs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(faqs, list) or not faqs:
        raise ValueError("faqs must be a non-empty list of FAQ objects.")
    indexed: list[dict[str, Any]] = []
    for idx, raw in enumerate(faqs, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"faqs[{idx - 1}] must be an object.")
        fid = str(raw.get("id") or f"FAQ-{idx}").strip()
        q = str(raw.get("question") or raw.get("title") or "").strip()
        a = str(raw.get("answer") or raw.get("body") or "").strip()
        tags = " ".join(str(t) for t in (raw.get("tags") or []))
        combined = f"{q} {a} {tags}".strip()
        indexed.append({"id": fid, "question": q, "answer": a, "text": combined, "tokens": _tokens(combined)})
    return indexed


def match_questions_to_faq(
    faqs: list[dict[str, Any]],
    questions: list[Any],
    min_confidence: float = 0.30,
) -> dict[str, Any]:
    if not isinstance(questions, list) or not questions:
        raise ValueError("questions must be a non-empty list.")
    indexed = _index_faqs(faqs)
    matches: list[dict[str, Any]] = []
    covered = 0
    for q_raw in questions:
        qt = _q_text(q_raw)
        q_tok = _tokens(qt)
        best_id, best_score, best_q = None, 0.0, None
        for faq in indexed:
            sc = _sim(q_tok, faq["tokens"])
            if sc > best_score:
                best_score = sc
                best_id = faq["id"]
                best_q = faq["question"]
        is_cov = best_score >= min_confidence
        if is_cov:
            covered += 1
        matches.append({
            "question": qt,
            "best_faq_id": best_id if is_cov else None,
            "best_faq_question": best_q if is_cov else None,
            "confidence": best_score,
            "covered": is_cov,
        })

    n = len(matches)
    avg_conf = round(sum(m["confidence"] for m in matches) / n, 4)
    return {
        "question_count": n,
        "covered_count": covered,
        "uncovered_count": n - covered,
        "coverage_rate": round(covered / n, 4),
        "avg_confidence": avg_conf,
        "matches": matches,
    }


def find_uncovered_intents(
    faqs: list[dict[str, Any]],
    questions: list[Any],
    min_confidence: float = 0.30,
    cluster_threshold: float = 0.35,
) -> dict[str, Any]:
    matched = match_questions_to_faq(faqs, questions, min_confidence=min_confidence)
    gaps = [m["question"] for m in matched["matches"] if not m["covered"]]
    if not gaps:
        return {"gap_count": 0, "cluster_count": 0, "clusters": []}

    gap_toks = [_tokens(g) for g in gaps]
    parent = list(range(len(gaps)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(gaps)):
        for j in range(i + 1, len(gaps)):
            if _sim(gap_toks[i], gap_toks[j]) >= cluster_threshold:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri

    groups: dict[int, list[int]] = {}
    for i in range(len(gaps)):
        groups.setdefault(find(i), []).append(i)

    clusters: list[dict[str, Any]] = []
    for idxs in groups.values():
        term_counts = Counter(t for i in idxs for t in gap_toks[i])
        top_terms = [t for t, _ in term_counts.most_common(4)]
        clusters.append({
            "size": len(idxs),
            "suggested_topic": " ".join(top_terms) if top_terms else "general",
            "top_terms": top_terms,
            "sample_questions": [gaps[i] for i in idxs[:5]],
        })
    clusters.sort(key=lambda c: (-c["size"], c["suggested_topic"]))
    return {"gap_count": len(gaps), "cluster_count": len(clusters), "clusters": clusters}


def detect_confidence_drift(
    faqs: list[dict[str, Any]],
    baseline_questions: list[Any],
    recent_questions: list[Any],
    min_confidence: float = 0.30,
) -> dict[str, Any]:
    base = match_questions_to_faq(faqs, baseline_questions, min_confidence=min_confidence)
    recent = match_questions_to_faq(faqs, recent_questions, min_confidence=min_confidence)
    conf_delta = round(recent["avg_confidence"] - base["avg_confidence"], 4)
    cov_delta = round(recent["coverage_rate"] - base["coverage_rate"], 4)
    if conf_delta <= -0.15 or cov_delta <= -0.20:
        status = "drifting"
    elif conf_delta <= -0.05 or cov_delta <= -0.08:
        status = "watch"
    else:
        status = "stable"
    return {
        "baseline_avg_confidence": base["avg_confidence"],
        "recent_avg_confidence": recent["avg_confidence"],
        "confidence_delta": conf_delta,
        "baseline_coverage_rate": base["coverage_rate"],
        "recent_coverage_rate": recent["coverage_rate"],
        "coverage_delta": cov_delta,
        "drift_status": status,
    }


def flag_stale_faq_terms(
    faqs: list[dict[str, Any]],
    deprecated_terms: list[str] | None = None,
    term_replacements: dict[str, str] | None = None,
) -> dict[str, Any]:
    indexed = _index_faqs(faqs)
    repl = {str(k).strip().lower(): str(v).strip() for k, v in (term_replacements or {}).items() if str(k).strip()}
    terms = sorted({str(t).strip() for t in (deprecated_terms or []) if str(t).strip()} | set(repl.keys()))
    findings: list[dict[str, Any]] = []
    for faq in indexed:
        hits: list[dict[str, str]] = []
        lowered = faq["text"].lower()
        for term in terms:
            if term.lower() in lowered:
                hits.append({"term": term, "replacement": repl.get(term.lower(), "")})
        if hits:
            findings.append({"faq_id": faq["id"], "question": faq["question"], "stale_terms": hits})
    return {"faq_count": len(indexed), "stale_count": len(findings), "findings": findings}


def render_drift_report(
    faqs: list[dict[str, Any]],
    recent_questions: list[Any],
    baseline_questions: list[Any] | None = None,
    deprecated_terms: list[str] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    recent_match = match_questions_to_faq(faqs, recent_questions)
    gaps = find_uncovered_intents(faqs, recent_questions)
    drift = detect_confidence_drift(faqs, baseline_questions, recent_questions) if baseline_questions else None
    stale = flag_stale_faq_terms(faqs, deprecated_terms) if deprecated_terms else None
    payload = {"recent_match": recent_match, "gaps": gaps, "drift": drift, "stale": stale}
    if fmt == "json":
        return {"format": "json", "report": payload}

    lines = [
        "# FAQ Drift Watch Report",
        "",
        f"- **Recent Coverage**: {recent_match['covered_count']}/{recent_match['question_count']} ({round(recent_match['coverage_rate'] * 100, 1)}%)",
        f"- **Recent Avg Confidence**: {recent_match['avg_confidence']}",
        f"- **Uncovered Intent Clusters**: {gaps['cluster_count']}",
    ]
    if drift:
        lines.append(f"- **Drift Status**: `{drift['drift_status']}` (confidence delta {drift['confidence_delta']:+.4f})")
    if gaps["clusters"]:
        lines.extend(["", "## Suggested New FAQ Topics", ""])
        for c in gaps["clusters"][:6]:
            lines.append(f"- **{c['suggested_topic']}** ({c['size']} queries)")
    if stale and stale["findings"]:
        lines.extend(["", "## Stale Articles", ""])
        for f in stale["findings"]:
            old_list = ", ".join(h["term"] for h in f["stale_terms"])
            lines.append(f"- `{f['faq_id']}`: contains deprecated term(s) {old_list}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "match_questions_to_faq":
            res = match_questions_to_faq(params.get("faqs", []), params.get("questions", []), float(params.get("min_confidence", 0.30)))
        elif name == "find_uncovered_intents":
            res = find_uncovered_intents(
                params.get("faqs", []), params.get("questions", []),
                float(params.get("min_confidence", 0.30)), float(params.get("cluster_threshold", 0.35)),
            )
        elif name == "detect_confidence_drift":
            res = detect_confidence_drift(
                params.get("faqs", []), params.get("baseline_questions", []),
                params.get("recent_questions", []), float(params.get("min_confidence", 0.30)),
            )
        elif name == "flag_stale_faq_terms":
            res = flag_stale_faq_terms(params.get("faqs", []), params.get("deprecated_terms"), params.get("term_replacements"))
        elif name == "render_drift_report":
            res = render_drift_report(
                params.get("faqs", []), params.get("recent_questions", []),
                params.get("baseline_questions"), params.get("deprecated_terms"),
                params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FAQ Drift Watch CLI")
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
