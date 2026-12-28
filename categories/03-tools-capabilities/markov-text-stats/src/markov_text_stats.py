"""Pure-stdlib statistical text profiler: n-grams, Zipf, readability, diversity, burstiness."""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-markov-text-stats"

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?")
_SENT_RE = re.compile(r"[.!?]+(?:\s+|$)")
_VOWEL_GROUP_RE = re.compile(r"[aeiouy]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "ngram_profile",
        "description": "Compute word or character n-gram frequencies, Shannon entropy, and Markov transitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "n": {"type": "integer"},
                "mode": {"type": "string", "enum": ["word", "char"]},
                "top_k": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "zipf_analysis",
        "description": "Estimate Zipf power-law log-log slope and R-squared goodness of fit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "readability_scores",
        "description": "Compute Flesch Reading Ease, Flesch-Kincaid Grade, ARI, and Coleman-Liau scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "lexical_diversity",
        "description": "Compute TTR, root TTR, hapax legomena ratio, and MTLD-lite diversity metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "ttr_threshold": {"type": "number"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "term_burstiness",
        "description": "Compute inter-arrival burstiness B = (sigma - mu)/(sigma + mu) for repeated words.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "min_count": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
]


def _tokenize_words(text: str) -> list[str]:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    return [m.group(0).lower() for m in _WORD_RE.finditer(text)]


def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    groups = _VOWEL_GROUP_RE.findall(w)
    count = len(groups)
    if w.endswith("e") and not w.endswith(("le", "ye")) and count > 1:
        count -= 1
    return max(1, count)


def _shannon_entropy(counter: Counter[Any]) -> float:
    total = sum(counter.values())
    if total == 0:
        return 0.0
    return -sum((c / total) * math.log2(c / total) for c in counter.values())


def ngram_profile(text: str, n: int = 2, mode: str = "word", top_k: int = 10) -> dict[str, Any]:
    """Compute top n-grams, Shannon entropy, and bigram Markov transitions."""
    if n < 1 or n > 5:
        raise ValueError("n must be between 1 and 5")
    if mode not in ("word", "char"):
        raise ValueError("mode must be 'word' or 'char'")
    if mode == "word":
        seq = _tokenize_words(text)
        grams = [" ".join(seq[i : i + n]) for i in range(max(0, len(seq) - n + 1))]
    else:
        if not isinstance(text, str):
            raise ValueError("text must be a string")
        grams = [text[i : i + n] for i in range(max(0, len(text) - n + 1))]

    counts = Counter(grams)
    total = sum(counts.values())
    top = [{"ngram": g, "count": c, "ratio": round(c / total, 4)} for g, c in counts.most_common(max(1, top_k))]

    # Markov transition table for order-1 next-item probabilities
    trans_counts: dict[str, Counter[str]] = {}
    if mode == "word":
        for a, b in zip(seq, seq[1:]):
            trans_counts.setdefault(a, Counter())[b] += 1
    else:
        for a, b in zip(text, text[1:]):
            trans_counts.setdefault(a, Counter())[b] += 1
    transitions = {
        src: {dst: round(cnt / sum(c.values()), 4) for dst, cnt in c.most_common(3)}
        for src, c in list(sorted(trans_counts.items(), key=lambda kv: -sum(kv[1].values())))[:8]
    }

    return {
        "mode": mode,
        "n": n,
        "total_ngrams": total,
        "unique_ngrams": len(counts),
        "entropy_bits": round(_shannon_entropy(counts), 4),
        "top_ngrams": top,
        "sample_transitions": transitions,
    }


def zipf_analysis(text: str, top_k: int = 15) -> dict[str, Any]:
    """Fit log-log Zipf law slope and R-squared over word frequencies."""
    words = _tokenize_words(text)
    if not words:
        return {"word_count": 0, "unique_words": 0, "zipf_slope": 0.0, "r_squared": 0.0, "ranked_terms": []}
    counts = Counter(words).most_common()
    xs = [math.log(rank) for rank in range(1, len(counts) + 1)]
    ys = [math.log(freq) for _, freq in counts]
    slope = 0.0
    r2 = 0.0
    if len(xs) >= 2:
        mx = statistics.fmean(xs)
        my = statistics.fmean(ys)
        denom = sum((x - mx) ** 2 for x in xs)
        if denom > 0:
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
            intercept = my - slope * mx
            ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
            ss_tot = sum((y - my) ** 2 for y in ys)
            r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
    ranked = [
        {"rank": i + 1, "term": term, "count": freq, "ratio": round(freq / len(words), 4)}
        for i, (term, freq) in enumerate(counts[: max(1, top_k)])
    ]
    return {
        "word_count": len(words),
        "unique_words": len(counts),
        "zipf_slope": round(slope, 4),
        "r_squared": round(max(0.0, r2), 4),
        "ranked_terms": ranked,
    }


