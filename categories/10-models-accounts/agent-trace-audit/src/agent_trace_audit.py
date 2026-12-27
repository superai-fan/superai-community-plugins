"""Pure-stdlib offline agent execution-trace (JSONL/spans) analyzer."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-agent-trace-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_trace",
        "description": "Audit a JSONL trace or span list for latency/token/error stats, anomalies, and hotspots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl": {"type": "string", "description": "Optional JSONL trace text."},
                "spans": {"type": "array", "items": {"type": "object"}, "description": "Optional list of span objects."},
                "blowup_ratio": {"type": "number"},
                "loop_threshold": {"type": "integer"},
                "top_n": {"type": "integer"},
            },
        },
    },
    {
        "name": "detect_anomalies",
        "description": "Detect retry loops, redundant tool calls, orphan spans, and context blowups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
                "blowup_ratio": {"type": "number"},
                "loop_threshold": {"type": "integer"},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "summarize_tools",
        "description": "Aggregate call count, latency, tokens, and error rate per tool or step name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spans": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["spans"],
        },
    },
    {
        "name": "compare_traces",
        "description": "Compare two audit_trace summaries and emit efficiency deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "parse_jsonl_trace",
        "description": "Parse raw JSONL text into normalized span dicts with line-level error capture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl": {"type": "string"},
            },
            "required": ["jsonl"],
        },
    },
]


def _normalize_span(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    span_id = str(raw.get("span_id") or raw.get("id") or f"span-{idx}")
    parent_id = raw.get("parent_id")
    if parent_id is not None:
        parent_id = str(parent_id)
    name = str(raw.get("name") or raw.get("tool") or "unnamed")
    kind = str(raw.get("kind") or ("tool" if "tool" in raw else "step")).lower()
    latency_ms = max(0.0, float(raw.get("latency_ms", raw.get("duration_ms", 0.0))))
    in_tok = max(0, int(raw.get("input_tokens", 0)))
    out_tok = max(0, int(raw.get("output_tokens", 0)))
    status = str(raw.get("status", "ok")).lower()
    is_error = status in ("error", "failed", "timeout", "err") or bool(raw.get("error"))
    args_repr = json.dumps(raw.get("args", {}), sort_keys=True, ensure_ascii=False) if isinstance(raw.get("args"), (dict, list)) else str(raw.get("args", ""))
    sig_hash = hashlib.sha256(f"{name}|{args_repr}".encode("utf-8")).hexdigest()[:12]
    return {
        "index": idx,
        "span_id": span_id,
        "parent_id": parent_id,
        "name": name,
        "kind": kind,
        "latency_ms": round(latency_ms, 2),
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "status": status,
        "is_error": is_error,
        "call_signature": sig_hash,
        "error_message": str(raw.get("error", ""))[:160] if is_error else "",
    }


def parse_jsonl_trace(jsonl: str) -> dict[str, Any]:
    """Parse JSONL trace text into normalized span records."""
    if not isinstance(jsonl, str):
        raise ValueError("jsonl must be a string")
    spans: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for line_no, line in enumerate(jsonl.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            errors.append({"line": line_no, "error": exc.msg})
            continue
        if not isinstance(obj, dict):
            errors.append({"line": line_no, "error": "line root must be a JSON object"})
            continue
        spans.append(_normalize_span(obj, len(spans)))
    return {
        "span_count": len(spans),
        "parse_error_count": len(errors),
        "parse_errors": errors,
        "spans": spans,
    }


def _load_spans(jsonl: str | None = None, spans: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if jsonl is not None:
        parsed = parse_jsonl_trace(jsonl)
        return parsed["spans"], parsed["parse_errors"]
    if isinstance(spans, list):
        norm = [_normalize_span(s, idx) for idx, s in enumerate(spans) if isinstance(s, dict)]
        return norm, []
    raise ValueError("provide either 'jsonl' string or 'spans' list")


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil(pct / 100.0 * len(sorted_vals)) - 1))
    return sorted_vals[idx]


def detect_anomalies(
    spans: list[dict[str, Any]],
    blowup_ratio: float = 2.5,
    loop_threshold: int = 3,
) -> dict[str, Any]:
    """Detect retry loops, redundant duplicate calls, orphan spans, and context blowups."""
    norm, _ = _load_spans(spans=spans)
    if blowup_ratio <= 1.0:
        raise ValueError("blowup_ratio must be > 1.0")
    if loop_threshold < 2:
        raise ValueError("loop_threshold must be >= 2")

    known_ids = {s["span_id"] for s in norm}
    anomalies: list[dict[str, Any]] = []

    # 1. Orphan spans
    for s in norm:
        if s["parent_id"] is not None and s["parent_id"] not in known_ids:
            anomalies.append({
                "type": "orphan_span",
                "severity": "medium",
                "span_id": s["span_id"],
                "detail": f"parent_id '{s['parent_id']}' not found in trace.",
            })

    # 2. Retry loops (consecutive same step/tool name)
    run_name = None
    run_start = 0
    run_count = 0
    for s in norm + [None]:
        if s is not None and s["name"] == run_name:
            run_count += 1
        else:
            if run_name is not None and run_count >= loop_threshold:
                anomalies.append({
                    "type": "retry_loop",
                    "severity": "high",
                    "span_name": run_name,
                    "start_index": run_start,
                    "repeat_count": run_count,
                    "detail": f"'{run_name}' ran {run_count} consecutive times.",
                })
            if s is not None:
                run_name = s["name"]
                run_start = s["index"]
                run_count = 1

    # 3. Redundant tool calls (same tool + args signature repeated)
    sig_counts: dict[str, list[str]] = {}
    for s in norm:
        if s["kind"] == "tool":
            sig_counts.setdefault(s["call_signature"], []).append(s["span_id"])
    for sig, ids in sig_counts.items():
        if len(ids) >= 2:
            anomalies.append({
                "type": "redundant_tool_call",
                "severity": "medium",
                "signature": sig,
                "count": len(ids),
                "span_ids": ids,
                "detail": f"Identical tool call repeated {len(ids)} times.",
            })

    # 4. Context token blowups
    prev_in = 0
    for s in norm:
        cur_in = s["input_tokens"]
        if prev_in >= 200 and cur_in >= prev_in * blowup_ratio:
            anomalies.append({
                "type": "context_blowup",
                "severity": "high",
                "span_id": s["span_id"],
                "prev_input_tokens": prev_in,
                "input_tokens": cur_in,
                "detail": f"Input tokens jumped from {prev_in} to {cur_in} ({cur_in / prev_in:.2f}x).",
            })
        if cur_in > 0:
            prev_in = cur_in

    return {
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
    }


def summarize_tools(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate call count, latency, token totals, and error rates per step/tool name."""
    norm, _ = _load_spans(spans=spans)
    buckets: dict[str, dict[str, Any]] = {}
    for s in norm:
        b = buckets.setdefault(s["name"], {
            "name": s["name"],
            "kind": s["kind"],
            "calls": 0,
            "errors": 0,
            "total_latency_ms": 0.0,
            "total_tokens": 0,
        })
        b["calls"] += 1
        b["errors"] += 1 if s["is_error"] else 0
        b["total_latency_ms"] += s["latency_ms"]
        b["total_tokens"] += s["total_tokens"]

    summary: list[dict[str, Any]] = []
    for b in buckets.values():
        calls = b["calls"]
        summary.append({
            "name": b["name"],
            "kind": b["kind"],
            "calls": calls,
            "errors": b["errors"],
            "error_rate": round(b["errors"] / calls, 4) if calls else 0.0,
            "total_latency_ms": round(b["total_latency_ms"], 2),
            "avg_latency_ms": round(b["total_latency_ms"] / calls, 2) if calls else 0.0,
            "total_tokens": b["total_tokens"],
        })
    summary.sort(key=lambda item: (-item["total_latency_ms"], -item["total_tokens"], item["name"]))
    return {"tool_count": len(summary), "tools": summary}


