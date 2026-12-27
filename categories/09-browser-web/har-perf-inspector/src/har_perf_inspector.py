"""Pure-stdlib offline HTTP Archive (HAR 1.2) performance analyzer."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import math
import re
import sys
from typing import Any
from urllib.parse import urlsplit

PLUGIN_ID = "superai-har-perf-inspector"

_TIMING_PHASES: tuple[str, ...] = ("blocked", "dns", "connect", "ssl", "send", "wait", "receive")
_STATIC_CATEGORIES: frozenset[str] = frozenset({"script", "stylesheet", "image", "font"})
_COMPRESSIBLE_PREFIXES: tuple[str, ...] = ("text/",)
_COMPRESSIBLE_EXACT: frozenset[str] = frozenset({
    "application/javascript",
    "application/x-javascript",
    "application/json",
    "application/xml",
    "application/xhtml+xml",
    "image/svg+xml",
})
_MAX_AGE_RE = re.compile(r"max-age\s*=\s*(\d+)", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_har_summary",
        "description": "Parse a HAR 1.2 object or JSON string and return resource, status, and timing summaries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "har": {"description": "HAR 1.2 document as a JSON object or raw JSON string."},
            },
            "required": ["har"],
        },
    },
    {
        "name": "build_waterfall",
        "description": "Compute normalized timing waterfall offsets and phase segments from HAR 1.2 entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "har": {"description": "HAR 1.2 document as a JSON object or raw JSON string."},
                "sort_by": {"type": "string", "enum": ["start", "duration", "ttfb", "size"]},
                "min_duration_ms": {"type": "number"},
                "limit": {"type": "integer"},
            },
            "required": ["har"],
        },
    },
    {
        "name": "audit_har_performance",
        "description": "Audit HAR 1.2 capture for slow TTFB, large payloads, duplicates, uncached or uncompressed assets, and render blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "har": {"description": "HAR 1.2 document as a JSON object or raw JSON string."},
                "slow_ttfb_ms": {"type": "number"},
                "large_payload_bytes": {"type": "integer"},
                "min_compression_bytes": {"type": "integer"},
                "min_cache_max_age": {"type": "integer"},
            },
            "required": ["har"],
        },
    },
    {
        "name": "find_slowest_requests",
        "description": "Rank the slowest or largest requests from a HAR 1.2 capture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "har": {"description": "HAR 1.2 document as a JSON object or raw JSON string."},
                "metric": {"type": "string", "enum": ["duration", "ttfb", "transfer_bytes", "body_bytes"]},
                "limit": {"type": "integer"},
            },
            "required": ["har"],
        },
    },
    {
        "name": "diff_har_captures",
        "description": "Compare baseline and candidate HAR 1.2 captures to detect performance regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"description": "Baseline HAR 1.2 object or JSON string."},
                "candidate": {"description": "Candidate HAR 1.2 object or JSON string."},
                "regression_threshold_pct": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _load_har(har_input: Any) -> dict[str, Any]:
    """Validate and normalize a HAR 1.2 input document."""
    if isinstance(har_input, str):
        try:
            data = json.loads(har_input)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid HAR JSON: {exc}") from exc
    elif isinstance(har_input, dict):
        data = har_input
    else:
        raise ValueError("har must be a JSON object or JSON string")

    log = data.get("log")
    if not isinstance(log, dict):
        raise ValueError("HAR document must contain a 'log' object")
    entries = log.get("entries", [])
    if not isinstance(entries, list):
        raise ValueError("HAR log.entries must be a list")
    return log


def _nonneg_float(value: Any) -> float:
    """Convert a HAR numeric field to a non-negative float (treating -1/None as 0)."""
    if isinstance(value, bool) or value is None:
        return 0.0
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(num) or math.isinf(num) or num < 0.0:
        return 0.0
    return num


def _nonneg_int(value: Any) -> int:
    """Convert a HAR byte-size field to a non-negative int."""
    return int(round(_nonneg_float(value)))


def _parse_iso_ms(ts: Any) -> float | None:
    """Parse an ISO-8601 timestamp string into epoch milliseconds."""
    if not isinstance(ts, str) or not ts.strip():
        return None
    raw = ts.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp() * 1000.0


def _header_map(headers: Any) -> dict[str, str]:
    """Flatten HAR header name/value pairs into a lowercase lookup dict."""
    result: dict[str, str] = {}
    if not isinstance(headers, list):
        return result
    for item in headers:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip().lower()
        val = str(item.get("value", "")).strip()
        if not name:
            continue
        if name in result:
            result[name] = f"{result[name]}, {val}"
        else:
            result[name] = val
    return result


def _clean_mime(mime: Any) -> str:
    """Strip charset/parameters from a MIME type string."""
    if not isinstance(mime, str):
        return "unknown"
    cleaned = mime.split(";", 1)[0].strip().lower()
    return cleaned or "unknown"


def _resource_category(mime: str, url: str) -> str:
    """Classify a request into a high-level resource category."""
    if mime in ("text/html", "application/xhtml+xml"):
        return "document"
    if "javascript" in mime or mime in ("application/ecmascript", "text/ecmascript"):
        return "script"
    if mime == "text/css":
        return "stylesheet"
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("font/") or "font" in mime or mime in ("application/vnd.ms-fontobject",):
        return "font"
    if mime in ("application/json", "application/xml", "text/xml", "application/graphql"):
        return "xhr_fetch"
    if mime.startswith("video/") or mime.startswith("audio/"):
        return "media"
    path = urlsplit(url).path.lower()
    if path.endswith(".js") or path.endswith(".mjs"):
        return "script"
    if path.endswith(".css"):
        return "stylesheet"
    if path.endswith((".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".svg", ".ico")):
        return "image"
    if path.endswith((".woff", ".woff2", ".ttf", ".otf", ".eot")):
        return "font"
    return "other"


def _is_compressible(mime: str) -> bool:
    """Return True if the MIME type normally benefits from HTTP compression."""
    if mime in _COMPRESSIBLE_EXACT:
        return True
    return any(mime.startswith(prefix) for prefix in _COMPRESSIBLE_PREFIXES)


def _transfer_size(response: dict[str, Any], content: dict[str, Any]) -> int:
    """Estimate actual wire transfer bytes for a HAR response."""
    transfer = response.get("_transferSize")
    if transfer is not None and _nonneg_int(transfer) > 0:
        return _nonneg_int(transfer)
    body_size = _nonneg_int(response.get("bodySize"))
    header_size = _nonneg_int(response.get("headersSize"))
    if body_size > 0 or header_size > 0:
        return body_size + header_size
    return _nonneg_int(content.get("size"))


def _percentile(values: list[float], pct: float) -> float:
    """Compute a linear-interpolated percentile over a list of numbers."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return round(ordered[lo], 2)
    weight = rank - lo
    return round(ordered[lo] * (1.0 - weight) + ordered[hi] * weight, 2)


