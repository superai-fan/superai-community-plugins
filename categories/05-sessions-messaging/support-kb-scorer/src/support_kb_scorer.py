"""Support KB Scorer: resolution clarity, undocumented repeat clusters, and KB backlog ROI."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-support-kb-scorer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_resolution_clarity",
        "description": "Score a resolved support thread for KB readiness (root cause, steps, verification, self-containedness).",
        "parameters": {
            "type": "object",
            "properties": {"thread": {"type": "object", "description": "Thread dict with id, question, resolution."}},
            "required": ["thread"],
        },
    },
    {
        "name": "find_undocumented_repeats",
        "description": "Detect recurring solved support questions that lack matching KB documentation.",
        "parameters": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "description": "Solved support thread objects."},
                "kb_articles": {"type": "array", "description": "Existing KB article objects (id, title, body)."},
                "kb_match_threshold": {"type": "number", "description": "Similarity threshold to count as documented (default 0.35)."},
                "cluster_threshold": {"type": "number", "description": "Similarity threshold to group repeat questions (default 0.35)."},
            },
            "required": ["threads"],
        },
    },
    {
        "name": "prioritize_kb_backlog",
        "description": "Rank undocumented repeat clusters by support volume, handle time, and clarity readiness.",
        "parameters": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "description": "Solved support thread objects."},
                "kb_articles": {"type": "array", "description": "Existing KB articles."},
                "kb_match_threshold": {"type": "number", "description": "Coverage threshold (default 0.35)."},
            },
            "required": ["threads"],
        },
    },
    {
        "name": "audit_thread_kb_batch",
        "description": "Evaluate resolution clarity across a batch of solved support threads.",
        "parameters": {
            "type": "object",
            "properties": {"threads": {"type": "array", "description": "Solved support threads."}},
            "required": ["threads"],
        },
    },
    {
        "name": "render_kb_backlog_report",
        "description": "Render prioritized KB backlog and thread clarity summary in Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "description": "Solved support threads."},
                "kb_articles": {"type": "array", "description": "Existing KB articles."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["threads"],
        },
    },
]

_ROOT_CAUSE_RE = re.compile(r"(?:\b(?:root\s+cause|caused\s+by|because|due\s+to|happens\s+when|reason)\b|根因|原因|由于|因为)", re.IGNORECASE)
_STEP_RE = re.compile(r"(?:(?:^|[\s.;:。；：])(?:\d+[.)]|[-*])\s+\S|\b(?:step\s+\d+|first\b.*\bthen\b|open\s+|navigate\s+to|click\s+|run\s+|update\s+|regenerate\s+|restart\s+)\b|步骤|先.*再|打开|点击|重新生成|更新|重启)", re.IGNORECASE | re.MULTILINE)
_VERIFY_RE = re.compile(r"(?:\b(?:verify|confirm|check\s+that|should\s+now|returns?\s+200|resolved|working\s+now|test\s+by)\b|验证|确认|检查|返回\s*200|恢复正常|已解决)", re.IGNORECASE)
_DEPENDENT_RE = re.compile(r"(?:\b(?:dm\s+me|sent\s+privately|look\s+at\s+your\s+account|fixed\s+on\s+our\s+side|see\s+above|done\s+for\s+you)\b|私聊|已后台处理|见上方|帮你改好了)", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]")
_STOP = {"how", "what", "why", "the", "and", "for", "with", "this", "that", "your", "from", "are", "is", "to", "in", "on", "of", "my", "do", "can", "如何", "怎么", "什么"}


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
            out.add(tok)
    if cjk:
        out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
    return out


def _sim(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return round(0.55 * (inter / len(a)) + 0.45 * (inter / len(a | b)), 4)


def score_resolution_clarity(thread: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(thread, dict):
        raise ValueError("thread must be an object.")
    tid = str(thread.get("id") or "T-1").strip()
    question = str(thread.get("question") or thread.get("title") or "").strip()
    resolution = str(thread.get("resolution") or thread.get("answer") or "").strip()
    if not resolution:
        return {
            "id": tid, "clarity_score": 0.0, "tier": "needs_rewrite",
            "checks": {"root_cause": False, "actionable_steps": False, "verification": False, "self_contained": False},
            "missing": ["resolution_text"],
        }

    has_cause = bool(_ROOT_CAUSE_RE.search(resolution))
    has_steps = bool(_STEP_RE.search(resolution))
    has_verify = bool(_VERIFY_RE.search(resolution))
    self_contained = not bool(_DEPENDENT_RE.search(resolution)) and len(resolution) >= 35
    score = (
        (30.0 if has_cause else 0.0)
        + (35.0 if has_steps else 0.0)
        + (20.0 if has_verify else 0.0)
        + (15.0 if self_contained else 0.0)
    )
    missing = [
        name for name, ok in (
            ("root_cause", has_cause),
            ("actionable_steps", has_steps),
            ("verification", has_verify),
            ("self_contained", self_contained),
        ) if not ok
    ]
    tier = "publish_ready" if score >= 80 else ("light_edit" if score >= 50 else "needs_rewrite")
    return {
        "id": tid,
        "question": question[:100],
        "clarity_score": score,
        "tier": tier,
        "checks": {
            "root_cause": has_cause,
            "actionable_steps": has_steps,
            "verification": has_verify,
            "self_contained": self_contained,
        },
        "missing": missing,
    }


def audit_thread_kb_batch(threads: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(threads, list) or not threads:
        raise ValueError("threads must be a non-empty list.")
    scored = [score_resolution_clarity(t) for t in threads]
    ready = sum(1 for s in scored if s["tier"] == "publish_ready")
    avg = round(sum(s["clarity_score"] for s in scored) / len(scored), 1)
    return {
        "thread_count": len(scored),
        "publish_ready_count": ready,
        "publish_ready_ratio": round(ready / len(scored), 3),
        "avg_clarity_score": avg,
        "threads": scored,
    }


def find_undocumented_repeats(
    threads: list[dict[str, Any]],
    kb_articles: list[dict[str, Any]] | None = None,
    kb_match_threshold: float = 0.35,
    cluster_threshold: float = 0.35,
) -> dict[str, Any]:
    if not isinstance(threads, list) or not threads:
        raise ValueError("threads must be a non-empty list.")
    kb_toks = [
        _tokens(f"{a.get('title', '')} {a.get('body', '')}")
        for a in (kb_articles or [])
        if isinstance(a, dict)
    ]

    undoc: list[dict[str, Any]] = []
    for idx, t in enumerate(threads, start=1):
        if not isinstance(t, dict):
            continue
        q = str(t.get("question") or t.get("title") or "").strip()
        qt = _tokens(q)
        best_kb = max((_sim(qt, kt) for kt in kb_toks), default=0.0)
        if best_kb < kb_match_threshold:
            clarity = score_resolution_clarity(t)
            undoc.append({
                "id": str(t.get("id") or f"T-{idx}"),
                "question": q,
                "tokens": qt,
                "handle_min": float(t.get("handle_min") or 10.0),
                "clarity_score": clarity["clarity_score"],
                "best_kb_score": best_kb,
            })

    if not undoc:
        return {"undocumented_count": 0, "cluster_count": 0, "clusters": []}

    parent = list(range(len(undoc)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(undoc)):
        for j in range(i + 1, len(undoc)):
            if _sim(undoc[i]["tokens"], undoc[j]["tokens"]) >= cluster_threshold:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri

    groups: dict[int, list[int]] = {}
    for i in range(len(undoc)):
        groups.setdefault(find(i), []).append(i)

    clusters: list[dict[str, Any]] = []
    for idxs in groups.values():
        counts = Counter(tok for i in idxs for tok in undoc[i]["tokens"])
        top_terms = [t for t, _ in counts.most_common(4)]
        best_thread = max((undoc[i] for i in idxs), key=lambda u: u["clarity_score"])
        clusters.append({
            "topic": " ".join(top_terms) if top_terms else "general",
            "ticket_count": len(idxs),
            "total_handle_min": round(sum(undoc[i]["handle_min"] for i in idxs), 1),
            "best_clarity_score": best_thread["clarity_score"],
            "source_thread_ids": [undoc[i]["id"] for i in idxs],
            "sample_question": best_thread["question"],
        })
    clusters.sort(key=lambda c: (-c["ticket_count"], -c["total_handle_min"], c["topic"]))
    return {"undocumented_count": len(undoc), "cluster_count": len(clusters), "clusters": clusters}


def prioritize_kb_backlog(
    threads: list[dict[str, Any]],
    kb_articles: list[dict[str, Any]] | None = None,
    kb_match_threshold: float = 0.35,
) -> dict[str, Any]:
    gaps = find_undocumented_repeats(threads, kb_articles=kb_articles, kb_match_threshold=kb_match_threshold)
    backlog: list[dict[str, Any]] = []
    for c in gaps["clusters"]:
        roi = round(c["ticket_count"] * 25.0 + c["total_handle_min"] * 0.8 + c["best_clarity_score"] * 0.25, 1)
        priority = "p0" if roi >= 100 else ("p1" if roi >= 60 else "p2")
        effort = "low" if c["best_clarity_score"] >= 80 else ("medium" if c["best_clarity_score"] >= 50 else "high")
        backlog.append({**c, "priority_score": roi, "priority": priority, "authoring_effort": effort})
    backlog.sort(key=lambda b: (-b["priority_score"], -b["ticket_count"]))
    return {"backlog_count": len(backlog), "p0_count": sum(1 for b in backlog if b["priority"] == "p0"), "backlog": backlog}


def render_kb_backlog_report(
    threads: list[dict[str, Any]],
    kb_articles: list[dict[str, Any]] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    audit = audit_thread_kb_batch(threads)
    backlog = prioritize_kb_backlog(threads, kb_articles=kb_articles)
    payload = {"clarity_audit": audit, "backlog": backlog}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Support KB Backlog Report",
        "",
        f"- **Threads Audited**: {audit['thread_count']} (avg clarity {audit['avg_clarity_score']}, publish-ready {audit['publish_ready_count']})",
        f"- **Backlog Candidates**: {backlog['backlog_count']} (`P0`: {backlog['p0_count']})",
        "",
        "| Topic | Tickets | Handle Min | Clarity | Priority | Effort |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for b in backlog["backlog"]:
        lines.append(f"| {b['topic']} | {b['ticket_count']} | {b['total_handle_min']} | {b['best_clarity_score']} | `{b['priority'].upper()}` | {b['authoring_effort']} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "score_resolution_clarity":
            res = score_resolution_clarity(params.get("thread"))
        elif name == "find_undocumented_repeats":
            res = find_undocumented_repeats(
                params.get("threads", []), params.get("kb_articles"),
                float(params.get("kb_match_threshold", 0.35)), float(params.get("cluster_threshold", 0.35)),
            )
        elif name == "prioritize_kb_backlog":
            res = prioritize_kb_backlog(params.get("threads", []), params.get("kb_articles"), float(params.get("kb_match_threshold", 0.35)))
        elif name == "audit_thread_kb_batch":
            res = audit_thread_kb_batch(params.get("threads", []))
        elif name == "render_kb_backlog_report":
            res = render_kb_backlog_report(params.get("threads", []), params.get("kb_articles"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Support KB Scorer CLI")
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
