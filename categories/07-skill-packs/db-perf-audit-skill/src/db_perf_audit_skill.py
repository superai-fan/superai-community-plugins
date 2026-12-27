"""Pure-stdlib database performance review checklist and SQL hygiene toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-db-perf-audit-skill"

_VALID_ENGINES = ("postgres", "mysql", "sqlite")
_VALID_WORKLOADS = ("oltp", "analytics", "mixed")
_VALID_STATUSES = ("pass", "partial", "missing", "na")
_LEVEL_SCORE = {"low": 1, "medium": 2, "high": 3, "critical": 4}

_CHECKLIST_ITEMS: tuple[dict[str, Any], ...] = (
    {"id": "IDX-01", "domain": "indexing", "title": "Composite indexes match equality-first, range-last WHERE predicates.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "analytics", "mixed")},
    {"id": "IDX-02", "domain": "indexing", "title": "Foreign-key columns have supporting indexes for joins and deletes.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "mixed")},
    {"id": "IDX-03", "domain": "indexing", "title": "Unused or duplicate indexes are audited and pruned regularly.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "analytics", "mixed")},
    {"id": "N1-01", "domain": "n_plus_one", "title": "Hot API paths use batch fetches or eager joins instead of loop queries.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "mixed")},
    {"id": "N1-02", "domain": "n_plus_one", "title": "Automated query-count assertions guard critical endpoints.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "mixed")},
    {"id": "PAG-01", "domain": "pagination", "title": "Large lists use keyset/cursor pagination instead of deep OFFSET.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "mixed")},
    {"id": "PAG-02", "domain": "pagination", "title": "ORDER BY clauses end with a deterministic unique tie-breaker column.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "analytics", "mixed")},
    {"id": "POOL-01", "domain": "pooling", "title": "Connection pool max size matches DB CPU and memory headroom.", "engines": ("postgres", "mysql"), "workloads": ("oltp", "analytics", "mixed")},
    {"id": "POOL-02", "domain": "pooling", "title": "Idle, connect, and statement timeouts are enforced on client pools.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "analytics", "mixed")},
    {"id": "VAC-01", "domain": "vacuum_bloat", "title": "Autovacuum/ANALYZE thresholds are tuned for high-churn tables.", "engines": ("postgres",), "workloads": ("oltp", "analytics", "mixed")},
    {"id": "VAC-02", "domain": "vacuum_bloat", "title": "Table/index bloat and stale planner statistics are monitored.", "engines": ("postgres", "mysql"), "workloads": ("oltp", "analytics", "mixed")},
    {"id": "LCK-01", "domain": "locking", "title": "Transactions stay short with zero external network I/O inside locks.", "engines": ("postgres", "mysql", "sqlite"), "workloads": ("oltp", "mixed")},
    {"id": "LCK-02", "domain": "locking", "title": "DDL runs with lock_timeout and non-blocking online patterns.", "engines": ("postgres", "mysql"), "workloads": ("oltp", "mixed")},
)

_QUERY_RULES: tuple[tuple[str, str, str, str], ...] = (
    ("select_star", "medium", r"\bSELECT\s+\*\s+FROM\b", "Project only required columns to reduce I/O and enable covering indexes."),
    ("leading_wildcard_like", "high", r"\bLIKE\s+'%[^']*'", "Leading '%' prevents B-tree index lookup; use trigram/FTS index instead."),
    ("func_wrapped_predicate", "high", r"\bWHERE\b[^;]*\b(LOWER|UPPER|DATE|CAST|COALESCE)\s*\([A-Za-z0-9_.]+\)\s*=", "Wrap literals or create an expression index instead of wrapping columns."),
    ("not_in_subquery", "high", r"\bNOT\s+IN\s*\(\s*SELECT\b", "Replace NOT IN (SELECT ...) with NOT EXISTS to avoid NULL traps and poor plans."),
    ("deep_offset", "high", r"\bOFFSET\s+(\d{4,})\b", "Large OFFSET scans and discards rows; switch to cursor/keyset pagination."),
    ("order_by_rand", "high", r"\bORDER\s+BY\s+(RANDOM|RAND)\s*\(", "Random sorting scans the entire table; sample by ID range or pre-rank."),
    ("n_plus_one_hint", "critical", r"\b(for\s+\w+\s+in|foreach)\b.*\bSELECT\b", "Detected query inside loop marker; batch fetch with WHERE id IN (...)."),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_perf_checklist",
        "description": "Build a database performance review checklist tailored to engine and workload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "engine": {"type": "string", "enum": list(_VALID_ENGINES)},
                "workload": {"type": "string", "enum": list(_VALID_WORKLOADS)},
            },
        },
    },
    {
        "name": "audit_query_hygiene",
        "description": "Audit SQL queries for common performance anti-patterns and score hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["queries"],
        },
    },
    {
        "name": "score_checklist_compliance",
        "description": "Score pass/partial/missing/na checklist statuses across DB perf domains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "statuses": {"type": "array", "items": {"type": "object"}},
                "engine": {"type": "string", "enum": list(_VALID_ENGINES)},
                "workload": {"type": "string", "enum": list(_VALID_WORKLOADS)},
            },
            "required": ["statuses"],
        },
    },
    {
        "name": "prioritize_bottlenecks",
        "description": "Rank database bottlenecks by impact/effort ROI into action buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bottlenecks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["bottlenecks"],
        },
    },
    {
        "name": "render_action_plan",
        "description": "Render a clean Markdown database optimization action plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "engine": {"type": "string", "enum": list(_VALID_ENGINES)},
                "workload": {"type": "string", "enum": list(_VALID_WORKLOADS)},
                "queries": {"type": "array", "items": {"type": "string"}},
                "statuses": {"type": "array", "items": {"type": "object"}},
                "bottlenecks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["service"],
        },
    },
]


def build_perf_checklist(engine: str = "postgres", workload: str = "oltp") -> dict[str, Any]:
    """Build a DB performance checklist tailored to engine and workload."""
    eng = engine.strip().lower()
    wl = workload.strip().lower()
    if eng not in _VALID_ENGINES:
        raise ValueError(f"engine must be one of {_VALID_ENGINES}")
    if wl not in _VALID_WORKLOADS:
        raise ValueError(f"workload must be one of {_VALID_WORKLOADS}")
    items = [dict(it) for it in _CHECKLIST_ITEMS if eng in it["engines"] and wl in it["workloads"]]
    domain_counts: dict[str, int] = {}
    for it in items:
        domain_counts[it["domain"]] = domain_counts.get(it["domain"], 0) + 1
    return {
        "engine": eng,
        "workload": wl,
        "total_items": len(items),
        "domain_counts": domain_counts,
        "items": items,
    }


def audit_query_hygiene(queries: list[str]) -> dict[str, Any]:
    """Audit SQL query strings for common anti-patterns."""
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    findings: list[dict[str, Any]] = []
    penalty = 0
    weights = {"critical": 25, "high": 15, "medium": 8, "info": 0}
    for idx, raw in enumerate(queries, start=1):
        sql = str(raw).strip()
        if not sql:
            continue
        upper = sql.upper()
        for rule, sev, pattern, advice in _QUERY_RULES:
            if re.search(pattern, sql, re.IGNORECASE):
                findings.append({"query_index": idx, "rule": rule, "severity": sev, "advice": advice, "snippet": sql[:120]})
                penalty += weights[sev]
        if upper.startswith("SELECT ") and "LIMIT" not in upper and "COUNT(" not in upper and "SUM(" not in upper:
            findings.append({
                "query_index": idx,
                "rule": "unbounded_select_no_limit",
                "severity": "medium",
                "advice": "Add a LIMIT clause on list queries to prevent unbounded memory/network reads.",
                "snippet": sql[:120],
            })
            penalty += weights["medium"]
    score = max(0, 100 - min(100, penalty))
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "query_count": len(queries),
        "finding_count": len(findings),
        "hygiene_score": score,
        "grade": grade,
        "findings": findings,
    }


def score_checklist_compliance(
    statuses: list[dict[str, Any]],
    engine: str = "postgres",
    workload: str = "oltp",
) -> dict[str, Any]:
    """Score pass/partial/missing/na compliance across checklist domains."""
    if not isinstance(statuses, list):
        raise ValueError("statuses must be a list")
    checklist = build_perf_checklist(engine=engine, workload=workload)
    status_map: dict[str, str] = {}
    for entry in statuses:
        if not isinstance(entry, dict):
            continue
        cid = str(entry.get("id", "")).strip().upper()
        st = str(entry.get("status", "missing")).strip().lower()
        if st not in _VALID_STATUSES:
            raise ValueError(f"Invalid status '{st}' for {cid}")
        if cid:
            status_map[cid] = st

    domain_pts: dict[str, list[float]] = {}
    gaps: list[str] = []
    for item in checklist["items"]:
        st = status_map.get(item["id"], "missing")
        if st == "na":
            continue
        pts = 1.0 if st == "pass" else (0.5 if st == "partial" else 0.0)
        domain_pts.setdefault(item["domain"], []).append(pts)
        if st in ("missing", "partial"):
            gaps.append(item["id"])

    domain_scores: dict[str, float] = {}
    all_pts: list[float] = []
    for dom, vals in domain_pts.items():
        domain_scores[dom] = round((sum(vals) / len(vals)) * 100.0, 1)
        all_pts.extend(vals)
    overall = round((sum(all_pts) / len(all_pts)) * 100.0) if all_pts else 0
    grade = "A" if overall >= 90 else ("B" if overall >= 75 else ("C" if overall >= 60 else "D"))
    return {
        "engine": checklist["engine"],
        "workload": checklist["workload"],
        "overall_score": overall,
        "grade": grade,
        "domain_scores": domain_scores,
        "gaps": gaps,
    }


def prioritize_bottlenecks(bottlenecks: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank bottlenecks by impact-to-effort ROI and classify action buckets."""
    if not isinstance(bottlenecks, list):
        raise ValueError("bottlenecks must be a list")
    ranked: list[dict[str, Any]] = []
    buckets: dict[str, list[str]] = {"quick_wins": [], "major_projects": [], "fill_ins": [], "defer": []}
    for entry in bottlenecks:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title", "unnamed")).strip()
        impact = str(entry.get("impact", "medium")).strip().lower()
        effort = str(entry.get("effort", "medium")).strip().lower()
        imp_val = _LEVEL_SCORE.get(impact, 2)
        eff_val = _LEVEL_SCORE.get(effort, 2)
        roi = round(imp_val / max(1, eff_val), 2)
        if imp_val >= 3 and eff_val <= 2:
            bucket = "quick_wins"
        elif imp_val >= 3 and eff_val >= 3:
            bucket = "major_projects"
        elif imp_val <= 2 and eff_val == 1:
            bucket = "fill_ins"
        else:
            bucket = "defer"
        buckets[bucket].append(title)
        ranked.append({
            "title": title,
            "domain": str(entry.get("domain", "general")),
            "impact": impact,
            "effort": effort,
            "latency_ms_saved": float(entry.get("latency_ms_saved", 0)),
            "roi_score": roi,
            "bucket": bucket,
        })
    ranked.sort(key=lambda x: (-x["roi_score"], -x["latency_ms_saved"], x["title"]))
    return {
        "total": len(ranked),
        "buckets": buckets,
        "ranked": ranked,
    }


