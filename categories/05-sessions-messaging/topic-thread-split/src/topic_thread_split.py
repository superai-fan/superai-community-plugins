"""Pure-stdlib bilingual TF-IDF topic shift detector, thread splitter, and interleaved clusterer."""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-topic-thread-split"

_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was",
    "were", "be", "been", "being", "with", "at", "by", "from", "that", "this", "it",
    "as", "we", "you", "they", "i", "he", "she", "our", "your", "their", "my", "me",
    "us", "can", "will", "should", "would", "could", "have", "has", "had", "do", "does",
    "did", "not", "no", "but", "if", "so", "just", "very", "also", "about", "what",
    "how", "when", "where", "why", "all", "any", "one", "two", "yes", "ok", "okay",
    "thanks", "thank", "please", "hi", "hello", "hey",
}
_STOP_ZH = {"我们", "你们", "他们", "这个", "那个", "一下", "可以", "需要", "已经", "如果", "因为", "所以", "就是", "然后", "谢谢", "好的", "请问"}

_SHIFT_CUES = (
    "by the way", "btw", "on another note", "switching to", "switch to", "new topic",
    "changing topic", "moving on to", "unrelated:", "separate question", "also quick question",
    "另外", "顺便问下", "换个话题", "说回", "另一个问题", "再问一个", "题外话", "扯远了",
)

_SPEAKER_RE = re.compile(
    r"^\s*(?:\[(?P<ts>[^\]]+)\]\s*)?(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(?P<text>.+?)\s*$"
)
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_WORD_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "split_topic_threads",
        "description": "Segment a multi-turn transcript into contiguous coherent topic threads with keywords and cohesion scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "transcript": {"type": "string"},
                "similarity_threshold": {"type": "number"},
                "min_thread_turns": {"type": "integer"},
                "window_size": {"type": "integer"},
            },
        },
    },
    {
        "name": "score_topic_shifts",
        "description": "Compute turn-by-turn sliding-window TF-IDF cosine similarity and transition cue scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "transcript": {"type": "string"},
                "window_size": {"type": "integer"},
            },
        },
    },
    {
        "name": "cluster_interleaved_turns",
        "description": "Cluster interleaved multi-topic conversation turns into non-contiguous topic buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "transcript": {"type": "string"},
                "similarity_threshold": {"type": "number"},
            },
        },
    },
    {
        "name": "merge_short_threads",
        "description": "Merge short thread fragments below min_turns into their best-matching neighbor thread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "items": {"type": "object"}},
                "min_turns": {"type": "integer"},
            },
            "required": ["threads"],
        },
    },
    {
        "name": "export_threaded_outline",
        "description": "Render segmented or clustered topic threads as a Markdown or JSON outline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["threads"],
        },
    },
]


def _normalize_turns(messages: list[dict[str, Any]] | None, transcript: str | None) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = []
    if messages is not None:
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list of objects")
        for idx, msg in enumerate(messages):
            if not isinstance(msg, dict):
                raise ValueError("each message must be an object")
            text = str(msg.get("content", "")).strip()
            if not text:
                continue
            speaker = str(msg.get("speaker") or msg.get("role") or "Unknown").strip()
            turns.append({
                "index": idx,
                "speaker": speaker,
                "timestamp": str(msg.get("timestamp", "")).strip(),
                "content": text,
            })
        if not turns:
            raise ValueError("messages contained no readable content")
        return turns

    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("Provide either non-empty messages list or transcript text")

    idx = 0
    for raw in transcript.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _SPEAKER_RE.match(line)
        if m:
            speaker = m.group("speaker").strip()
            ts = (m.group("ts") or "").strip()
            body = m.group("text").strip()
        else:
            speaker = "Unknown"
            ts = ""
            body = line
        turns.append({"index": idx, "speaker": speaker, "timestamp": ts, "content": body})
        idx += 1
    if not turns:
        raise ValueError("transcript contained no readable turns")
    return turns


def _tokenize_bilingual(text: str) -> list[str]:
    low = text.lower()
    tokens: list[str] = []
    for word in _LATIN_WORD_RE.findall(low):
        if len(word) >= 2 and word not in _STOP_EN:
            tokens.append(word)
    for run in _CJK_RUN_RE.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            for pos in range(len(run) - 1):
                bg = run[pos : pos + 2]
                if bg not in _STOP_ZH:
                    tokens.append(bg)
    return tokens


