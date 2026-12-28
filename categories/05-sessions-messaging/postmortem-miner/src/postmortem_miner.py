"""Postmortem Miner: recurring root causes, repeat-failure pairs, MTTR trends, and systemic risk ranking."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-postmortem-miner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "tag_root_causes",
        "description": "Tag incident postmortem records with normalized bilingual root-cause categories.",
        "parameters": {
            "type": "object",
            "properties": {"incidents": {"type": "array", "description": "Incident dicts (id, service, summary, root_cause, mttr_min, severity, date)."}},
            "required": ["incidents"],
        },
    },
    {
        "name": "find_repeat_failure_pairs",
        "description": "Identify recurring (service, root_cause) pairs across a postmortem corpus.",
        "parameters": {
            "type": "object",
            "properties": {
                "incidents": {"type": "array", "description": "List of incident dicts."},
                "min_repeats": {"type": "integer", "description": "Minimum occurrences to flag (default 2)."},
            },
            "required": ["incidents"],
        },
    },
    {
        "name": "compute_mttr_trends",
        "description": "Compute mean/median/p90 MTTR statistics and chronological period-over-period trends.",
        "parameters": {
            "type": "object",
            "properties": {"incidents": {"type": "array", "description": "Incident dicts with mttr_min and optional date (YYYY-MM-DD)."}},
            "required": ["incidents"],
        },
    },
    {
        "name": "rank_systemic_risks",
        "description": "Rank systemic reliability risks across root-cause categories using frequency, severity, and MTTR.",
        "parameters": {
            "type": "object",
            "properties": {"incidents": {"type": "array", "description": "List of incident dicts."}},
            "required": ["incidents"],
        },
    },
    {
        "name": "render_postmortem_report",
        "description": "Render Markdown or JSON multi-incident postmortem analysis report.",
        "parameters": {
            "type": "object",
            "properties": {
                "incidents": {"type": "array", "description": "List of incident dicts."},
                "min_repeats": {"type": "integer", "description": "Repeat threshold (default 2)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["incidents"],
        },
    },
]

_CAUSE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("config_drift", re.compile(r"(?:\b(?:config\w*|misconfig\w*|feature\s+flag|env\s+var|wrong\s+setting|drift)\b|配置错误|配置漂移|参数配错|开关误开)", re.IGNORECASE)),
    ("deploy_regression", re.compile(r"(?:\b(?:bad\s+deploy|rollout|release|regression|rollback|canary\s+skip|code\s+bug)\b|发布回滚|上线回归|代码缺陷|发版故障)", re.IGNORECASE)),
    ("capacity_exhaustion", re.compile(r"(?:\b(?:oom|out\s+of\s+memory|cpu\s+spike|disk\s+full|quota|pool\s+exhausted|overload|traffic\s+spike)\b|内存溢出|磁盘满|容量不足|连接池打满|流量突增)", re.IGNORECASE)),
    ("database_lock", re.compile(r"(?:\b(?:deadlock|lock\s+wait|migration|slow\s+query|schema|replication\s+lag|index\s+missing)\b|死锁|锁等待|慢查询|主从延迟|表结构变更)", re.IGNORECASE)),
    ("dependency_outage", re.compile(r"(?:\b(?:third[\s-]?party|upstream|downstream|vendor|api\s+outage|provider\s+down|dependency)\b|第三方故障|上游异常|依赖超时|供应商宕机)", re.IGNORECASE)),
    ("cert_or_auth", re.compile(r"(?:\b(?:cert(?:ificate)?\s+expir\w*|tls|token\s+expir\w*|auth|permission|iam|secret\s+rotat)\b|证书过期|鉴权失败|权限不足|令牌失效)", re.IGNORECASE)),
    ("network_dns", re.compile(r"(?:\b(?:dns|packet\s+loss|bgp|timeout|routing|firewall|network\s+partition)\b|网络抖动|丢包|DNS故障|路由异常|防火墙拦截)", re.IGNORECASE)),
]
_SEV_WEIGHT = {"sev0": 4.0, "sev1": 4.0, "critical": 4.0, "p0": 4.0, "sev2": 2.5, "high": 2.5, "p1": 2.5, "sev3": 1.5, "medium": 1.5, "p2": 1.5, "sev4": 1.0, "low": 1.0, "p3": 1.0}


def _percentile(vals: list[float], pct: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(math.ceil((pct / 100.0) * len(s))) - 1))
    return round(s[idx], 1)


def _norm_incidents(incidents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(incidents, list) or not incidents:
        raise ValueError("incidents must be a non-empty list.")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(incidents, start=1):
        if not isinstance(raw, dict):
            continue
        iid = str(raw.get("id") or f"INC-{idx}").strip()
        service = str(raw.get("service") or "core").strip().lower()
        text = f"{raw.get('root_cause') or ''} {raw.get('summary') or ''} {raw.get('title') or ''}".strip()
        sev = str(raw.get("severity") or "sev2").strip().lower()
        mttr = max(0.0, float(raw.get("mttr_min") or 0.0))
        date_s = str(raw.get("date") or "").strip()[:7] or "unknown"
        out.append({"id": iid, "service": service, "text": text, "severity": sev, "mttr_min": mttr, "period": date_s})
    if not out:
        raise ValueError("incidents must contain at least one valid object.")
    return out


def tag_root_causes(incidents: list[dict[str, Any]]) -> dict[str, Any]:
    items = _norm_incidents(incidents)
    tagged: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for it in items:
        hits = [cat for cat, pat in _CAUSE_RULES if pat.search(it["text"])]
        if not hits:
            hits = ["other_unclassified"]
        counts.update(hits)
        tagged.append({
            "id": it["id"], "service": it["service"], "severity": it["severity"],
            "mttr_min": it["mttr_min"], "period": it["period"], "root_causes": hits,
        })
    return {
        "incident_count": len(tagged),
        "cause_frequencies": dict(counts.most_common()),
        "incidents": tagged,
    }


def find_repeat_failure_pairs(incidents: list[dict[str, Any]], min_repeats: int = 2) -> dict[str, Any]:
    tagged = tag_root_causes(incidents)
    pair_ids: dict[tuple[str, str], list[str]] = defaultdict(list)
    pair_mttr: dict[tuple[str, str], list[float]] = defaultdict(list)
    for it in tagged["incidents"]:
        for cause in it["root_causes"]:
            key = (it["service"], cause)
            pair_ids[key].append(it["id"])
            pair_mttr[key].append(it["mttr_min"])

    threshold = max(2, int(min_repeats))
    repeats = [
        {
            "service": svc,
            "root_cause": cause,
            "count": len(ids),
            "avg_mttr_min": round(sum(pair_mttr[(svc, cause)]) / len(ids), 1),
            "incident_ids": ids,
        }
        for (svc, cause), ids in pair_ids.items()
        if len(ids) >= threshold
    ]
    repeats.sort(key=lambda r: (-r["count"], -r["avg_mttr_min"], r["service"]))
    return {"repeat_pair_count": len(repeats), "pairs": repeats}


def compute_mttr_trends(incidents: list[dict[str, Any]]) -> dict[str, Any]:
    items = _norm_incidents(incidents)
    all_mttr = [i["mttr_min"] for i in items]
    overall = {
        "count": len(all_mttr),
        "mean_mttr_min": round(sum(all_mttr) / len(all_mttr), 1),
        "median_mttr_min": _percentile(all_mttr, 50),
        "p90_mttr_min": _percentile(all_mttr, 90),
    }
    by_period: dict[str, list[float]] = defaultdict(list)
    for it in items:
        by_period[it["period"]].append(it["mttr_min"])

    periods = [
        {"period": p, "count": len(vals), "mean_mttr_min": round(sum(vals) / len(vals), 1)}
        for p, vals in sorted(by_period.items())
        if p != "unknown"
    ]
    if len(periods) >= 2:
        delta = round(periods[-1]["mean_mttr_min"] - periods[0]["mean_mttr_min"], 1)
        trend = "improving" if delta <= -5.0 else ("worsening" if delta >= 5.0 else "flat")
    else:
        delta = 0.0
        trend = "insufficient_history"
    return {"overall": overall, "trend": trend, "period_delta_min": delta, "periods": periods}


def rank_systemic_risks(incidents: list[dict[str, Any]]) -> dict[str, Any]:
    tagged = tag_root_causes(incidents)
    agg: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "sev_sum": 0.0, "mttr_sum": 0.0, "services": set()})
    for it in tagged["incidents"]:
        w = _SEV_WEIGHT.get(it["severity"], 2.0)
        for cause in it["root_causes"]:
            row = agg[cause]
            row["count"] += 1
            row["sev_sum"] += w
            row["mttr_sum"] += it["mttr_min"]
            row["services"].add(it["service"])

    rankings: list[dict[str, Any]] = []
    for cause, row in agg.items():
        risk_score = round(row["count"] * 20.0 + row["sev_sum"] * 8.0 + row["mttr_sum"] * 0.25 + len(row["services"]) * 6.0, 1)
        rankings.append({
            "root_cause": cause,
            "incident_count": row["count"],
            "affected_services": sorted(row["services"]),
            "total_mttr_min": round(row["mttr_sum"], 1),
            "risk_score": risk_score,
        })
    rankings.sort(key=lambda r: (-r["risk_score"], -r["incident_count"]))
    return {"risk_count": len(rankings), "top_risk": rankings[0]["root_cause"] if rankings else None, "rankings": rankings}


def render_postmortem_report(
    incidents: list[dict[str, Any]],
    min_repeats: int = 2,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    mttr = compute_mttr_trends(incidents)
    repeats = find_repeat_failure_pairs(incidents, min_repeats=min_repeats)
    risks = rank_systemic_risks(incidents)
    payload = {"mttr": mttr, "repeats": repeats, "risks": risks}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Multi-Incident Postmortem Analysis",
        "",
        f"- **Incidents**: {mttr['overall']['count']} | **Mean MTTR**: {mttr['overall']['mean_mttr_min']}m | **P90**: {mttr['overall']['p90_mttr_min']}m | **Trend**: `{mttr['trend']}`",
        f"- **Repeat Failure Pairs**: {repeats['repeat_pair_count']}",
        f"- **Top Systemic Risk**: `{risks['top_risk']}`",
        "",
        "## Systemic Risk Rankings",
        "",
        "| Root Cause | Incidents | Services | Total MTTR | Risk Score |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in risks["rankings"]:
        lines.append(f"| `{r['root_cause']}` | {r['incident_count']} | {len(r['affected_services'])} | {r['total_mttr_min']}m | {r['risk_score']} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "tag_root_causes":
            res = tag_root_causes(params.get("incidents", []))
        elif name == "find_repeat_failure_pairs":
            res = find_repeat_failure_pairs(params.get("incidents", []), int(params.get("min_repeats", 2)))
        elif name == "compute_mttr_trends":
            res = compute_mttr_trends(params.get("incidents", []))
        elif name == "rank_systemic_risks":
            res = rank_systemic_risks(params.get("incidents", []))
        elif name == "render_postmortem_report":
            res = render_postmortem_report(params.get("incidents", []), int(params.get("min_repeats", 2)), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Postmortem Miner CLI")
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