def render_action_plan(
    service: str,
    engine: str = "postgres",
    workload: str = "oltp",
    queries: list[str] | None = None,
    statuses: list[dict[str, Any]] | None = None,
    bottlenecks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a clean Markdown database optimization action plan."""
    if not isinstance(service, str) or not service.strip():
        raise ValueError("service must be a non-empty string")
    comp = score_checklist_compliance(statuses or [], engine=engine, workload=workload)
    q_audit = audit_query_hygiene(queries) if queries else None
    prio = prioritize_bottlenecks(bottlenecks or [])

    lines: list[str] = [
        f"# DB Performance Action Plan: {service.strip()}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Engine / Workload | `{engine}` / `{workload}` |",
        f"| Checklist Compliance | **{comp['overall_score']}/100 (Grade {comp['grade']})** |",
    ]
    if q_audit:
        lines.append(f"| Query Hygiene | **{q_audit['hygiene_score']}/100 (Grade {q_audit['grade']})** |")

    lines.extend(["", "## Domain Compliance", "| Domain | Score |", "| --- | --- |"])
    for dom, pct in comp["domain_scores"].items():
        lines.append(f"| `{dom}` | {pct}% |")

    if q_audit:
        lines.extend(["", "## Query Hygiene Findings"])
        if q_audit["findings"]:
            for f in q_audit["findings"]:
                lines.append(f"- **[{f['severity'].upper()}]** `{f['rule']}` (query #{f['query_index']}): {f['advice']}")
        else:
            lines.append("- No anti-patterns detected.")

    lines.extend(["", "## Prioritized Optimization Plan"])
    if prio["ranked"]:
        lines.extend(["| Priority | Bucket | Impact | Effort | ROI | Action |", "| --- | --- | --- | --- | --- | --- |"])
        for idx, item in enumerate(prio["ranked"], start=1):
            lines.append(f"| {idx} | `{item['bucket']}` | `{item['impact']}` | `{item['effort']}` | {item['roi_score']} | {item['title']} |")
    else:
        lines.append("- No bottlenecks submitted.")

    return {
        "markdown": "\n".join(lines) + "\n",
        "compliance": comp,
        "query_audit": q_audit,
        "prioritized": prio,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_perf_checklist":
            result = build_perf_checklist(str(payload.get("engine", "postgres")), str(payload.get("workload", "oltp")))
        elif name == "audit_query_hygiene":
            result = audit_query_hygiene(payload["queries"])
        elif name == "score_checklist_compliance":
            result = score_checklist_compliance(
                payload["statuses"],
                str(payload.get("engine", "postgres")),
                str(payload.get("workload", "oltp")),
            )
        elif name == "prioritize_bottlenecks":
            result = prioritize_bottlenecks(payload["bottlenecks"])
        elif name == "render_action_plan":
            result = render_action_plan(
                service=payload["service"],
                engine=str(payload.get("engine", "postgres")),
                workload=str(payload.get("workload", "oltp")),
                queries=payload.get("queries"),
                statuses=payload.get("statuses"),
                bottlenecks=payload.get("bottlenecks"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Database performance review skill")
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
