"""Log Stream Analyzer — pure-stdlib structured/syslog/plain log analyzer.

Supports JSON lines, syslog lines, plain timestamped logs, multiline stack-trace
grouping, z-score anomaly spike detection, and highlighted Markdown summaries.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import datetime as dt
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-log-stream-analyzer"

LEVEL_ALIASES: dict[str, str] = {
    "DBG": "DEBUG",
    "DEBUG": "DEBUG",
    "TRACE": "DEBUG",
    "INF": "INFO",
    "INFO": "INFO",
    "NOTICE": "INFO",
    "WARN": "WARNING",
    "WARNING": "WARNING",
    "ERR": "ERROR",
    "ERROR": "ERROR",
    "CRIT": "CRITICAL",
    "CRITICAL": "CRITICAL",
    "FATAL": "CRITICAL",
    "EMERG": "CRITICAL",
}

LEVEL_BADGES: dict[str, str] = {
    "CRITICAL": "[!!CRIT]",
    "ERROR": "[!ERROR]",
    "WARNING": "[~WARN ]",
    "INFO": "[ INFO ]",
    "DEBUG": "[ DEBUG]",
}

SYSLOG_RE = re.compile(
    r"^(?:<\d+>)?(?P<ts>[A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+(?P<host>\S+)\s+(?P<app>[^\[:\s]+)(?:\[\d+\])?:\s*(?P<msg>.*)$"
)
PLAIN_TS_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s+"
    r"(?:\[?(?P<level>TRACE|DEBUG|DBG|INFO|INF|NOTICE|WARN|WARNING|ERR|ERROR|CRIT|CRITICAL|FATAL)\]?\s+)?"
    r"(?:(?P<service>[a-zA-Z0-9_.-]+):\s+)?(?P<msg>.*)$"
)
BRACKET_LEVEL_RE = re.compile(
    r"^\[(?P<level>TRACE|DEBUG|DBG|INFO|INF|NOTICE|WARN|WARNING|ERR|ERROR|CRIT|CRITICAL|FATAL)\]\s*(?P<msg>.*)$",
    re.IGNORECASE,
)
TRACE_START_RE = re.compile(r"^Traceback \(most recent call last\):$")
TRACE_FRAME_RE = re.compile(r"^\s+(?:File\s+\".*\"|at\s+\S+)")
EXC_LINE_RE = re.compile(r"^(?P<exc>[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning|Fault))(?::\s*(?P<detail>.*))?$")
UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
HEX_RE = re.compile(r"\b0x[0-9a-f]+\b", re.IGNORECASE)
NUM_RE = re.compile(r"\b\d+\b")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_log_stream",
        "description": "Parse JSONL, syslog, or plain logs into level counts, top error signatures, service counts, and anomaly spikes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string", "description": "Raw multiline log stream text."},
                "bucket_seconds": {"type": "integer", "default": 60, "minimum": 1},
                "z_threshold": {"type": "number", "default": 1.5},
                "min_spike_errors": {"type": "integer", "default": 3, "minimum": 1},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "group_stack_traces",
        "description": "Extract and group multiline stack traces by exception type and top frame signature.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "render_log_summary",
        "description": "Render a highlighted Markdown diagnostic summary of log levels, top errors, stack traces, and anomaly spikes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
                "bucket_seconds": {"type": "integer", "default": 60},
                "top_n": {"type": "integer", "default": 5, "minimum": 1},
            },
            "required": ["log_text"],
        },
    },
]


def _norm_level(raw: str | None, message: str = "") -> str:
    if raw:
        mapped = LEVEL_ALIASES.get(raw.strip().upper())
        if mapped:
            return mapped
    upper = message.upper()
    if any(tok in upper for tok in ("CRITICAL", "FATAL", "PANIC")):
        return "CRITICAL"
    if any(tok in upper for tok in ("ERROR", "EXCEPTION", "TRACEBACK", "FAILED")):
        return "ERROR"
    if "WARN" in upper:
        return "WARNING"
    return "INFO"


def _normalize_signature(message: str) -> str:
    sig = UUID_RE.sub("<UUID>", message.strip())
    sig = HEX_RE.sub("<HEX>", sig)
    sig = NUM_RE.sub("<N>", sig)
    return sig[:140]


def _parse_timestamp(raw: str | None) -> float | None:
    if not raw:
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text.replace(" ", "T"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.timestamp()
    except ValueError:
        pass
    try:
        now_year = dt.datetime.now(dt.timezone.utc).year
        parsed = dt.datetime.strptime(f"{now_year} {text}", "%Y %b %d %H:%M:%S")
        return parsed.replace(tzinfo=dt.timezone.utc).timestamp()
    except ValueError:
        return None


def parse_log_entries(log_text: str) -> list[dict[str, Any]]:
    """Parse multiline log text (JSONL, syslog, plain) and attach stack traces."""
    if not isinstance(log_text, str):
        raise ValueError("'log_text' must be a string")
    entries: list[dict[str, Any]] = []
    pending_trace: list[str] = []

    def _flush_trace() -> None:
        if not pending_trace:
            return
        block = list(pending_trace)
        pending_trace.clear()
        if entries:
            entries[-1].setdefault("trace_lines", []).extend(block)
            if entries[-1]["level"] not in {"ERROR", "CRITICAL"}:
                entries[-1]["level"] = "ERROR"
        else:
            entries.append(
                {
                    "timestamp": None,
                    "epoch": None,
                    "level": "ERROR",
                    "service": "unknown",
                    "message": block[-1],
                    "format": "trace",
                    "trace_lines": block,
                }
            )

    for raw_line in log_text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            _flush_trace()
            continue

        if pending_trace:
            if line.startswith((" ", "\t")) or TRACE_FRAME_RE.match(line):
                pending_trace.append(line)
                continue
            if EXC_LINE_RE.match(line.strip()):
                pending_trace.append(line.strip())
                _flush_trace()
                continue
            _flush_trace()

        if TRACE_START_RE.match(line.strip()):
            pending_trace.append(line.strip())
            continue

        if line.lstrip().startswith("{"):
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                obj = None
            if isinstance(obj, dict):
                ts = str(obj.get("timestamp") or obj.get("ts") or obj.get("time") or "") or None
                msg = str(obj.get("message") or obj.get("msg") or obj.get("error") or "")
                lvl = _norm_level(str(obj.get("level") or obj.get("severity") or ""), msg)
                svc = str(obj.get("service") or obj.get("logger") or obj.get("source") or "default")
                entry: dict[str, Any] = {
                    "timestamp": ts,
                    "epoch": _parse_timestamp(ts),
                    "level": lvl,
                    "service": svc,
                    "message": msg,
                    "format": "json",
                    "trace_lines": [],
                }
                raw_trace = obj.get("trace") or obj.get("stacktrace")
                if isinstance(raw_trace, str) and raw_trace.strip():
                    entry["trace_lines"] = [t.rstrip() for t in raw_trace.splitlines() if t.strip()]
                entries.append(entry)
                continue

        m_sys = SYSLOG_RE.match(line)
        if m_sys:
            msg = m_sys.group("msg")
            ts = m_sys.group("ts")
            entries.append(
                {
                    "timestamp": ts,
                    "epoch": _parse_timestamp(ts),
                    "level": _norm_level(None, msg),
                    "service": m_sys.group("app"),
                    "message": msg,
                    "format": "syslog",
                    "trace_lines": [],
                }
            )
            continue

        m_plain = PLAIN_TS_RE.match(line)
        if m_plain:
            ts = m_plain.group("ts")
            msg = m_plain.group("msg")
            entries.append(
                {
                    "timestamp": ts,
                    "epoch": _parse_timestamp(ts),
                    "level": _norm_level(m_plain.group("level"), msg),
                    "service": m_plain.group("service") or "default",
                    "message": msg,
                    "format": "plain",
                    "trace_lines": [],
                }
            )
            continue

        m_brk = BRACKET_LEVEL_RE.match(line)
        if m_brk:
            msg = m_brk.group("msg")
            entries.append(
                {
                    "timestamp": None,
                    "epoch": None,
                    "level": _norm_level(m_brk.group("level"), msg),
                    "service": "default",
                    "message": msg,
                    "format": "plain",
                    "trace_lines": [],
                }
            )
            continue

        entries.append(
            {
                "timestamp": None,
                "epoch": None,
                "level": _norm_level(None, line),
                "service": "default",
                "message": line.strip(),
                "format": "plain",
                "trace_lines": [],
            }
        )

    _flush_trace()
    return entries


def group_traces(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group entries carrying stack traces by exception type and normalized frame."""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in entries:
        lines = entry.get("trace_lines") or []
        if not lines:
            continue
        last_line = lines[-1].strip()
        m_exc = EXC_LINE_RE.match(last_line)
        exc_type = m_exc.group("exc") if m_exc else "UnknownException"
        frames = [ln.strip() for ln in lines if TRACE_FRAME_RE.match(ln)]
        top_frame = _normalize_signature(frames[-1]) if frames else "no-frame"
        key = (exc_type, top_frame)
        if key not in groups:
            groups[key] = {
                "exception_type": exc_type,
                "top_frame": top_frame,
                "count": 0,
                "services": set(),
                "sample_error": last_line[:200],
            }
        groups[key]["count"] += 1
        groups[key]["services"].add(entry["service"])

    result = [
        {
            "exception_type": g["exception_type"],
            "top_frame": g["top_frame"],
            "count": g["count"],
            "services": sorted(g["services"]),
            "sample_error": g["sample_error"],
        }
        for g in groups.values()
    ]
    result.sort(key=lambda x: (-x["count"], x["exception_type"]))
    return result


