"""Pure-stdlib offline user feedback deduplicator, TF-IDF clusterer, and triage digest builder."""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-feedback-cluster-ai"

_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was",
    "were", "be", "with", "at", "by", "from", "that", "this", "it", "my", "i", "we",
    "you", "they", "can", "will", "not", "no", "but", "when", "after", "very", "just",
    "get", "got", "has", "have", "had", "does", "did", "all", "every", "time", "keeps",
}
_NEG_TERMS = (
    "crash", "crashes", "broken", "error", "bug", "fail", "failed", "failing", "slow",
    "timeout", "freeze", "stuck", "cannot", "can't", "unable", "terrible", "frustrating",
    "awful", "worst", "annoying", "blocked", "outage", "lost", "missing",
    "崩溃", "报错", "失败", "超时", "卡顿", "慢", "无法", "不能", "太差", "难用", "丢失", "闪退",
)
_POS_TERMS = (
    "love", "great", "awesome", "fast", "smooth", "helpful", "clean", "easy", "fixed",
    "works well", "nice", "appreciate", "excellent", "amazing",
    "好用", "喜欢", "流畅", "清晰", "感谢", "给力", "满意", "快", "不错",
)
_CRIT_TERMS = ("data loss", "security breach", "outage", "cannot login", "payment failed", "crash", "crashes", "数据丢失", "崩溃", "闪退", "无法登录", "支付失败", "宕机")
_HIGH_TERMS = ("broken", "timeout", "timing out", "blocked", "error", "fail", "failed", "stuck", "报错", "超时", "阻塞", "失败", "卡死")
_MED_TERMS = ("slow", "confusing", "missing", "bug", "annoying", "slowly", "慢", "卡顿", "缺少", "不好用")
_SEV_WEIGHT: dict[str, int] = {"critical": 4, "high": 3, "medium": 2, "low": 1}
_SEV_RANK: dict[int, str] = {4: "critical", 3: "high", 2: "medium", 1: "low"}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "deduplicate_feedback",
        "description": "Collapse near-identical user feedback items using bilingual Jaccard similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "cluster_feedback",
        "description": "Cluster feedback items into TF-IDF themes with severity, sentiment, and impact scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number"},
                "dedupe_threshold": {"type": "number"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "classify_sentiment_severity",
        "description": "Classify sentiment polarity and severity tier for a single feedback text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "detect_rising_pain_points",
        "description": "Compare previous and recent feedback batches to identify rising pain-point keywords/themes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous_items": {"type": "array", "items": {"type": "object"}},
                "recent_items": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["previous_items", "recent_items"],
        },
    },
    {
        "name": "generate_triage_digest",
        "description": "Generate a prioritized Markdown or JSON triage digest from clustered feedback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clustered": {"type": "object"},
                "items": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
        },
    },
]