def _build_tfidf_vectors(turns: list[dict[str, Any]]) -> tuple[list[dict[str, float]], list[list[str]]]:
    tokenized = [_tokenize_bilingual(t["content"]) for t in turns]
    doc_freq: collections.Counter[str] = collections.Counter()
    for toks in tokenized:
        for tok in set(toks):
            doc_freq[tok] += 1
    total_docs = max(1, len(turns))
    vectors: list[dict[str, float]] = []
    for toks in tokenized:
        tf = collections.Counter(toks)
        total = max(1, len(toks))
        vec: dict[str, float] = {}
        for tok, cnt in tf.items():
            idf = math.log((1 + total_docs) / (1 + doc_freq[tok])) + 1.0
            vec[tok] = (cnt / total) * idf
        vectors.append(vec)
    return vectors, tokenized


def _cosine(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a.keys()) & set(vec_b.keys())
    if not common:
        return 0.0
    dot = sum(vec_a[k] * vec_b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _merge_vectors(vecs: list[dict[str, float]]) -> dict[str, float]:
    acc: dict[str, float] = {}
    if not vecs:
        return acc
    for v in vecs:
        for k, val in v.items():
            acc[k] = acc.get(k, 0.0) + val
    count = len(vecs)
    return {k: val / count for k, val in acc.items()}


def _has_shift_cue(text: str) -> str | None:
    low = text.lower()
    for cue in _SHIFT_CUES:
        if cue in low or cue in text:
            return cue
    return None


def _extract_keywords(vec: dict[str, float], limit: int = 4) -> list[str]:
    ranked = sorted(vec.items(), key=lambda kv: (-kv[1], kv[0]))
    return [k for k, _ in ranked[:limit]]


def _thread_cohesion(vectors: list[dict[str, float]]) -> float:
    if len(vectors) <= 1:
        return 1.0
    centroid = _merge_vectors(vectors)
    sims = [_cosine(v, centroid) for v in vectors]
    return round(sum(sims) / len(sims), 3) if sims else 0.0


def _build_thread_object(thread_id: str, turns: list[dict[str, Any]], vectors: list[dict[str, float]]) -> dict[str, Any]:
    centroid = _merge_vectors(vectors)
    keywords = _extract_keywords(centroid, limit=4)
    label = " / ".join(keywords[:3]) if keywords else "general"
    participants: list[str] = []
    for t in turns:
        spk = t["speaker"]
        if spk != "Unknown" and spk not in participants:
            participants.append(spk)
    indices = [t["index"] for t in turns]
    return {
        "thread_id": thread_id,
        "label": label,
        "keywords": keywords,
        "turn_count": len(turns),
        "turn_indices": indices,
        "start_index": min(indices),
        "end_index": max(indices),
        "participants": participants,
        "cohesion": _thread_cohesion(vectors),
        "turns": turns,
    }


def score_topic_shifts(
    messages: list[dict[str, Any]] | None = None,
    transcript: str | None = None,
    window_size: int = 2,
) -> dict[str, Any]:
    """Compute sliding-window TF-IDF cosine similarity curve and shift cues."""
    if window_size < 1 or window_size > 5:
        raise ValueError("window_size must be between 1 and 5")
    turns = _normalize_turns(messages, transcript)
    vectors, _ = _build_tfidf_vectors(turns)
    boundaries: list[dict[str, Any]] = []

    for pos in range(1, len(turns)):
        left = _merge_vectors(vectors[max(0, pos - window_size) : pos])
        right = _merge_vectors(vectors[pos : min(len(turns), pos + window_size)])
        sim = round(_cosine(left, right), 4)
        cue = _has_shift_cue(turns[pos]["content"])
        boundaries.append({
            "before_turn_index": turns[pos]["index"],
            "similarity": sim,
            "transition_cue": cue,
            "speaker": turns[pos]["speaker"],
        })

    sims = [b["similarity"] for b in boundaries]
    mean_sim = sum(sims) / len(sims) if sims else 1.0
    if len(sims) >= 2:
        var = sum((s - mean_sim) ** 2 for s in sims) / len(sims)
        std = math.sqrt(var)
    else:
        std = 0.0

    candidates: list[int] = []
    for b in boundaries:
        z = (b["similarity"] - mean_sim) / std if std > 1e-6 else 0.0
        b["z_score"] = round(z, 3)
        if b["transition_cue"] is not None or b["similarity"] < 0.18 or z < -1.0:
            candidates.append(b["before_turn_index"])

    return {
        "turn_count": len(turns),
        "window_size": window_size,
        "mean_similarity": round(mean_sim, 4),
        "std_similarity": round(std, 4),
        "boundaries": boundaries,
        "candidate_splits": candidates,
    }


def merge_short_threads(threads: list[dict[str, Any]], min_turns: int = 2) -> dict[str, Any]:
    """Merge threads shorter than min_turns into the best-matching neighbor thread."""
    if not isinstance(threads, list):
        raise ValueError("threads must be a list of thread objects")
    if min_turns < 1:
        raise ValueError("min_turns must be >= 1")
    if len(threads) <= 1 or min_turns == 1:
        return {"merged_count": 0, "threads": threads}

    working: list[dict[str, Any]] = [dict(t) for t in threads]
    merged_count = 0

    def _kw_overlap(a: dict[str, Any], b: dict[str, Any]) -> int:
        return len(set(a.get("keywords", [])) & set(b.get("keywords", [])))

    idx = 0
    while idx < len(working) and len(working) > 1:
        cur = working[idx]
        if int(cur.get("turn_count", len(cur.get("turns", [])))) >= min_turns:
            idx += 1
            continue
        if idx == 0:
            target_idx = 1
        elif idx == len(working) - 1:
            target_idx = idx - 1
        else:
            left_ov = _kw_overlap(cur, working[idx - 1])
            right_ov = _kw_overlap(cur, working[idx + 1])
            target_idx = idx - 1 if left_ov >= right_ov else idx + 1

        target = working[target_idx]
        combined_turns = sorted(
            list(target.get("turns", [])) + list(cur.get("turns", [])),
            key=lambda x: x.get("index", 0),
        )
        vecs, _ = _build_tfidf_vectors(combined_turns) if combined_turns else ([], [])
        working[target_idx] = _build_thread_object(target.get("thread_id", f"T{target_idx + 1:02d}"), combined_turns, vecs)
        working.pop(idx)
        merged_count += 1
        if target_idx < idx:
            idx = max(0, idx - 1)

    for num, th in enumerate(working, start=1):
        th["thread_id"] = f"T{num:02d}"
    return {"merged_count": merged_count, "thread_count": len(working), "threads": working}


def split_topic_threads(
    messages: list[dict[str, Any]] | None = None,
    transcript: str | None = None,
    similarity_threshold: float = 0.18,
    min_thread_turns: int = 2,
    window_size: int = 2,
) -> dict[str, Any]:
    """Split a conversation into contiguous topic sub-threads with labels and cohesion."""
    if not (0.0 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.0 and 1.0")
    turns = _normalize_turns(messages, transcript)
    vectors, _ = _build_tfidf_vectors(turns)

    split_positions: list[int] = [0]
    for pos in range(1, len(turns)):
        left = _merge_vectors(vectors[max(0, pos - window_size) : pos])
        right = _merge_vectors(vectors[pos : min(len(turns), pos + window_size)])
        sim = _cosine(left, right)
        cue = _has_shift_cue(turns[pos]["content"])
        if cue is not None or sim < similarity_threshold:
            split_positions.append(pos)

    raw_threads: list[dict[str, Any]] = []
    for i, start in enumerate(split_positions):
        end = split_positions[i + 1] if i + 1 < len(split_positions) else len(turns)
        seg_turns = turns[start:end]
        seg_vecs = vectors[start:end]
        raw_threads.append(_build_thread_object(f"T{i + 1:02d}", seg_turns, seg_vecs))

    merged = merge_short_threads(raw_threads, min_turns=min_thread_turns)
    return {
        "turn_count": len(turns),
        "thread_count": len(merged["threads"]),
        "merged_fragments": merged["merged_count"],
        "similarity_threshold": similarity_threshold,
        "threads": merged["threads"],
    }


def cluster_interleaved_turns(
    messages: list[dict[str, Any]] | None = None,
    transcript: str | None = None,
    similarity_threshold: float = 0.22,
) -> dict[str, Any]:
    """Cluster interleaved turns across alternating topics into non-contiguous topic buckets."""
    if not (0.0 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.0 and 1.0")
    turns = _normalize_turns(messages, transcript)
    vectors, _ = _build_tfidf_vectors(turns)

    clusters: list[dict[str, Any]] = []
    assignments: list[int] = []

    for turn, vec in zip(turns, vectors):
        best_idx = -1
        best_sim = -1.0
        for cid, cluster in enumerate(clusters):
            sim = _cosine(vec, cluster["centroid"])
            if sim >= similarity_threshold and sim > best_sim:
                best_sim = sim
                best_idx = cid
        if best_idx == -1:
            clusters.append({"turns": [turn], "vecs": [vec], "centroid": dict(vec)})
            assignments.append(len(clusters) - 1)
        else:
            cl = clusters[best_idx]
            cl["turns"].append(turn)
            cl["vecs"].append(vec)
            cl["centroid"] = _merge_vectors(cl["vecs"])
            assignments.append(best_idx)

    switch_count = sum(1 for i in range(1, len(assignments)) if assignments[i] != assignments[i - 1])
    is_interleaved = False
    seen_closed: set[int] = set()
    for i, cid in enumerate(assignments):
        if i > 0 and cid != assignments[i - 1]:
            seen_closed.add(assignments[i - 1])
        if cid in seen_closed:
            is_interleaved = True
            break

    thread_objs = [
        _build_thread_object(f"C{idx + 1:02d}", cl["turns"], cl["vecs"])
        for idx, cl in enumerate(clusters)
    ]
    return {
        "turn_count": len(turns),
        "cluster_count": len(thread_objs),
        "topic_switch_count": switch_count,
        "is_interleaved": is_interleaved,
        "turn_assignments": assignments,
        "threads": thread_objs,
    }


def export_threaded_outline(
    threads: list[dict[str, Any]],
    fmt: str = "markdown",
    title: str = "Threaded Topic Outline",
) -> dict[str, Any]:
    """Export contiguous or clustered topic threads as a Markdown or JSON outline."""
    if not isinstance(threads, list):
        raise ValueError("threads must be a list of thread objects")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        outline = {
            "title": title,
            "thread_count": len(threads),
            "threads": [
                {
                    "thread_id": t.get("thread_id"),
                    "label": t.get("label"),
                    "keywords": t.get("keywords", []),
                    "turn_count": t.get("turn_count", len(t.get("turns", []))),
                    "turn_indices": t.get("turn_indices", []),
                    "participants": t.get("participants", []),
                    "cohesion": t.get("cohesion", 0.0),
                }
                for t in threads
            ],
        }
        return {"format": "json", "rendered": json.dumps(outline, ensure_ascii=False, indent=2), "outline": outline}

    lines = [f"# {title}", f"_Topics detected: {len(threads)}_"]
    for t in threads:
        kws = ", ".join(t.get("keywords", []))
        parts = ", ".join(t.get("participants", []))
        lines.append("")
        lines.append(f"## {t.get('thread_id', 'T')} — {t.get('label', 'topic')} ({t.get('turn_count', 0)} turns)")
        lines.append(f"- **Keywords**: {kws or 'n/a'} | **Cohesion**: {t.get('cohesion', 0.0)} | **Participants**: {parts or 'n/a'}")
        for turn in t.get("turns", []):
            excerpt = str(turn.get("content", ""))[:140]
            spk = turn.get("speaker", "Unknown")
            lines.append(f"  - `[#{turn.get('index', 0)}]` **{spk}**: {excerpt}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "split_topic_threads":
            result = split_topic_threads(
                messages=payload.get("messages"),
                transcript=payload.get("transcript"),
                similarity_threshold=float(payload.get("similarity_threshold", 0.18)),
                min_thread_turns=int(payload.get("min_thread_turns", 2)),
                window_size=int(payload.get("window_size", 2)),
            )
        elif name == "score_topic_shifts":
            result = score_topic_shifts(
                messages=payload.get("messages"),
                transcript=payload.get("transcript"),
                window_size=int(payload.get("window_size", 2)),
            )
        elif name == "cluster_interleaved_turns":
            result = cluster_interleaved_turns(
                messages=payload.get("messages"),
                transcript=payload.get("transcript"),
                similarity_threshold=float(payload.get("similarity_threshold", 0.22)),
            )
        elif name == "merge_short_threads":
            result = merge_short_threads(
                threads=payload["threads"],
                min_turns=int(payload.get("min_turns", 2)),
            )
        elif name == "export_threaded_outline":
            result = export_threaded_outline(
                threads=payload["threads"],
                fmt=str(payload.get("fmt", "markdown")),
                title=str(payload.get("title", "Threaded Topic Outline")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Topic thread splitter and interleaved clusterer")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to call")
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