def detect_spikes(
    entries: list[dict[str, Any]],
    bucket_seconds: int = 60,
    z_threshold: float = 1.5,
    min_spike_errors: int = 3,
) -> list[dict[str, Any]]:
    """Detect error-count spikes across fixed-width time buckets."""
    if bucket_seconds < 1:
        raise ValueError("bucket_seconds must be >= 1")
    buckets: dict[int, int] = defaultdict(int)
    for entry in entries:
        epoch = entry.get("epoch")
        if epoch is None:
            continue
        bucket = int(epoch // bucket_seconds) * bucket_seconds
        if entry["level"] in {"ERROR", "CRITICAL"}:
            buckets[bucket] += 1
        else:
            buckets.setdefault(bucket, 0)
    if not buckets:
        return []
    values = list(buckets.values())
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    stdev = math.sqrt(variance)
    cutoff = max(float(min_spike_errors), mean + z_threshold * stdev)

    spikes: list[dict[str, Any]] = []
    for bucket_ts, count in sorted(buckets.items()):
        if count >= cutoff and count >= min_spike_errors:
            iso = dt.datetime.fromtimestamp(bucket_ts, tz=dt.timezone.utc).isoformat().replace("+00:00", "Z")
            z_score = round((count - mean) / stdev, 2) if stdev > 0 else 0.0
            spikes.append(
                {
                    "bucket_start": iso,
                    "error_count": count,
                    "baseline_mean": round(mean, 2),
                    "z_score": z_score,
                }
            )
    return spikes


def analyze_logs(
    log_text: str,
    bucket_seconds: int = 60,
    z_threshold: float = 1.5,
    min_spike_errors: int = 3,
    top_n: int = 5,
) -> dict[str, Any]:
    """Run full parsing, frequency stats, stack-trace grouping, and spike detection."""
    entries = parse_log_entries(log_text)
    level_counts: Counter[str] = Counter(e["level"] for e in entries)
    format_counts: Counter[str] = Counter(e["format"] for e in entries)
    service_counts: Counter[str] = Counter(e["service"] for e in entries)
    error_sigs: Counter[str] = Counter(
        _normalize_signature(e["message"]) for e in entries if e["level"] in {"ERROR", "CRITICAL"}
    )
    traces = group_traces(entries)
    spikes = detect_spikes(entries, bucket_seconds=bucket_seconds, z_threshold=z_threshold, min_spike_errors=min_spike_errors)
    error_total = level_counts["ERROR"] + level_counts["CRITICAL"]
    error_rate = round(error_total / len(entries), 4) if entries else 0.0

    return {
        "total_entries": len(entries),
        "error_rate": error_rate,
        "level_counts": dict(level_counts),
        "format_counts": dict(format_counts),
        "top_services": [{"service": k, "count": v} for k, v in service_counts.most_common(top_n)],
        "top_errors": [{"signature": k, "count": v} for k, v in error_sigs.most_common(top_n)],
        "stack_trace_groups": traces,
        "anomaly_spikes": spikes,
    }


def render_summary(log_text: str, bucket_seconds: int = 60, top_n: int = 5) -> dict[str, Any]:
    """Render a highlighted Markdown diagnostic summary of a log stream."""
    report = analyze_logs(log_text, bucket_seconds=bucket_seconds, top_n=top_n)
    lines = [
        "# Log Stream Diagnostic Summary",
        "",
        f"- **Total Entries**: {report['total_entries']}",
        f"- **Error Rate**: {report['error_rate'] * 100:.1f}%",
        "",
        "## Level Breakdown",
    ]
    for level in ("CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"):
        cnt = report["level_counts"].get(level, 0)
        if cnt:
            lines.append(f"- `{LEVEL_BADGES[level]}` **{level}**: {cnt}")
    if report["top_errors"]:
        lines.extend(["", "## Top Error Signatures"])
        for item in report["top_errors"]:
            lines.append(f"- ({item['count']}x) `{item['signature']}`")
    if report["stack_trace_groups"]:
        lines.extend(["", "## Grouped Stack Traces"])
        for grp in report["stack_trace_groups"]:
            lines.append(f"- **{grp['exception_type']}** ({grp['count']}x) in `{', '.join(grp['services'])}` — `{grp['top_frame']}`")
    if report["anomaly_spikes"]:
        lines.extend(["", "## Anomaly Spikes"])
        for sp in report["anomaly_spikes"]:
            lines.append(f"- `{sp['bucket_start']}`: **{sp['error_count']} errors** (baseline={sp['baseline_mean']}, z={sp['z_score']})")
    return {"markdown": "\n".join(lines), "metrics": report}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured response."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "analyze_log_stream":
            if "log_text" not in args:
                return {"ok": False, "error": "Missing required argument: log_text"}
            return {
                "ok": True,
                "result": analyze_logs(
                    log_text=args["log_text"],
                    bucket_seconds=int(args.get("bucket_seconds", 60)),
                    z_threshold=float(args.get("z_threshold", 1.5)),
                    min_spike_errors=int(args.get("min_spike_errors", 3)),
                ),
            }
        if tool_name == "group_stack_traces":
            if "log_text" not in args:
                return {"ok": False, "error": "Missing required argument: log_text"}
            entries = parse_log_entries(args["log_text"])
            groups = group_traces(entries)
            return {"ok": True, "result": {"group_count": len(groups), "groups": groups}}
        if tool_name == "render_log_summary":
            if "log_text" not in args:
                return {"ok": False, "error": "Missing required argument: log_text"}
            return {
                "ok": True,
                "result": render_summary(
                    log_text=args["log_text"],
                    bucket_seconds=int(args.get("bucket_seconds", 60)),
                    top_n=int(args.get("top_n", 5)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Log Stream Analyzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 2
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