def _extract_entries(log: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Normalize HAR entries and page load timings."""
    raw_entries = log.get("entries", [])
    pages = log.get("pages", [])
    page_timings: dict[str, float] = {"on_content_load_ms": 0.0, "on_load_ms": 0.0}
    if isinstance(pages, list) and pages and isinstance(pages[0], dict):
        pt = pages[0].get("pageTimings")
        if isinstance(pt, dict):
            page_timings["on_content_load_ms"] = round(_nonneg_float(pt.get("onContentLoad")), 2)
            page_timings["on_load_ms"] = round(_nonneg_float(pt.get("onLoad")), 2)

    normalized: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_entries):
        if not isinstance(entry, dict):
            continue
        req = entry.get("request") if isinstance(entry.get("request"), dict) else {}
        resp = entry.get("response") if isinstance(entry.get("response"), dict) else {}
        content = resp.get("content") if isinstance(resp.get("content"), dict) else {}
        raw_timings = entry.get("timings") if isinstance(entry.get("timings"), dict) else {}

        url = str(req.get("url", "")).strip()
        method = str(req.get("method", "GET")).upper()
        status = int(resp.get("status", 0) or 0) if not isinstance(resp.get("status"), bool) else 0
        headers = _header_map(resp.get("headers"))
        mime = _clean_mime(content.get("mimeType") or headers.get("content-type", ""))
        category = _resource_category(mime, url)
        transfer_bytes = _transfer_size(resp, content)
        body_bytes = _nonneg_int(content.get("size"))
        if body_bytes == 0:
            body_bytes = _nonneg_int(resp.get("bodySize"))

        timings: dict[str, float] = {phase: round(_nonneg_float(raw_timings.get(phase)), 2) for phase in _TIMING_PHASES}
        phase_sum = sum(timings[p] for p in _TIMING_PHASES if p != "ssl")
        duration = _nonneg_float(entry.get("time"))
        if duration <= 0.0:
            duration = phase_sum

        parsed_url = urlsplit(url)
        host = parsed_url.netloc.lower() or "unknown"
        start_ms = _parse_iso_ms(entry.get("startedDateTime"))

        normalized.append({
            "index": idx,
            "method": method,
            "url": url,
            "host": host,
            "status": status,
            "mime_type": mime,
            "category": category,
            "transfer_bytes": transfer_bytes,
            "body_bytes": body_bytes,
            "duration_ms": round(duration, 2),
            "timings": timings,
            "headers": headers,
            "redirect_url": str(resp.get("redirectURL", "")).strip(),
            "start_epoch_ms": start_ms,
            "resource_type": str(entry.get("_resourceType", "")).strip().lower(),
            "priority": str(entry.get("_priority", "")).strip().lower(),
            "initiator": entry.get("_initiator") if isinstance(entry.get("_initiator"), dict) else {},
        })
    return normalized, page_timings


def _status_class(status: int) -> str:
    if 100 <= status < 600:
        return f"{status // 100}xx"
    return "0xx"


def parse_har_summary(har: Any) -> dict[str, Any]:
    """Summarize HAR 1.2 entries, resource breakdowns, statuses, and timings."""
    log = _load_har(har)
    entries, page_timings = _extract_entries(log)

    by_category: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "transfer_bytes": 0, "body_bytes": 0, "duration_ms": 0.0})
    status_counts: Counter[str] = Counter()
    hosts: Counter[str] = Counter()
    phase_totals: dict[str, float] = {phase: 0.0 for phase in _TIMING_PHASES}
    durations: list[float] = []
    ttfb_values: list[float] = []
    failed: list[dict[str, Any]] = []

    total_transfer = 0
    total_body = 0
    for item in entries:
        cat = item["category"]
        by_category[cat]["count"] += 1
        by_category[cat]["transfer_bytes"] += item["transfer_bytes"]
        by_category[cat]["body_bytes"] += item["body_bytes"]
        by_category[cat]["duration_ms"] = round(by_category[cat]["duration_ms"] + item["duration_ms"], 2)
        total_transfer += item["transfer_bytes"]
        total_body += item["body_bytes"]
        status_counts[_status_class(item["status"])] += 1
        hosts[item["host"]] += 1
        durations.append(item["duration_ms"])
        ttfb_values.append(item["timings"]["wait"])
        for phase in _TIMING_PHASES:
            phase_totals[phase] = round(phase_totals[phase] + item["timings"][phase], 2)
        if item["status"] == 0 or item["status"] >= 400:
            failed.append({"index": item["index"], "url": item["url"], "status": item["status"], "method": item["method"]})

    breakdown = []
    for cat, stats in sorted(by_category.items(), key=lambda kv: (-kv[1]["transfer_bytes"], kv[0])):
        share = round((stats["transfer_bytes"] / total_transfer) * 100.0, 2) if total_transfer else 0.0
        breakdown.append({"category": cat, **stats, "transfer_share_pct": share})

    return {
        "har_version": str(log.get("version", "1.2")),
        "entry_count": len(entries),
        "unique_hosts": len(hosts),
        "top_hosts": [{"host": h, "requests": c} for h, c in hosts.most_common(10)],
        "total_transfer_bytes": total_transfer,
        "total_body_bytes": total_body,
        "status_classes": dict(sorted(status_counts.items())),
        "error_count": len(failed),
        "failed_requests": failed[:20],
        "latency_ms": {
            "avg": round(sum(durations) / len(durations), 2) if durations else 0.0,
            "p50": _percentile(durations, 50.0),
            "p95": _percentile(durations, 95.0),
            "max": round(max(durations), 2) if durations else 0.0,
        },
        "ttfb_ms": {
            "avg": round(sum(ttfb_values) / len(ttfb_values), 2) if ttfb_values else 0.0,
            "p50": _percentile(ttfb_values, 50.0),
            "p95": _percentile(ttfb_values, 95.0),
            "max": round(max(ttfb_values), 2) if ttfb_values else 0.0,
        },
        "phase_totals_ms": phase_totals,
        "page_timings": page_timings,
        "mime_breakdown": breakdown,
    }


def build_waterfall(
    har: Any,
    sort_by: str = "start",
    min_duration_ms: float = 0.0,
    limit: int = 50,
) -> dict[str, Any]:
    """Build normalized waterfall segments across all entries."""
    if sort_by not in ("start", "duration", "ttfb", "size"):
        raise ValueError("sort_by must be one of: start, duration, ttfb, size")
    if limit <= 0:
        raise ValueError("limit must be positive")
    log = _load_har(har)
    entries, _ = _extract_entries(log)

    valid_starts = [e["start_epoch_ms"] for e in entries if e["start_epoch_ms"] is not None]
    origin_ms = min(valid_starts) if valid_starts else 0.0
    synthetic_cursor = 0.0
    rows: list[dict[str, Any]] = []
    max_end = 0.0

    for item in entries:
        if item["start_epoch_ms"] is not None and valid_starts:
            start_offset = round(max(0.0, item["start_epoch_ms"] - origin_ms), 2)
        else:
            start_offset = round(synthetic_cursor, 2)
            synthetic_cursor += item["duration_ms"]
        end_offset = round(start_offset + item["duration_ms"], 2)
        if end_offset > max_end:
            max_end = end_offset
        if item["duration_ms"] < min_duration_ms:
            continue

        segments: list[dict[str, Any]] = []
        cursor = start_offset
        for phase in ("blocked", "dns", "connect", "send", "wait", "receive"):
            dur = item["timings"][phase]
            if dur <= 0.0:
                continue
            seg: dict[str, Any] = {
                "phase": phase,
                "start_ms": round(cursor, 2),
                "duration_ms": dur,
            }
            if phase == "connect" and item["timings"]["ssl"] > 0.0:
                seg["tls_ms"] = item["timings"]["ssl"]
            segments.append(seg)
            cursor = round(cursor + dur, 2)

        rows.append({
            "index": item["index"],
            "method": item["method"],
            "url": item["url"],
            "status": item["status"],
            "category": item["category"],
            "start_ms": start_offset,
            "end_ms": end_offset,
            "duration_ms": item["duration_ms"],
            "ttfb_ms": item["timings"]["wait"],
            "transfer_bytes": item["transfer_bytes"],
            "segments": segments,
        })

    key_map = {
        "start": lambda r: (r["start_ms"], r["index"]),
        "duration": lambda r: (-r["duration_ms"], r["index"]),
        "ttfb": lambda r: (-r["ttfb_ms"], r["index"]),
        "size": lambda r: (-r["transfer_bytes"], r["index"]),
    }
    rows.sort(key=key_map[sort_by])
    sliced = rows[:limit]
    critical = max(rows, key=lambda r: r["end_ms"]) if rows else None

    return {
        "total_entries": len(entries),
        "returned_entries": len(sliced),
        "total_span_ms": round(max_end, 2),
        "critical_path_end": {"url": critical["url"], "end_ms": critical["end_ms"]} if critical else None,
        "waterfall": sliced,
    }


def _check_cache_issue(item: dict[str, Any], min_cache_max_age: int) -> str | None:
    """Return a cache issue description for static assets, or None if well-cached."""
    if item["category"] not in _STATIC_CATEGORIES or item["status"] >= 400 or item["status"] == 0:
        return None
    cc = item["headers"].get("cache-control", "").lower()
    if not cc:
        if "expires" in item["headers"]:
            return None
        return "missing_cache_control"
    if "no-store" in cc or "no-cache" in cc:
        return "cache_disabled"
    match = _MAX_AGE_RE.search(cc)
    if match:
        max_age = int(match.group(1))
        if max_age < min_cache_max_age:
            return f"short_max_age_{max_age}s"
        return None
    return "no_max_age"


def audit_har_performance(
    har: Any,
    slow_ttfb_ms: float = 600.0,
    large_payload_bytes: int = 250_000,
    min_compression_bytes: int = 1024,
    min_cache_max_age: int = 3600,
) -> dict[str, Any]:
    """Audit a HAR 1.2 capture and produce findings, score, and grade."""
    log = _load_har(har)
    entries, page_timings = _extract_entries(log)
    valid_starts = [e["start_epoch_ms"] for e in entries if e["start_epoch_ms"] is not None]
    origin_ms = min(valid_starts) if valid_starts else 0.0
    dcl_ms = page_timings["on_content_load_ms"]

    slow_ttfb: list[dict[str, Any]] = []
    large_payloads: list[dict[str, Any]] = []
    uncached_assets: list[dict[str, Any]] = []
    uncompressed_assets: list[dict[str, Any]] = []
    render_blocking: list[dict[str, Any]] = []
    redirects: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    seen_requests: dict[tuple[str, str], list[int]] = defaultdict(list)

    for item in entries:
        url = item["url"]
        wait_ms = item["timings"]["wait"]
        if wait_ms >= slow_ttfb_ms:
            slow_ttfb.append({"index": item["index"], "url": url, "ttfb_ms": wait_ms, "duration_ms": item["duration_ms"]})
        if item["transfer_bytes"] >= large_payload_bytes or item["body_bytes"] >= large_payload_bytes:
            large_payloads.append({
                "index": item["index"],
                "url": url,
                "category": item["category"],
                "transfer_bytes": item["transfer_bytes"],
                "body_bytes": item["body_bytes"],
            })

        cache_issue = _check_cache_issue(item, min_cache_max_age)
        if cache_issue:
            uncached_assets.append({"index": item["index"], "url": url, "category": item["category"], "issue": cache_issue})

        encoding = item["headers"].get("content-encoding", "").lower()
        if (
            _is_compressible(item["mime_type"])
            and item["body_bytes"] >= min_compression_bytes
            and not any(tok in encoding for tok in ("gzip", "br", "deflate", "zstd"))
            and item["status"] in (200, 203, 206)
        ):
            uncompressed_assets.append({
                "index": item["index"],
                "url": url,
                "mime_type": item["mime_type"],
                "body_bytes": item["body_bytes"],
            })

        if item["category"] in ("script", "stylesheet") and item["status"] < 400:
            offset_ms = (item["start_epoch_ms"] - origin_ms) if (item["start_epoch_ms"] is not None and valid_starts) else 0.0
            before_dcl = dcl_ms > 0.0 and offset_ms < dcl_ms
            high_prio = item["priority"] in ("high", "veryhigh")
            if before_dcl or (dcl_ms == 0.0 and high_prio):
                render_blocking.append({
                    "index": item["index"],
                    "url": url,
                    "category": item["category"],
                    "start_offset_ms": round(max(0.0, offset_ms), 2),
                    "duration_ms": item["duration_ms"],
                })

        if 300 <= item["status"] < 400:
            redirects.append({"index": item["index"], "url": url, "status": item["status"], "redirect_url": item["redirect_url"]})
        if item["status"] == 0 or item["status"] >= 400:
            errors.append({"index": item["index"], "url": url, "status": item["status"]})

        seen_requests[(item["method"], url)].append(item["index"])

    duplicates = [
        {"method": method, "url": url, "count": len(indices), "indices": indices}
        for (method, url), indices in sorted(seen_requests.items())
        if len(indices) > 1
    ]

    penalty = (
        min(25, len(slow_ttfb) * 8)
        + min(20, len(large_payloads) * 7)
        + min(15, len(duplicates) * 5)
        + min(15, len(uncached_assets) * 3)
        + min(10, len(uncompressed_assets) * 4)
        + min(10, len(render_blocking) * 3)
        + min(10, len(redirects) * 3)
        + min(20, len(errors) * 10)
    )
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"

    recommendations: list[str] = []
    if slow_ttfb:
        recommendations.append("Optimize backend latency, database queries, or add edge caching to lower TTFB.")
    if large_payloads:
        recommendations.append("Split bundles, minify scripts, or convert oversized images to WebP/AVIF.")
    if duplicates:
        recommendations.append("Deduplicate repeated requests via client-side caching or request coalescing.")
    if uncached_assets:
        recommendations.append("Set Cache-Control with immutable/long max-age on versioned static assets.")
    if uncompressed_assets:
        recommendations.append("Enable Brotli or gzip compression for text-based responses.")
    if render_blocking:
        recommendations.append("Defer non-critical scripts and inline critical CSS to reduce render blocking.")
    if redirects:
        recommendations.append("Update links to final URLs to avoid extra redirect round trips.")
    if errors:
        recommendations.append("Resolve failed or 4xx/5xx requests degrading user experience.")

    return {
        "entry_count": len(entries),
        "score": score,
        "grade": grade,
        "findings": {
            "slow_ttfb": slow_ttfb,
            "large_payloads": large_payloads,
            "duplicate_requests": duplicates,
            "uncached_assets": uncached_assets,
            "uncompressed_assets": uncompressed_assets,
            "render_blocking": render_blocking,
            "redirects": redirects,
            "errors": errors,
        },
        "finding_counts": {
            "slow_ttfb": len(slow_ttfb),
            "large_payloads": len(large_payloads),
            "duplicate_requests": len(duplicates),
            "uncached_assets": len(uncached_assets),
            "uncompressed_assets": len(uncompressed_assets),
            "render_blocking": len(render_blocking),
            "redirects": len(redirects),
            "errors": len(errors),
        },
        "recommendations": recommendations,
    }


def find_slowest_requests(har: Any, metric: str = "duration", limit: int = 10) -> dict[str, Any]:
    """Rank top N requests by duration, TTFB, transfer size, or body size."""
    if metric not in ("duration", "ttfb", "transfer_bytes", "body_bytes"):
        raise ValueError("metric must be one of: duration, ttfb, transfer_bytes, body_bytes")
    if limit <= 0:
        raise ValueError("limit must be positive")
    log = _load_har(har)
    entries, _ = _extract_entries(log)

    def _val(item: dict[str, Any]) -> float:
        if metric == "duration":
            return item["duration_ms"]
        if metric == "ttfb":
            return item["timings"]["wait"]
        if metric == "transfer_bytes":
            return float(item["transfer_bytes"])
        return float(item["body_bytes"])

    ranked = sorted(entries, key=lambda e: (-_val(e), e["index"]))[:limit]
    return {
        "metric": metric,
        "total_entries": len(entries),
        "top_requests": [
            {
                "index": e["index"],
                "method": e["method"],
                "url": e["url"],
                "host": e["host"],
                "status": e["status"],
                "category": e["category"],
                "duration_ms": e["duration_ms"],
                "ttfb_ms": e["timings"]["wait"],
                "transfer_bytes": e["transfer_bytes"],
                "body_bytes": e["body_bytes"],
            }
            for e in ranked
        ],
    }


def diff_har_captures(
    baseline: Any,
    candidate: Any,
    regression_threshold_pct: float = 15.0,
) -> dict[str, Any]:
    """Compare baseline and candidate HAR captures to spot regressions."""
    base_summary = parse_har_summary(baseline)
    cand_summary = parse_har_summary(candidate)
    base_entries, _ = _extract_entries(_load_har(baseline))
    cand_entries, _ = _extract_entries(_load_har(candidate))

    def _avg_by_url(entries: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in entries:
            grouped[item["url"]].append(item)
        out: dict[str, dict[str, float]] = {}
        for url, group in grouped.items():
            n = len(group)
            out[url] = {
                "duration_ms": sum(g["duration_ms"] for g in group) / n,
                "ttfb_ms": sum(g["timings"]["wait"] for g in group) / n,
                "transfer_bytes": sum(g["transfer_bytes"] for g in group) / n,
            }
        return out

    base_map = _avg_by_url(base_entries)
    cand_map = _avg_by_url(cand_entries)
    added_urls = sorted(set(cand_map) - set(base_map))
    removed_urls = sorted(set(base_map) - set(cand_map))
    shared_urls = sorted(set(base_map) & set(cand_map))

    regressed: list[dict[str, Any]] = []
    improved: list[dict[str, Any]] = []
    for url in shared_urls:
        b_dur = base_map[url]["duration_ms"]
        c_dur = cand_map[url]["duration_ms"]
        if b_dur <= 0.0:
            continue
        pct = ((c_dur - b_dur) / b_dur) * 100.0
        row = {
            "url": url,
            "baseline_duration_ms": round(b_dur, 2),
            "candidate_duration_ms": round(c_dur, 2),
            "delta_pct": round(pct, 2),
            "baseline_bytes": int(round(base_map[url]["transfer_bytes"])),
            "candidate_bytes": int(round(cand_map[url]["transfer_bytes"])),
        }
        if pct >= regression_threshold_pct:
            regressed.append(row)
        elif pct <= -regression_threshold_pct:
            improved.append(row)

    regressed.sort(key=lambda r: -r["delta_pct"])
    improved.sort(key=lambda r: r["delta_pct"])

    base_bytes = base_summary["total_transfer_bytes"]
    cand_bytes = cand_summary["total_transfer_bytes"]
    base_p95 = base_summary["latency_ms"]["p95"]
    cand_p95 = cand_summary["latency_ms"]["p95"]
    bytes_delta_pct = round(((cand_bytes - base_bytes) / base_bytes) * 100.0, 2) if base_bytes else 0.0
    p95_delta_pct = round(((cand_p95 - base_p95) / base_p95) * 100.0, 2) if base_p95 else 0.0

    is_regressed = bool(regressed) or bytes_delta_pct >= regression_threshold_pct or p95_delta_pct >= regression_threshold_pct
    is_improved = not is_regressed and (bool(improved) or bytes_delta_pct <= -regression_threshold_pct or p95_delta_pct <= -regression_threshold_pct)
    verdict = "regressed" if is_regressed else "improved" if is_improved else "stable"

    return {
        "verdict": verdict,
        "summary_deltas": {
            "entry_count_delta": cand_summary["entry_count"] - base_summary["entry_count"],
            "transfer_bytes_delta": cand_bytes - base_bytes,
            "transfer_bytes_delta_pct": bytes_delta_pct,
            "p95_latency_delta_ms": round(cand_p95 - base_p95, 2),
            "p95_latency_delta_pct": p95_delta_pct,
            "avg_ttfb_delta_ms": round(cand_summary["ttfb_ms"]["avg"] - base_summary["ttfb_ms"]["avg"], 2),
            "error_count_delta": cand_summary["error_count"] - base_summary["error_count"],
        },
        "added_urls": added_urls,
        "removed_urls": removed_urls,
        "regressed_urls": regressed,
        "improved_urls": improved,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_har_summary":
            res = parse_har_summary(args["har"])
        elif tool_name == "build_waterfall":
            res = build_waterfall(
                args["har"],
                sort_by=str(args.get("sort_by", "start")),
                min_duration_ms=float(args.get("min_duration_ms", 0.0)),
                limit=int(args.get("limit", 50)),
            )
        elif tool_name == "audit_har_performance":
            res = audit_har_performance(
                args["har"],
                slow_ttfb_ms=float(args.get("slow_ttfb_ms", 600.0)),
                large_payload_bytes=int(args.get("large_payload_bytes", 250_000)),
                min_compression_bytes=int(args.get("min_compression_bytes", 1024)),
                min_cache_max_age=int(args.get("min_cache_max_age", 3600)),
            )
        elif tool_name == "find_slowest_requests":
            res = find_slowest_requests(
                args["har"],
                metric=str(args.get("metric", "duration")),
                limit=int(args.get("limit", 10)),
            )
        elif tool_name == "diff_har_captures":
            res = diff_har_captures(
                args["baseline"],
                args["candidate"],
                regression_threshold_pct=float(args.get("regression_threshold_pct", 15.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HAR 1.2 performance inspector")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
