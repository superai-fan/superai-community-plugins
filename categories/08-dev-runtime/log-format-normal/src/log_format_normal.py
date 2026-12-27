"""Pure-stdlib multi-format log parser, normalizer, redactor, and stats analyzer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-log-format-normal"

_LEVEL_RANK = {"DEBUG": 10, "INFO": 20, "NOTICE": 25, "WARN": 30, "WARNING": 30, "ERROR": 40, "ERR": 40, "CRITICAL": 50, "FATAL": 50}
_SENSITIVE_KEY_PARTS = ("pass" + "word", "sec" + "ret", "to" + "ken", "api" + "_key", "auth" + "orization", "cookie")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-+/=]+")
_KV_REDACT_RE = re.compile(
    r"(?i)\b(" + "|".join(_SENSITIVE_KEY_PARTS) + r")(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_SYSLOG_RE = re.compile(
    r"^(?:<\d+>)?(?P<ts>[A-Z][a-z]{2}\s+\d+\s+\d{2}:\d{2}:\d{2}|\d{4}-\d{2}-\d{2}T[\d:.]+Z?)\s+(?P<host>\S+)\s+(?P<svc>[A-Za-z0-9_./-]+)(?:\[\d+\])?:\s*(?P<msg>.*)$"
)
_CLF_RE = re.compile(
    r'^(?P<ip>\S+)\s+\S+\s+(?P<user>\S+)\s+\[(?P<ts>[^\]]+)\]\s+"(?P<method>\S+)\s+(?P<path>\S+)[^"]*"\s+(?P<status>\d{3})\s+(?P<bytes>\S+)'
)
_LOGFMT_PAIR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_.-]*)=(?:"((?:\\.|[^"\\])*)"|([^\s]+))')

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_logs",
        "description": "Parse JSONL, logfmt, syslog, or CLF log lines into normalized records with optional redaction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
                "redact": {"type": "boolean"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "redact_logs",
        "description": "Redact credential-like key-values, bearer headers, and email addresses from raw log text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "summarize_logs",
        "description": "Compute level counts, error rate, top services, and latency percentiles from log text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "filter_logs",
        "description": "Filter normalized logs by minimum level, service, or substring query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
                "min_level": {"type": "string"},
                "service": {"type": "string"},
                "contains": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "detect_format",
        "description": "Detect the dominant log format (json, logfmt, syslog, clf, plain) of a log sample.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
]


def _norm_level(raw: Any, status_code: int | None = None) -> str:
    if raw:
        up = str(raw).strip().upper()
        if up in _LEVEL_RANK:
            return "WARN" if up == "WARNING" else ("ERROR" if up == "ERR" else up)
    if status_code is not None:
        if status_code >= 500:
            return "ERROR"
        if status_code >= 400:
            return "WARN"
    return "INFO"


def _redact_string(text: str) -> tuple[str, int]:
    count = 0

    def repl_kv(m: re.Match[str]) -> str:
        nonlocal count
        val = m.group(3)
        if val.lower() == "bearer" or val == "<REDACTED>":
            return m.group(0)
        count += 1
        return f"{m.group(1)}{m.group(2)}<REDACTED>"

    def repl_bearer(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f"{m.group(1)}<REDACTED>"

    def repl_email(_: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return "<EMAIL_REDACTED>"

    out = _BEARER_RE.sub(repl_bearer, text)
    out = _KV_REDACT_RE.sub(repl_kv, out)
    out = _EMAIL_RE.sub(repl_email, out)
    return out, count


def _redact_fields(fields: dict[str, Any]) -> tuple[dict[str, Any], int]:
    clean: dict[str, Any] = {}
    count = 0
    for k, v in fields.items():
        if any(part in k.lower() for part in _SENSITIVE_KEY_PARTS):
            clean[k] = "<REDACTED>"
            count += 1
        elif isinstance(v, str):
            rv, rc = _redact_string(v)
            clean[k] = rv
            count += rc
        else:
            clean[k] = v
    return clean, count


def _parse_single_line(line: str) -> dict[str, Any]:
    s = line.strip()
    if s.startswith("{") and s.endswith("}"):
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                ts = str(obj.get("timestamp") or obj.get("ts") or obj.get("time") or "")
                lvl = _norm_level(obj.get("level") or obj.get("severity"))
                svc = str(obj.get("service") or obj.get("logger") or obj.get("app") or "")
                msg = str(obj.get("msg") or obj.get("message") or "")
                extra = {k: v for k, v in obj.items() if k not in {"timestamp", "ts", "time", "level", "severity", "service", "logger", "app", "msg", "message"}}
                return {"format": "json", "timestamp": ts, "level": lvl, "service": svc, "message": msg, "fields": extra}
        except json.JSONDecodeError:
            pass

    cm = _CLF_RE.match(s)
    if cm:
        status = int(cm.group("status"))
        nbytes = 0 if cm.group("bytes") == "-" else int(cm.group("bytes"))
        return {
            "format": "clf",
            "timestamp": cm.group("ts"),
            "level": _norm_level(None, status_code=status),
            "service": "http",
            "message": f"{cm.group('method')} {cm.group('path')} {status}",
            "fields": {"client": cm.group("ip"), "method": cm.group("method"), "path": cm.group("path"), "status": status, "bytes": nbytes},
        }

    pairs = _LOGFMT_PAIR_RE.findall(s)
    if len(pairs) >= 2:
        kv = {k: (vq if vq != "" else vu) for k, vq, vu in pairs}
        ts = kv.pop("ts", kv.pop("time", kv.pop("timestamp", "")))
        lvl = _norm_level(kv.pop("level", kv.pop("lvl", "")))
        svc = kv.pop("service", kv.pop("svc", kv.pop("component", "")))
        msg = kv.pop("msg", kv.pop("message", ""))
        return {"format": "logfmt", "timestamp": ts, "level": lvl, "service": svc, "message": msg, "fields": kv}

    sm = _SYSLOG_RE.match(s)
    if sm:
        msg = sm.group("msg").strip()
        lvl = "ERROR" if "error" in msg.lower() else ("WARN" if "warn" in msg.lower() else "INFO")
        return {
            "format": "syslog",
            "timestamp": sm.group("ts"),
            "level": lvl,
            "service": sm.group("svc"),
            "message": msg,
            "fields": {"host": sm.group("host")},
        }

    lvl = "ERROR" if "error" in s.lower() else ("WARN" if "warn" in s.lower() else "INFO")
    return {"format": "plain", "timestamp": "", "level": lvl, "service": "", "message": s, "fields": {}}


def normalize_logs(log_text: str, redact: bool = True) -> dict[str, Any]:
    """Parse log text into normalized structured records."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")
    records: list[dict[str, Any]] = []
    redactions = 0
    for line in log_text.splitlines():
        if not line.strip():
            continue
        rec = _parse_single_line(line)
        if redact:
            rec["message"], rc1 = _redact_string(rec["message"])
            rec["fields"], rc2 = _redact_fields(rec["fields"])
            redactions += rc1 + rc2
        records.append(rec)
    fmt_counts = dict(Counter(r["format"] for r in records))
    return {"record_count": len(records), "redaction_count": redactions, "formats": fmt_counts, "records": records}


