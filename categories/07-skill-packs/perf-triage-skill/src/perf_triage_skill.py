"""Pure-stdlib latency/throughput performance triage toolkit (USE/RED)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-perf-triage-skill"

_VALID_SYMPTOMS = ("latency", "throughput", "memory", "cpu", "io", "tail_spikes")
_LEVEL_MAP = {"low": 1, "medium": 2, "high": 3}

_SYMPTOM_EXTRA: dict[str, list[str]] = {
    "latency": ["Break down span durations across ingress, app logic, DB, and downstream calls.", "Inspect DNS/TLS connection reuse and keep-alive settings."],
    "throughput": ["Check worker pool/thread concurrency caps and queue backpressure.", "Measure lock contention and serialization hotspots under load."],
    "memory": ["Capture heap allocation profile and check growth curve between GC cycles.", "Inspect unbounded caches, large batch buffers, and connection leaks."],
    "cpu": ["Collect sampling CPU flamegraph during steady peak load.", "Inspect regex backtracking, JSON serialization, and hot loops."],
    "io": ["Measure disk queue depth, fsync waits, and page-cache hit ratios.", "Check sequential vs random read patterns and oversized payloads."],
    "tail_spikes": ["Correlate p99 spikes with GC pauses, autoscaling events, and cron bursts.", "Check retry amplification, slow queries, and cold-start latency."],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_use_red_checklist",
        "description": "Generate RED and USE diagnostic checklists tailored to a performance symptom.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symptom": {"type": "string", "enum": list(_VALID_SYMPTOMS)},
            },
        },
    },
    {
        "name": "rank_hypotheses",
        "description": "Rank bottleneck hypotheses by confidence, impact, and measurement ease.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hypotheses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["hypotheses"],
        },
    },
    {
        "name": "evaluate_benchmark_delta",
        "description": "Compare baseline vs candidate benchmark metrics and classify regression/improvement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
                "tolerance_pct": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "score_triage_completeness",
        "description": "Score completeness of a performance triage memo payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triage": {"type": "object"},
            },
            "required": ["triage"],
        },
    },
    {
        "name": "render_triage_memo",
        "description": "Render a clean Markdown latency/throughput performance triage memo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triage": {"type": "object"},
            },
            "required": ["triage"],
        },
    },
]


def build_use_red_checklist(symptom: str = "latency") -> dict[str, Any]:
    """Generate USE and RED diagnostic checklists for a symptom."""
    sym = symptom.strip().lower()
    if sym not in _VALID_SYMPTOMS:
        raise ValueError(f"symptom must be one of {_VALID_SYMPTOMS}")
    red_checks = [
        {"metric": "Rate", "check": "Compare current RPS/QPS against baseline to isolate traffic shift vs regression."},
        {"metric": "Errors", "check": "Inspect timeout, 429, and 5xx ratio correlations with latency."},
        {"metric": "Duration", "check": "Track p50, p95, and p99 separately (never rely solely on mean)."},
    ]
    use_checks = [
        {"metric": "Utilization", "check": "Measure CPU, memory, DB connections, and network bandwidth busy %."},
        {"metric": "Saturation", "check": "Check run-queue length, pool wait time, GC pause %, and disk I/O queue."},
        {"metric": "Errors", "check": "Count OOM kills, packet drops, lock timeouts, and retry storms."},
    ]
    return {
        "symptom": sym,
        "red_checks": red_checks,
        "use_checks": use_checks,
        "targeted_checks": _SYMPTOM_EXTRA[sym],
    }


def rank_hypotheses(hypotheses: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank bottleneck hypotheses to test highest-leverage, easiest checks first."""
    if not isinstance(hypotheses, list) or not hypotheses:
        raise ValueError("hypotheses must be a non-empty list")
    ranked: list[dict[str, Any]] = []
    for entry in hypotheses:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title", "unnamed")).strip()
        conf = _LEVEL_MAP.get(str(entry.get("confidence", "medium")).lower(), 2)
        impact = _LEVEL_MAP.get(str(entry.get("impact", "medium")).lower(), 2)
        ease = _LEVEL_MAP.get(str(entry.get("ease", "medium")).lower(), 2)
        score = conf * 3 + impact * 3 + ease * 2
        ranked.append({
            "title": title,
            "confidence": str(entry.get("confidence", "medium")).lower(),
            "impact": str(entry.get("impact", "medium")).lower(),
            "ease": str(entry.get("ease", "medium")).lower(),
            "priority_score": score,
            "verification_step": str(entry.get("verification_step", "Collect isolated measurement before changing code.")).strip(),
        })
    ranked.sort(key=lambda h: (-h["priority_score"], h["title"]))
    return {"count": len(ranked), "ranked": ranked}