def readability_scores(text: str) -> dict[str, Any]:
    """Compute Flesch Reading Ease, Flesch-Kincaid Grade, ARI, and Coleman-Liau indices."""
    words = _tokenize_words(text)
    if not words:
        return {"word_count": 0, "sentence_count": 0, "flesch_reading_ease": 0.0, "flesch_kincaid_grade": 0.0, "ari": 0.0, "coleman_liau": 0.0}
    sentences = [s for s in _SENT_RE.split(text.strip()) if s.strip()]
    sent_count = max(1, len(sentences))
    word_count = len(words)
    chars_alnum = sum(len(re.sub(r"[^A-Za-z0-9]", "", w)) for w in words)
    syllables = sum(_count_syllables(w) for w in words)

    wps = word_count / sent_count
    spw = syllables / word_count
    cpw = chars_alnum / word_count

    flesch = 206.835 - 1.015 * wps - 84.6 * spw
    fk_grade = 0.39 * wps + 11.8 * spw - 15.59
    ari = 4.71 * cpw + 0.5 * wps - 21.43
    l_per_100 = (chars_alnum / word_count) * 100.0
    s_per_100 = (sent_count / word_count) * 100.0
    cli = 0.0588 * l_per_100 - 0.296 * s_per_100 - 15.8

    band = "very_easy" if flesch >= 80 else ("standard" if flesch >= 60 else ("fairly_difficult" if flesch >= 40 else "difficult"))
    return {
        "word_count": word_count,
        "sentence_count": sent_count,
        "syllable_count": syllables,
        "avg_words_per_sentence": round(wps, 2),
        "avg_syllables_per_word": round(spw, 2),
        "flesch_reading_ease": round(flesch, 2),
        "flesch_kincaid_grade": round(fk_grade, 2),
        "ari": round(ari, 2),
        "coleman_liau": round(cli, 2),
        "difficulty_band": band,
    }


def _mtld_one_pass(tokens: list[str], threshold: float) -> float:
    factors = 0.0
    seen: set[str] = set()
    cur_len = 0
    for tok in tokens:
        cur_len += 1
        seen.add(tok)
        ttr = len(seen) / cur_len
        if ttr <= threshold:
            factors += 1.0
            seen.clear()
            cur_len = 0
    if cur_len > 0:
        ttr = len(seen) / cur_len
        factors += (1.0 - ttr) / max(1e-9, 1.0 - threshold)
    return (len(tokens) / factors) if factors > 0 else float(len(tokens))


def lexical_diversity(text: str, ttr_threshold: float = 0.72) -> dict[str, Any]:
    """Compute TTR, root TTR, hapax ratio, and MTLD-lite diversity metrics."""
    if not (0.2 < ttr_threshold < 0.99):
        raise ValueError("ttr_threshold must be between 0.2 and 0.99")
    words = _tokenize_words(text)
    if not words:
        return {"word_count": 0, "unique_words": 0, "ttr": 0.0, "root_ttr": 0.0, "hapax_ratio": 0.0, "mtld_lite": 0.0}
    counts = Counter(words)
    n = len(words)
    v = len(counts)
    hapax = sum(1 for c in counts.values() if c == 1)
    fwd = _mtld_one_pass(words, ttr_threshold)
    bwd = _mtld_one_pass(list(reversed(words)), ttr_threshold)
    return {
        "word_count": n,
        "unique_words": v,
        "ttr": round(v / n, 4),
        "root_ttr": round(v / math.sqrt(n), 4),
        "hapax_count": hapax,
        "hapax_ratio": round(hapax / v, 4),
        "mtld_lite": round((fwd + bwd) / 2.0, 2),
    }


def term_burstiness(text: str, min_count: int = 3, top_k: int = 10) -> dict[str, Any]:
    """Compute inter-arrival burstiness B = (sigma - mu)/(sigma + mu) for repeated words."""
    words = _tokenize_words(text)
    positions: dict[str, list[int]] = {}
    for idx, w in enumerate(words):
        positions.setdefault(w, []).append(idx)
    entries: list[dict[str, Any]] = []
    for term, idxs in positions.items():
        if len(idxs) < max(3, min_count):
            continue
        gaps = [idxs[i] - idxs[i - 1] for i in range(1, len(idxs))]
        mu = statistics.fmean(gaps)
        sigma = statistics.pstdev(gaps)
        b = (sigma - mu) / (sigma + mu) if (sigma + mu) > 0 else 0.0
        entries.append({
            "term": term,
            "count": len(idxs),
            "mean_gap": round(mu, 2),
            "gap_stdev": round(sigma, 2),
            "burstiness": round(b, 4),
        })
    entries.sort(key=lambda e: (-e["burstiness"], -e["count"], e["term"]))
    return {"word_count": len(words), "term_count": len(entries), "terms": entries[: max(1, top_k)]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "ngram_profile":
            res = ngram_profile(
                text=args["text"],
                n=int(args.get("n", 2)),
                mode=str(args.get("mode", "word")),
                top_k=int(args.get("top_k", 10)),
            )
        elif tool_name == "zipf_analysis":
            res = zipf_analysis(text=args["text"], top_k=int(args.get("top_k", 15)))
        elif tool_name == "readability_scores":
            res = readability_scores(text=args["text"])
        elif tool_name == "lexical_diversity":
            res = lexical_diversity(text=args["text"], ttr_threshold=float(args.get("ttr_threshold", 0.72)))
        elif tool_name == "term_burstiness":
            res = term_burstiness(
                text=args["text"],
                min_count=int(args.get("min_count", 3)),
                top_k=int(args.get("top_k", 10)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Statistical text profiler")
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