def audit_trace(
    jsonl: str | None = None,
    spans: list[dict[str, Any]] | None = None,
    blowup_ratio: float = 2.5,
    loop_threshold: int = 3,
    top_n: int = 5,
) -> dict[str, Any]:
    """Perform a full audit of an agent execution trace."""
    norm, parse_errors = _load_spans(jsonl=jsonl, spans=spans)
    total_latency = round(sum(s["latency_ms"] for s in norm), 2)
    total_in = sum(s["input_tokens"] for s in norm)
    total_out = sum(s["output_tokens"] for s in norm)
    err_count = sum(1 for s in norm if s["is_error"])
    latencies = sorted(s["latency_ms"] for s in norm)

    anomalies = detect_anomalies(spans=norm, blowup_ratio=blowup_ratio, loop_threshold=loop_threshold)
    tool_stats = summarize_tools(spans=norm)
    hotspots = sorted(
        [{"span_id": s["span_id"], "name": s["name"], "latency_ms": s["latency_ms"], "total_tokens": s["total_tokens"], "is_error": s["is_error"]} for s in norm],
        key=lambda item: (-item["latency_ms"], -item["total_tokens"]),
    )[: max(1, int(top_n))]

    return {
        "span_count": len(norm),
        "parse_error_count": len(parse_errors),
        "error_count": err_count,
        "error_rate": round((err_count / len(norm)) if norm else 0.0, 4),
        "total_latency_ms": total_latency,
        "latency_p50_ms": round(_percentile(latencies, 50), 2),
        "latency_p95_ms": round(_percentile(latencies, 95), 2),
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_tokens": total_in + total_out,
        "anomaly_count": anomalies["anomaly_count"],
        "anomalies": anomalies["anomalies"],
        "hotspots": hotspots,
        "tool_summary": tool_stats["tools"],
    }


def compare_traces(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Compare two audit_trace summaries and emit efficiency deltas."""
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise ValueError("baseline and candidate must be objects")
    fields = ("span_count", "total_latency_ms", "total_tokens", "error_count", "anomaly_count")
    deltas: dict[str, float] = {}
    for f in fields:
        deltas[f] = round(float(candidate.get(f, 0.0)) - float(baseline.get(f, 0.0)), 2)
    improved = (
        deltas["total_latency_ms"] <= 0
        and deltas["total_tokens"] <= 0
        and deltas["error_count"] <= 0
    )
    return {"deltas": deltas, "improved": improved}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_trace":
            result = audit_trace(
                jsonl=args.get("jsonl"),
                spans=args.get("spans"),
                blowup_ratio=float(args.get("blowup_ratio", 2.5)),
                loop_threshold=int(args.get("loop_threshold", 3)),
                top_n=int(args.get("top_n", 5)),
            )
        elif tool_name == "detect_anomalies":
            result = detect_anomalies(
                spans=args["spans"],
                blowup_ratio=float(args.get("blowup_ratio", 2.5)),
                loop_threshold=int(args.get("loop_threshold", 3)),
            )
        elif tool_name == "summarize_tools":
            result = summarize_tools(spans=args["spans"])
        elif tool_name == "compare_traces":
            result = compare_traces(args["baseline"], args["candidate"])
        elif tool_name == "parse_jsonl_trace":
            result = parse_jsonl_trace(args["jsonl"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline agent execution-trace auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