def evaluate_benchmark_delta(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    tolerance_pct: float = 5.0,
) -> dict[str, Any]:
    """Compare baseline vs candidate benchmark metrics."""
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise ValueError("baseline and candidate must be objects")
    tol = max(0.0, float(tolerance_pct))
    lower_is_better = {"p50_ms", "p95_ms", "p99_ms", "error_rate_pct", "cpu_pct", "memory_mb"}
    higher_is_better = {"rps", "qps", "throughput_rps"}

    comparisons: list[dict[str, Any]] = []
    improved = 0
    regressed = 0
    for key in sorted(set(baseline.keys()) & set(candidate.keys())):
        b_val = float(baseline[key])
        c_val = float(candidate[key])
        if b_val == 0:
            pct = 0.0 if c_val == 0 else (100.0 if c_val > 0 else -100.0)
        else:
            pct = round(((c_val - b_val) / abs(b_val)) * 100.0, 2)

        if key in lower_is_better:
            status = "improved" if pct < -tol else ("regressed" if pct > tol else "neutral")
        elif key in higher_is_better:
            status = "improved" if pct > tol else ("regressed" if pct < -tol else "neutral")
        else:
            status = "neutral"

        if status == "improved":
            improved += 1
        elif status == "regressed":
            regressed += 1
        comparisons.append({"metric": key, "baseline": b_val, "candidate": c_val, "delta_pct": pct, "status": status})

    if improved > 0 and regressed == 0:
        verdict = "improved"
    elif regressed > 0 and improved == 0:
        verdict = "regressed"
    elif improved > 0 and regressed > 0:
        verdict = "mixed"
    else:
        verdict = "neutral"

    return {
        "verdict": verdict,
        "improved_count": improved,
        "regressed_count": regressed,
        "tolerance_pct": tol,
        "comparisons": comparisons,
    }


def score_triage_completeness(triage: dict[str, Any]) -> dict[str, Any]:
    """Score completeness of a performance triage record."""
    if not isinstance(triage, dict):
        raise ValueError("triage must be an object")
    score = 0
    missing: list[str] = []
    if triage.get("service") and triage.get("symptom"):
        score += 20
    else:
        missing.append("service_and_symptom")
    if triage.get("baseline"):
        score += 20
    else:
        missing.append("baseline_metrics")
    if triage.get("hypotheses"):
        score += 20
    else:
        missing.append("ranked_hypotheses")
    if triage.get("profiling_plan"):
        score += 20
    else:
        missing.append("profiling_plan")
    if triage.get("target_metric"):
        score += 20
    else:
        missing.append("verification_target")

    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {"score": score, "grade": grade, "missing": missing}


def render_triage_memo(triage: dict[str, Any]) -> dict[str, Any]:
    """Render a clean Markdown performance triage memo."""
    comp = score_triage_completeness(triage)
    symptom = str(triage.get("symptom", "latency")).lower()
    checks = build_use_red_checklist(symptom if symptom in _VALID_SYMPTOMS else "latency")
    ranked = rank_hypotheses(triage["hypotheses"]) if triage.get("hypotheses") else {"ranked": []}
    delta = (
        evaluate_benchmark_delta(triage["baseline"], triage["candidate"])
        if triage.get("baseline") and triage.get("candidate")
        else None
    )

    lines: list[str] = [
        f"# Performance Triage Memo: {triage.get('service', 'unknown-service')}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Symptom | `{symptom}` |",
        f"| Completeness | **{comp['score']}/100 (Grade {comp['grade']})** |",
        f"| Verification Target | {triage.get('target_metric', 'TBD')} |",
        "",
        "## Targeted Diagnostic Checks",
    ]
    for tip in checks["targeted_checks"]:
        lines.append(f"- [ ] {tip}")

    lines.extend(["", "## Ranked Hypotheses"])
    if ranked["ranked"]:
        for idx, h in enumerate(ranked["ranked"], start=1):
            lines.append(f"{idx}. **{h['title']}** (score {h['priority_score']}, confidence `{h['confidence']}`, impact `{h['impact']}`, ease `{h['ease']}`) — {h['verification_step']}")
    else:
        lines.append("- Add candidate hypotheses before profiling.")

    if delta:
        lines.extend(["", f"## Benchmark Delta (`{delta['verdict']}`)", "| Metric | Baseline | Candidate | Delta % | Status |", "| --- | --- | --- | --- | --- |"])
        for c in delta["comparisons"]:
            lines.append(f"| `{c['metric']}` | {c['baseline']} | {c['candidate']} | {c['delta_pct']:+.2f}% | `{c['status']}` |")

    return {
        "markdown": "\n".join(lines) + "\n",
        "completeness": comp,
        "hypotheses": ranked,
        "benchmark_delta": delta,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_use_red_checklist":
            result = build_use_red_checklist(str(payload.get("symptom", "latency")))
        elif name == "rank_hypotheses":
            result = rank_hypotheses(payload["hypotheses"])
        elif name == "evaluate_benchmark_delta":
            result = evaluate_benchmark_delta(payload["baseline"], payload["candidate"], float(payload.get("tolerance_pct", 5.0)))
        elif name == "score_triage_completeness":
            result = score_triage_completeness(payload["triage"])
        elif name == "render_triage_memo":
            result = render_triage_memo(payload["triage"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Latency/throughput performance triage skill")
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