def _normalize_items(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list of objects or strings")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(items, start=1):
        if isinstance(raw, str) and raw.strip():
            out.append({"id": f"FB-{idx:03d}", "text": raw.strip(), "weight": 1})
        elif isinstance(raw, dict) and str(raw.get("text", "")).strip():
            out.append({
                "id": str(raw.get("id", f"FB-{idx:03d}")),
                "text": str(raw["text"]).strip(),
                "source": str(raw.get("source", "")).strip(),
                "weight": max(1, int(raw.get("weight", 1))),
            })
    if not out:
        raise ValueError("items contained no non-empty feedback text")
    return out


def _tokens(text: str) -> list[str]:
    low = text.lower()
    toks: list[str] = []
    for w in _LATIN_RE.findall(low):
        if len(w) >= 2 and w not in _STOP_EN:
            toks.append(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            toks.append(run)
        else:
            for i in range(len(run) - 1):
                toks.append(run[i : i + 2])
    return toks


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _tfidf(docs: list[str]) -> list[dict[str, float]]:
    tokenized = [_tokens(d) for d in docs]
    df: collections.Counter[str] = collections.Counter()
    for t in tokenized:
        for tok in set(t):
            df[tok] += 1
    n = max(1, len(docs))
    vecs: list[dict[str, float]] = []
    for t in tokenized:
        tf = collections.Counter(t)
        total = max(1, len(t))
        vecs.append({k: (v / total) * (math.log((1 + n) / (1 + df[k])) + 1.0) for k, v in tf.items()})
    return vecs


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def _centroid(vecs: list[dict[str, float]]) -> dict[str, float]:
    acc: dict[str, float] = {}
    for v in vecs:
        for k, val in v.items():
            acc[k] = acc.get(k, 0.0) + val
    cnt = max(1, len(vecs))
    return {k: val / cnt for k, val in acc.items()}


def classify_sentiment_severity(text: str) -> dict[str, Any]:
    """Classify sentiment polarity and severity tier for one feedback message."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    low = text.lower()
    neg_hits = [t for t in _NEG_TERMS if t in low or t in text]
    pos_hits = [t for t in _POS_TERMS if t in low or t in text]
    score = len(pos_hits) - len(neg_hits)
    polarity = "negative" if score < 0 else "positive" if score > 0 else "neutral"

    if any(t in low or t in text for t in _CRIT_TERMS):
        severity = "critical"
    elif any(t in low or t in text for t in _HIGH_TERMS):
        severity = "high"
    elif any(t in low or t in text for t in _MED_TERMS):
        severity = "medium"
    else:
        severity = "low"

    return {
        "sentiment": polarity,
        "sentiment_score": score,
        "severity": severity,
        "severity_weight": _SEV_WEIGHT[severity],
        "negative_signals": neg_hits[:5],
        "positive_signals": pos_hits[:5],
    }


def deduplicate_feedback(
    items: list[dict[str, Any]],
    similarity_threshold: float = 0.72,
) -> dict[str, Any]:
    """Deduplicate near-identical feedback reports and accumulate duplicate counts."""
    if not (0.2 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.2 and 1.0")
    normalized = _normalize_items(items)
    kept: list[dict[str, Any]] = []
    token_sets: list[set[str]] = []

    for item in normalized:
        tset = set(_tokens(item["text"]))
        matched_idx = -1
        for idx, existing in enumerate(token_sets):
            if _jaccard(tset, existing) >= similarity_threshold:
                matched_idx = idx
                break
        if matched_idx == -1:
            kept.append({**item, "duplicate_count": 1, "merged_ids": [item["id"]]})
            token_sets.append(tset)
        else:
            kept[matched_idx]["weight"] += item["weight"]
            kept[matched_idx]["duplicate_count"] += 1
            kept[matched_idx]["merged_ids"].append(item["id"])

    return {
        "input_count": len(normalized),
        "unique_count": len(kept),
        "duplicates_collapsed": len(normalized) - len(kept),
        "items": kept,
    }


def cluster_feedback(
    items: list[dict[str, Any]],
    similarity_threshold: float = 0.2,
    dedupe_threshold: float = 0.75,
) -> dict[str, Any]:
    """Cluster deduplicated feedback items by TF-IDF cosine similarity and rank by impact."""
    if not (0.0 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.0 and 1.0")
    deduped = deduplicate_feedback(items, similarity_threshold=dedupe_threshold)
    docs = deduped["items"]
    vecs = _tfidf([d["text"] for d in docs])

    clusters: list[dict[str, Any]] = []
    for doc, vec in zip(docs, vecs):
        best_idx = -1
        best_sim = -1.0
        for idx, cl in enumerate(clusters):
            sim = _cosine(vec, cl["centroid"])
            if sim >= similarity_threshold and sim > best_sim:
                best_sim = sim
                best_idx = idx
        cls = classify_sentiment_severity(doc["text"])
        enriched = {**doc, **cls}
        if best_idx == -1:
            clusters.append({"items": [enriched], "vecs": [vec], "centroid": dict(vec)})
        else:
            cl = clusters[best_idx]
            cl["items"].append(enriched)
            cl["vecs"].append(vec)
            cl["centroid"] = _centroid(cl["vecs"])

    summarized: list[dict[str, Any]] = []
    for idx, cl in enumerate(clusters, start=1):
        c_items = cl["items"]
        total_reports = sum(i["weight"] for i in c_items)
        max_sev_w = max(i["severity_weight"] for i in c_items)
        neg_count = sum(1 for i in c_items if i["sentiment"] == "negative")
        pos_count = sum(1 for i in c_items if i["sentiment"] == "positive")
        dom_sent = "negative" if neg_count > pos_count else "positive" if pos_count > neg_count else "neutral"
        top_kw = [k for k, _ in sorted(cl["centroid"].items(), key=lambda kv: (-kv[1], kv[0]))[:4]]
        impact_score = round(total_reports * (max_sev_w * 10) * (1.25 if dom_sent == "negative" else 0.7 if dom_sent == "positive" else 1.0), 1)
        summarized.append({
            "cluster_id": f"CL-{idx:02d}",
            "theme": " / ".join(top_kw[:3]) if top_kw else "general",
            "keywords": top_kw,
            "unique_items": len(c_items),
            "total_reports": total_reports,
            "severity": _SEV_RANK[max_sev_w],
            "sentiment": dom_sent,
            "impact_score": impact_score,
            "sample_text": c_items[0]["text"][:140],
            "item_ids": [i["id"] for i in c_items],
        })

    summarized.sort(key=lambda c: (-c["impact_score"], -c["total_reports"]))
    return {
        "input_count": deduped["input_count"],
        "unique_count": deduped["unique_count"],
        "duplicates_collapsed": deduped["duplicates_collapsed"],
        "cluster_count": len(summarized),
        "clusters": summarized,
    }


def detect_rising_pain_points(
    previous_items: list[dict[str, Any]],
    recent_items: list[dict[str, Any]],
    top_k: int = 5,
) -> dict[str, Any]:
    """Compare previous vs recent negative feedback term frequencies to surface rising pain points."""
    prev_docs = _normalize_items(previous_items)
    rec_docs = _normalize_items(recent_items)
    if top_k < 1:
        raise ValueError("top_k must be >= 1")

    def _neg_freq(docs: list[dict[str, Any]]) -> collections.Counter[str]:
        counter: collections.Counter[str] = collections.Counter()
        for doc in docs:
            cls = classify_sentiment_severity(doc["text"])
            if cls["sentiment"] == "negative" or cls["severity"] in ("critical", "high"):
                for tok in set(_tokens(doc["text"])):
                    counter[tok] += doc["weight"]
        return counter

    prev_c = _neg_freq(prev_docs)
    rec_c = _neg_freq(rec_docs)
    rising: list[dict[str, Any]] = []
    for tok, rec_cnt in rec_c.items():
        prev_cnt = prev_c.get(tok, 0)
        delta = rec_cnt - prev_cnt
        if delta > 0:
            growth = round((delta / prev_cnt) * 100.0, 1) if prev_cnt > 0 else 100.0 * rec_cnt
            rising.append({
                "term": tok,
                "previous_count": prev_cnt,
                "recent_count": rec_cnt,
                "delta": delta,
                "growth_pct": growth,
            })
    rising.sort(key=lambda x: (-x["delta"], -x["recent_count"], x["term"]))
    return {
        "previous_count": len(prev_docs),
        "recent_count": len(rec_docs),
        "rising_count": len(rising[:top_k]),
        "pain_points": rising[:top_k],
    }


def generate_triage_digest(
    clustered: dict[str, Any] | None = None,
    items: list[dict[str, Any]] | None = None,
    fmt: str = "markdown",
    title: str = "Feedback Triage Digest",
) -> dict[str, Any]:
    """Generate a prioritized Markdown or JSON triage digest."""
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    data = clustered if clustered is not None else (cluster_feedback(items) if items is not None else None)
    if not isinstance(data, dict):
        raise ValueError("Provide either clustered result object or items list")

    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **data}, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Total Feedback**: {data.get('input_count', 0)} ({data.get('duplicates_collapsed', 0)} duplicates collapsed) | **Themes**: {data.get('cluster_count', 0)}",
        "",
        "## Prioritized Theme Clusters",
        "| Cluster | Theme | Reports | Severity | Sentiment | Impact | Sample |",
        "| --- | --- | ---: | --- | --- | ---: | --- |",
    ]
    for cl in data.get("clusters", []):
        sample = str(cl.get("sample_text", "")).replace("|", "\\|")[:60]
        lines.append(
            f"| {cl.get('cluster_id')} | {cl.get('theme')} | {cl.get('total_reports', 0)} | {cl.get('severity')} | {cl.get('sentiment')} | {cl.get('impact_score', 0)} | {sample} |"
        )
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "deduplicate_feedback":
            result = deduplicate_feedback(payload["items"], float(payload.get("similarity_threshold", 0.72)))
        elif name == "cluster_feedback":
            result = cluster_feedback(
                payload["items"],
                float(payload.get("similarity_threshold", 0.2)),
                float(payload.get("dedupe_threshold", 0.75)),
            )
        elif name == "classify_sentiment_severity":
            result = classify_sentiment_severity(payload["text"])
        elif name == "detect_rising_pain_points":
            result = detect_rising_pain_points(
                payload["previous_items"],
                payload["recent_items"],
                int(payload.get("top_k", 5)),
            )
        elif name == "generate_triage_digest":
            result = generate_triage_digest(
                clustered=payload.get("clustered"),
                items=payload.get("items"),
                fmt=str(payload.get("fmt", "markdown")),
                title=str(payload.get("title", "Feedback Triage Digest")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="User feedback clusterer and triage digest builder")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