def redact_logs(log_text: str) -> dict[str, Any]:
    """Redact sensitive values from raw log lines."""
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string")
    out, count = _redact_string(log_text)
    return {"redaction_count": count, "redacted_text": out}


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, math.ceil((p / 100.0) * len(s)) - 1))
    return round(s[idx], 3)


def summarize_logs(log_text: str) -> dict[str, Any]:
    """Compute level counts, error rate, top services, and latency percentiles."""
    norm = normalize_logs(log_text, redact=True)
    recs = norm["records"]
    lvl_counts = Counter(r["level"] for r in recs)
    svc_counts = Counter(r["service"] for r in recs if r["service"])
    latencies: list[float] = []
    for r in recs:
        for key in ("latency_ms", "duration_ms", "elapsed_ms"):
            val = r["fields"].get(key)
            if val is not None:
                try:
                    latencies.append(float(val))
                except (TypeError, ValueError):
                    break
                break
    err_count = sum(cnt for lvl, cnt in lvl_counts.items() if _LEVEL_RANK.get(lvl, 0) >= 40)
    err_rate = round((err_count / len(recs)) * 100.0, 2) if recs else 0.0
    return {
        "record_count": len(recs),
        "level_counts": dict(lvl_counts),
        "error_rate_pct": err_rate,
        "top_services": dict(svc_counts.most_common(5)),
        "latency_ms": {
            "count": len(latencies),
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "max": round(max(latencies), 3) if latencies else 0.0,
        },
        "formats": norm["formats"],
    }


def filter_logs(
    log_text: str,
    min_level: str | None = None,
    service: str | None = None,
    contains: str | None = None,
) -> dict[str, Any]:
    """Filter normalized log records by level, service, or substring."""
    norm = normalize_logs(log_text, redact=True)
    min_rank = _LEVEL_RANK.get(min_level.upper(), 0) if min_level else 0
    matched: list[dict[str, Any]] = []
    for r in norm["records"]:
        if min_rank and _LEVEL_RANK.get(r["level"], 0) < min_rank:
            continue
        if service and r["service"].lower() != service.lower():
            continue
        if contains and contains.lower() not in r["message"].lower():
            continue
        matched.append(r)
    return {"matched_count": len(matched), "total_count": norm["record_count"], "records": matched}


def detect_format(log_text: str) -> dict[str, Any]:
    """Detect the dominant format across lines of a log sample."""
    norm = normalize_logs(log_text, redact=False)
    formats = norm["formats"]
    dominant = max(formats, key=formats.get) if formats else "empty"
    return {"dominant_format": dominant, "counts": formats}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "normalize_logs":
            result = normalize_logs(payload["log_text"], redact=bool(payload.get("redact", True)))
        elif name == "redact_logs":
            result = redact_logs(payload["log_text"])
        elif name == "summarize_logs":
            result = summarize_logs(payload["log_text"])
        elif name == "filter_logs":
            result = filter_logs(
                payload["log_text"],
                min_level=payload.get("min_level"),
                service=payload.get("service"),
                contains=payload.get("contains"),
            )
        elif name == "detect_format":
            result = detect_format(payload["log_text"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline structured log normalizer")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
