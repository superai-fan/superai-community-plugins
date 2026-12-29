"""Ticket Dedupe Rank: char-trigram + BM25 + error-code duplicate scoring and burst linking."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ticket-dedupe-rank"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_ticket_pair",
        "description": "Score similarity between two support tickets via char-trigram Jaccard, BM25 overlap, and exact error-code boost.",
        "parameters": {
            "type": "object",
            "properties": {
                "ticket_a": {"type": "object", "description": "First ticket with id, title, body, optional component/tags."},
                "ticket_b": {"type": "object", "description": "Second ticket with id, title, body, optional component/tags."},
                "dup_threshold": {"type": "number", "description": "Score threshold for duplicate verdict (default 0.55)."},
                "related_threshold": {"type": "number", "description": "Score threshold for related verdict (default 0.30)."},
            },
            "required": ["ticket_a", "ticket_b"],
        },
    },
    {
        "name": "find_duplicate_tickets",
        "description": "Rank duplicate candidate pairs across a ticket corpus using corpus BM25 IDF and build duplicate clusters.",
        "parameters": {
            "type": "object",
            "properties": {
                "tickets": {"type": "array", "description": "List of support ticket objects."},
                "threshold": {"type": "number", "description": "Minimum composite score to include a pair (default 0.45)."},
                "top_k": {"type": "integer", "description": "Maximum ranked pairs to return (default 25)."},
            },
            "required": ["tickets"],
        },
    },
    {
        "name": "detect_incident_bursts",
        "description": "Bucket timestamped tickets into time windows and detect incident bursts with dominant error codes.",
        "parameters": {
            "type": "object",
            "properties": {
                "tickets": {"type": "array", "description": "Tickets with created_at ISO timestamp, title, body, optional component."},
                "window_min": {"type": "integer", "description": "Tumbling window size in minutes (default 15)."},
                "min_burst_count": {"type": "integer", "description": "Minimum tickets in a window to qualify as a burst (default 3)."},
            },
            "required": ["tickets"],
        },
    },
    {
        "name": "plan_queue_merges",
        "description": "Group duplicate tickets, choose canonical parent tickets, and emit dry-run queue merge actions.",
        "parameters": {
            "type": "object",
            "properties": {
                "tickets": {"type": "array", "description": "Support tickets to cluster and plan merges for."},
                "threshold": {"type": "number", "description": "Duplicate cluster similarity threshold (default 0.55)."},
                "related_threshold": {"type": "number", "description": "Threshold for link_related suggestions (default 0.35)."},
            },
            "required": ["tickets"],
        },
    },
    {
        "name": "render_dedupe_report",
        "description": "Combine duplicate ranking, incident burst detection, and queue merge planning into Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "tickets": {"type": "array", "description": "Support tickets corpus."},
                "threshold": {"type": "number", "description": "Duplicate similarity threshold (default 0.55)."},
                "window_min": {"type": "integer", "description": "Burst detection window in minutes (default 15)."},
                "min_burst_count": {"type": "integer", "description": "Minimum tickets per burst window (default 3)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["tickets"],
        },
    },
]

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]")
_WS_RE = re.compile(r"\s+")
_ERROR_CODE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:ERR_[A-Z0-9_]{2,}|E[A-Z]{4,}[A-Z0-9_]*)\b"),
    re.compile(r"\b(?:[A-Z]{2,5}-\d{3,6})\b"),
    re.compile(r"\b(?:HTTP[_\s]?(?:4\d\d|5\d\d)|status\s*[:=]?\s*(?:4\d\d|5\d\d))\b", re.IGNORECASE),
    re.compile(r"\b0x[0-9a-fA-F]{4,8}\b"),
    re.compile(r"\b[A-Z][a-zA-Z]+(?:Error|Exception|Timeout)\b"),
)
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "been",
    "when", "while", "into", "after", "before", "cannot", "unable", "user",
    "users", "issue", "problem", "error", "bug", "ticket", "please", "help",
    "的", "了", "在", "是", "有", "和", "与", "请", "无法", "出现", "问题", "报错",
}
_SEVERITY_RANK = {
    "critical": 4, "sev0": 4, "sev1": 4, "p0": 4, "p1": 3,
    "high": 3, "sev2": 3, "medium": 2, "p2": 2, "normal": 2,
    "low": 1, "p3": 1, "p4": 1,
}


def _ticket_text(ticket: dict[str, Any]) -> str:
    tags = ticket.get("tags") or []
    tag_str = " ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags)
    parts = [
        str(ticket.get("title") or ""),
        str(ticket.get("body") or ticket.get("description") or ""),
        str(ticket.get("component") or ""),
        tag_str,
    ]
    return " ".join(p.strip() for p in parts if p and p.strip())


def _normalize_for_ngrams(text: str) -> str:
    lowered = text.lower()
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", lowered)
    return _WS_RE.sub(" ", cleaned).strip()


def _char_trigrams(text: str) -> set[str]:
    norm = _normalize_for_ngrams(text)
    if not norm:
        return set()
    if len(norm) < 3:
        return {norm}
    return {norm[i : i + 3] for i in range(len(norm) - 2)}


def _light_stem(token: str) -> str:
    if not token.isascii() or not token.isalpha() or len(token) <= 4:
        return token
    for suffix in ("ing", "ed", "es"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    if token.endswith("s") and not token.endswith("ss") and len(token) >= 5:
        return token[:-1]
    return token


def _tokenize(text: str) -> list[str]:
    raw_tokens = [tok.lower() for tok in _TOKEN_RE.findall(text)]
    out: list[str] = []
    cjk_buf: list[str] = []
    for tok in raw_tokens:
        if len(tok) == 1 and "\u4e00" <= tok <= "\u9fff":
            cjk_buf.append(tok)
            continue
        if cjk_buf:
            out.extend(_flush_cjk(cjk_buf))
            cjk_buf.clear()
        if len(tok) >= 2 and tok not in _STOPWORDS:
            out.append(_light_stem(tok))
    if cjk_buf:
        out.extend(_flush_cjk(cjk_buf))
    return out


def _flush_cjk(chars: list[str]) -> list[str]:
    if len(chars) == 1:
        return [] if chars[0] in _STOPWORDS else chars
    bigrams = [chars[i] + chars[i + 1] for i in range(len(chars) - 1)]
    return [b for b in bigrams if b not in _STOPWORDS]


def extract_error_codes(text: str) -> list[str]:
    found: set[str] = set()
    for pat in _ERROR_CODE_PATTERNS:
        for match in pat.findall(text):
            norm = re.sub(r"\s+", "_", match.strip()).upper()
            if norm.startswith("STATUS"):
                digits = re.findall(r"\d{3}", norm)
                if digits:
                    norm = f"HTTP_{digits[0]}"
            elif norm.startswith("HTTP") and not norm.startswith("HTTP_"):
                digits = re.findall(r"\d{3}", norm)
                if digits:
                    norm = f"HTTP_{digits[0]}"
            found.add(norm)
    return sorted(found)


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _build_bm25_stats(docs_tokens: list[list[str]]) -> tuple[dict[str, float], float]:
    n_docs = len(docs_tokens)
    if n_docs == 0:
        return {}, 1.0
    df: Counter[str] = Counter()
    total_len = 0
    for tokens in docs_tokens:
        total_len += len(tokens)
        for term in set(tokens):
            df[term] += 1
    avgdl = max(1.0, total_len / n_docs)
    if n_docs <= 2:
        return {term: 1.0 for term in df}, avgdl
    idf: dict[str, float] = {}
    for term, freq in df.items():
        idf[term] = max(0.2, math.log(((n_docs + 1.0) / (freq + 0.5)) + 0.5))
    return idf, avgdl


def _bm25_directed(
    query_tokens: list[str],
    doc_tf: Counter[str],
    doc_len: int,
    idf: dict[str, float],
    avgdl: float,
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    if not query_tokens or doc_len == 0:
        return 0.0
    unique_q = set(query_tokens)
    score = 0.0
    max_possible = 0.0
    for term in unique_q:
        w = idf.get(term, 0.5)
        # Normalize against unit-tf BM25 so exact tf=1 matches reach ~1.0
        max_possible += w
        tf = doc_tf.get(term, 0)
        if tf > 0:
            denom = tf + k1 * (1.0 - b + b * (doc_len / avgdl))
            score += w * ((tf * (k1 + 1.0)) / denom)
    return min(1.0, score / max_possible) if max_possible > 0 else 0.0


def _score_pair_internal(
    idx_a: dict[str, Any],
    idx_b: dict[str, Any],
    idf: dict[str, float],
    avgdl: float,
    dup_threshold: float,
    related_threshold: float,
) -> dict[str, Any]:
    trigram_sim = _jaccard(idx_a["trigrams"], idx_b["trigrams"])
    bm_ab = _bm25_directed(idx_a["tokens"], idx_b["tf"], idx_b["len"], idf, avgdl)
    bm_ba = _bm25_directed(idx_b["tokens"], idx_a["tf"], idx_a["len"], idf, avgdl)
    bm25_sim = (bm_ab + bm_ba) * 0.5

    codes_a = set(idx_a["error_codes"])
    codes_b = set(idx_b["error_codes"])
    shared_codes = sorted(codes_a & codes_b)
    if shared_codes:
        error_boost = min(0.32, 0.22 + 0.05 * (len(shared_codes) - 1))
    else:
        error_boost = 0.0

    comp_a = idx_a["component"]
    comp_b = idx_b["component"]
    component_bonus = 0.06 if (comp_a and comp_b and comp_a == comp_b) else 0.0

    raw_score = (0.38 * trigram_sim) + (0.62 * bm25_sim) + error_boost + component_bonus
    score = round(min(1.0, raw_score), 4)

    if score >= dup_threshold:
        verdict = "duplicate"
    elif score >= related_threshold:
        verdict = "related"
    else:
        verdict = "distinct"

    shared_tokens = sorted(set(idx_a["tokens"]) & set(idx_b["tokens"]))[:8]
    return {
        "ticket_a": idx_a["id"],
        "ticket_b": idx_b["id"],
        "score": score,
        "verdict": verdict,
        "components": {
            "trigram_jaccard": round(trigram_sim, 4),
            "bm25_symmetric": round(bm25_sim, 4),
            "error_code_boost": round(error_boost, 4),
            "component_bonus": round(component_bonus, 4),
        },
        "shared_error_codes": shared_codes,
        "shared_tokens": shared_tokens,
    }


def _index_ticket(raw: dict[str, Any], fallback_idx: int) -> dict[str, Any]:
    tid = str(raw.get("id") or f"T-{fallback_idx}").strip()
    text = _ticket_text(raw)
    tokens = _tokenize(text)
    explicit_codes = raw.get("error_codes") or []
    codes = set(extract_error_codes(text))
    if isinstance(explicit_codes, list):
        codes.update(str(c).strip().upper() for c in explicit_codes if str(c).strip())
    return {
        "id": tid,
        "raw": raw,
        "title": str(raw.get("title") or "").strip(),
        "text": text,
        "component": str(raw.get("component") or "").strip().lower(),
        "tokens": tokens,
        "tf": Counter(tokens),
        "len": len(tokens),
        "trigrams": _char_trigrams(text),
        "error_codes": sorted(codes),
    }


def score_ticket_pair(
    ticket_a: dict[str, Any],
    ticket_b: dict[str, Any],
    dup_threshold: float = 0.55,
    related_threshold: float = 0.30,
) -> dict[str, Any]:
    if not isinstance(ticket_a, dict) or not isinstance(ticket_b, dict):
        raise ValueError("ticket_a and ticket_b must be objects.")
    idx_a = _index_ticket(ticket_a, 1)
    idx_b = _index_ticket(ticket_b, 2)
    idf, avgdl = _build_bm25_stats([idx_a["tokens"], idx_b["tokens"]])
    return _score_pair_internal(idx_a, idx_b, idf, avgdl, dup_threshold, related_threshold)


class _UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {item: item for item in items}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def find_duplicate_tickets(
    tickets: list[dict[str, Any]],
    threshold: float = 0.45,
    top_k: int = 25,
) -> dict[str, Any]:
    if not isinstance(tickets, list) or len(tickets) < 2:
        raise ValueError("tickets must be a list with at least 2 ticket objects.")
    indexed = [_index_ticket(t, i) for i, t in enumerate(tickets, start=1) if isinstance(t, dict)]
    if len(indexed) < 2:
        raise ValueError("tickets must contain at least 2 valid objects.")

    idf, avgdl = _build_bm25_stats([it["tokens"] for it in indexed])
    uf = _UnionFind([it["id"] for it in indexed])
    pairs: list[dict[str, Any]] = []

    for i in range(len(indexed)):
        for j in range(i + 1, len(indexed)):
            pair = _score_pair_internal(indexed[i], indexed[j], idf, avgdl, threshold, threshold * 0.65)
            if pair["score"] >= threshold:
                pairs.append(pair)
                uf.union(indexed[i]["id"], indexed[j]["id"])

    pairs.sort(key=lambda p: (-p["score"], p["ticket_a"], p["ticket_b"]))
    grouped: dict[str, list[str]] = defaultdict(list)
    for it in indexed:
        grouped[uf.find(it["id"])].append(it["id"])
    clusters = [sorted(members) for members in grouped.values() if len(members) >= 2]
    clusters.sort(key=lambda c: (-len(c), c[0]))

    return {
        "ticket_count": len(indexed),
        "threshold": threshold,
        "pair_count": len(pairs),
        "cluster_count": len(clusters),
        "clusters": clusters,
        "pairs": pairs[: max(1, int(top_k))],
    }


def _parse_ts(raw_ts: Any) -> datetime | None:
    if not raw_ts or not isinstance(raw_ts, str):
        return None
    text = raw_ts.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def detect_incident_bursts(
    tickets: list[dict[str, Any]],
    window_min: int = 15,
    min_burst_count: int = 3,
) -> dict[str, Any]:
    if not isinstance(tickets, list) or not tickets:
        raise ValueError("tickets must be a non-empty list.")
    win_sec = max(60, int(window_min) * 60)
    min_count = max(2, int(min_burst_count))

    buckets: dict[int, list[dict[str, Any]]] = defaultdict(list)
    skipped_no_ts = 0
    for i, raw in enumerate(tickets, start=1):
        if not isinstance(raw, dict):
            continue
        dt = _parse_ts(raw.get("created_at") or raw.get("timestamp"))
        if dt is None:
            skipped_no_ts += 1
            continue
        bucket_id = int(dt.timestamp()) // win_sec
        buckets[bucket_id].append(_index_ticket(raw, i))

    if not buckets:
        return {
            "window_min": int(window_min),
            "burst_count": 0,
            "skipped_missing_timestamp": skipped_no_ts,
            "baseline_avg_per_window": 0.0,
            "bursts": [],
        }

    baseline = sum(len(v) for v in buckets.values()) / len(buckets)
    bursts: list[dict[str, Any]] = []
    for bucket_id in sorted(buckets):
        items = buckets[bucket_id]
        if len(items) < min_count:
            continue
        code_counter: Counter[str] = Counter()
        comp_counter: Counter[str] = Counter()
        for it in items:
            code_counter.update(it["error_codes"])
            if it["component"]:
                comp_counter[it["component"]] += 1
        start_dt = datetime.fromtimestamp(bucket_id * win_sec, tz=timezone.utc)
        end_dt = datetime.fromtimestamp((bucket_id + 1) * win_sec, tz=timezone.utc)
        spike_ratio = len(items) / max(0.5, baseline)
        severity = "critical" if (len(items) >= min_count * 2 or spike_ratio >= 2.5) else "elevated"
        bursts.append(
            {
                "window_start": start_dt.isoformat(),
                "window_end": end_dt.isoformat(),
                "ticket_count": len(items),
                "spike_ratio": round(spike_ratio, 2),
                "severity": severity,
                "ticket_ids": [it["id"] for it in items],
                "dominant_error_codes": [c for c, _ in code_counter.most_common(3)],
                "dominant_components": [c for c, _ in comp_counter.most_common(3)],
            }
        )

    return {
        "window_min": int(window_min),
        "burst_count": len(bursts),
        "skipped_missing_timestamp": skipped_no_ts,
        "baseline_avg_per_window": round(baseline, 2),
        "bursts": bursts,
    }


def _canonical_sort_key(item: dict[str, Any]) -> tuple[int, float, int, str]:
    raw = item["raw"]
    sev_label = str(raw.get("severity") or raw.get("priority") or "").strip().lower()
    sev_rank = _SEVERITY_RANK.get(sev_label, 2)
    dt = _parse_ts(raw.get("created_at") or raw.get("timestamp"))
    ts = dt.timestamp() if dt else float("inf")
    return (-sev_rank, ts, -len(item["text"]), item["id"])


def plan_queue_merges(
    tickets: list[dict[str, Any]],
    threshold: float = 0.55,
    related_threshold: float = 0.35,
) -> dict[str, Any]:
    if not isinstance(tickets, list) or len(tickets) < 2:
        raise ValueError("tickets must be a list with at least 2 ticket objects.")
    indexed = {it["id"]: it for it in (_index_ticket(t, i) for i, t in enumerate(tickets, start=1) if isinstance(t, dict))}
    dup_info = find_duplicate_tickets(tickets, threshold=threshold, top_k=100)
    related_info = find_duplicate_tickets(tickets, threshold=related_threshold, top_k=100)

    actions: list[dict[str, Any]] = []
    merged_ids: set[str] = set()
    for cluster in dup_info["clusters"]:
        members = [indexed[cid] for cid in cluster if cid in indexed]
        members.sort(key=_canonical_sort_key)
        canonical = members[0]
        for child in members[1:]:
            merged_ids.add(child["id"])
            actions.append(
                {
                    "action": "merge_into",
                    "ticket_id": child["id"],
                    "target_id": canonical["id"],
                    "reason": "duplicate_cluster",
                    "shared_error_codes": sorted(set(canonical["error_codes"]) & set(child["error_codes"])),
                }
            )

    seen_related: set[tuple[str, str]] = set()
    for pair in related_info["pairs"]:
        if pair["score"] >= threshold:
            continue
        key = (pair["ticket_a"], pair["ticket_b"])
        if key in seen_related:
            continue
        seen_related.add(key)
        actions.append(
            {
                "action": "link_related",
                "ticket_id": pair["ticket_b"],
                "target_id": pair["ticket_a"],
                "score": pair["score"],
                "reason": "partial_overlap",
            }
        )

    before = len(indexed)
    after = before - len(merged_ids)
    reduction_pct = round((len(merged_ids) / before) * 100.0, 1) if before else 0.0
    return {
        "dry_run": True,
        "queue_size_before": before,
        "queue_size_after": after,
        "merged_count": len(merged_ids),
        "queue_reduction_pct": reduction_pct,
        "cluster_count": dup_info["cluster_count"],
        "actions": actions,
    }


def render_dedupe_report(
    tickets: list[dict[str, Any]],
    threshold: float = 0.55,
    window_min: int = 15,
    min_burst_count: int = 3,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    dupes = find_duplicate_tickets(tickets, threshold=threshold)
    bursts = detect_incident_bursts(tickets, window_min=window_min, min_burst_count=min_burst_count)
    merges = plan_queue_merges(tickets, threshold=threshold)
    payload = {"duplicates": dupes, "bursts": bursts, "merge_plan": merges}
    if fmt == "json":
        return {"format": "json", "report": payload}

    lines = [
        "# Ticket Dedupe & Incident Burst Report",
        "",
        f"- **Tickets Analyzed**: {dupes['ticket_count']}",
        f"- **Duplicate Clusters**: {dupes['cluster_count']}",
        f"- **Queue Reduction**: {merges['queue_size_before']} -> {merges['queue_size_after']} ({merges['queue_reduction_pct']}%)",
        f"- **Incident Bursts**: {bursts['burst_count']}",
        "",
        "## Top Duplicate Pairs",
        "",
        "| Ticket 1 | Ticket 2 | Score | Shared Codes |",
        "| --- | --- | --- | --- |",
    ]
    for p in dupes["pairs"][:10]:
        codes = ", ".join(p["shared_error_codes"]) or "-"
        lines.append(f"| {p['ticket_a']} | {p['ticket_b']} | {p['score']} | {codes} |")

    if bursts["bursts"]:
        lines.extend(["", "## Incident Bursts", ""])
        for b in bursts["bursts"]:
            codes = ", ".join(b["dominant_error_codes"]) or "none"
            lines.append(f"- `{b['window_start']}` ({b['ticket_count']} tickets, {b['severity']}): codes={codes}")

    if merges["actions"]:
        lines.extend(["", "## Planned Actions (Dry Run)", ""])
        for act in merges["actions"]:
            lines.append(f"- `{act['action']}`: {act['ticket_id']} -> {act['target_id']} ({act['reason']})")

    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "score_ticket_pair":
            res = score_ticket_pair(
                ticket_a=params.get("ticket_a"),
                ticket_b=params.get("ticket_b"),
                dup_threshold=float(params.get("dup_threshold", 0.55)),
                related_threshold=float(params.get("related_threshold", 0.30)),
            )
        elif name == "find_duplicate_tickets":
            res = find_duplicate_tickets(
                tickets=params.get("tickets", []),
                threshold=float(params.get("threshold", 0.45)),
                top_k=int(params.get("top_k", 25)),
            )
        elif name == "detect_incident_bursts":
            res = detect_incident_bursts(
                tickets=params.get("tickets", []),
                window_min=int(params.get("window_min", 15)),
                min_burst_count=int(params.get("min_burst_count", 3)),
            )
        elif name == "plan_queue_merges":
            res = plan_queue_merges(
                tickets=params.get("tickets", []),
                threshold=float(params.get("threshold", 0.55)),
                related_threshold=float(params.get("related_threshold", 0.35)),
            )
        elif name == "render_dedupe_report":
            res = render_dedupe_report(
                tickets=params.get("tickets", []),
                threshold=float(params.get("threshold", 0.55)),
                window_min=int(params.get("window_min", 15)),
                min_burst_count=int(params.get("min_burst_count", 3)),
                output_format=params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ticket Dedupe Rank CLI")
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
