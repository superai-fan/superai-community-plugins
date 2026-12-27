"""Pure-stdlib multi-algorithm fuzzy string matcher, phonetic coder, and autocomplete ranker."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-fuzzy-match-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_strings",
        "description": "Compute Jaro-Winkler, Damerau-Levenshtein, trigram Jaccard, Soundex, and subsequence scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "string"},
                "b": {"type": "string"},
                "case_sensitive": {"type": "boolean"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "rank_candidates",
        "description": "Rank candidate strings against a query using selected or hybrid fuzzy algorithms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "candidates": {"type": "array", "items": {"type": "string"}},
                "algorithm": {"type": "string", "enum": ["hybrid", "jaro_winkler", "damerau", "trigram", "subsequence"]},
                "top_k": {"type": "integer"},
                "min_score": {"type": "number"},
            },
            "required": ["query", "candidates"],
        },
    },
    {
        "name": "phonetic_encode",
        "description": "Encode terms with Soundex and Metaphone-lite and group phonetic collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "terms": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["terms"],
        },
    },
    {
        "name": "find_duplicate_pairs",
        "description": "Find near-duplicate string pairs and transitive clusters above a similarity threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "string"}},
                "threshold": {"type": "number"},
                "algorithm": {"type": "string", "enum": ["hybrid", "jaro_winkler", "damerau", "trigram"]},
            },
            "required": ["items"],
        },
    },
    {
        "name": "autocomplete_filter",
        "description": "Filter and rank autocomplete entries with prefix, word-boundary, and subsequence bonuses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "entries": {"type": "array", "items": {"type": "string"}},
                "top_k": {"type": "integer"},
            },
            "required": ["query", "entries"],
        },
    },
]


def _jaro_similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if la == 0 or lb == 0:
        return 0.0
    window = max(0, max(la, lb) // 2 - 1)
    a_matched = [False] * la
    b_matched = [False] * lb
    matches = 0
    for i in range(la):
        lo = max(0, i - window)
        hi = min(lb, i + window + 1)
        for j in range(lo, hi):
            if not b_matched[j] and a[i] == b[j]:
                a_matched[i] = True
                b_matched[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    t = 0
    k = 0
    for i in range(la):
        if a_matched[i]:
            while not b_matched[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
    transpositions = t / 2.0
    return (matches / la + matches / lb + (matches - transpositions) / matches) / 3.0


def _jaro_winkler(a: str, b: str, prefix_weight: float = 0.1) -> float:
    jaro = _jaro_similarity(a, b)
    prefix = 0
    for ca, cb in zip(a[:4], b[:4]):
        if ca == cb:
            prefix += 1
        else:
            break
    return min(1.0, jaro + prefix * prefix_weight * (1.0 - jaro))


def _damerau_levenshtein(a: str, b: str) -> int:
    la, lb = len(a), len(b)
    if a == b:
        return 0
    if la == 0:
        return lb
    if lb == 0:
        return la
    dp = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        dp[i][0] = i
    for j in range(lb + 1):
        dp[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            val = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                val = min(val, dp[i - 2][j - 2] + 1)
            dp[i][j] = val
    return dp[la][lb]


def _damerau_similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    denom = max(len(a), len(b))
    return max(0.0, 1.0 - _damerau_levenshtein(a, b) / denom) if denom else 1.0


def _trigrams(text: str) -> set[str]:
    if not text:
        return set()
    padded = f"  {text} "
    if len(padded) < 3:
        return {padded}
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def _trigram_jaccard(a: str, b: str) -> float:
    if a == b:
        return 1.0
    ta, tb = _trigrams(a), _trigrams(b)
    union = ta | tb
    return len(ta & tb) / len(union) if union else 1.0


def _subsequence_score(query: str, target: str) -> tuple[float, list[int]]:
    if not query:
        return 1.0, []
    if not target:
        return 0.0, []
    indices: list[int] = []
    q_idx = 0
    for t_idx, ch in enumerate(target):
        if q_idx < len(query) and ch == query[q_idx]:
            indices.append(t_idx)
            q_idx += 1
    if q_idx < len(query):
        return 0.0, []
    # Base coverage + consecutive/boundary/prefix bonuses
    raw = 0.55
    if indices[0] == 0:
        raw += 0.20
    consecutive = sum(1 for i in range(1, len(indices)) if indices[i] == indices[i - 1] + 1)
    boundaries = sum(1 for idx in indices if idx == 0 or target[idx - 1] in "_-./ ")
    raw += 0.15 * (consecutive / max(1, len(query) - 1)) if len(query) > 1 else 0.10
    raw += 0.10 * (boundaries / len(query))
    length_penalty = min(0.18, max(0.0, (len(target) - len(query)) / max(1, len(target))) * 0.18)
    return max(0.0, min(1.0, raw - length_penalty)), indices


def _soundex(word: str) -> str:
    letters = re.sub(r"[^A-Za-z]", "", word).upper()
    if not letters:
        return "0000"
    table = {
        "B": "1", "F": "1", "P": "1", "V": "1",
        "C": "2", "G": "2", "J": "2", "K": "2", "Q": "2", "S": "2", "X": "2", "Z": "2",
        "D": "3", "T": "3",
        "L": "4",
        "M": "5", "N": "5",
        "R": "6",
    }
    first = letters[0]
    digits: list[str] = []
    prev = table.get(first, "0")
    for ch in letters[1:]:
        code = table.get(ch, "0")
        if code != "0" and code != prev:
            digits.append(code)
        prev = code
    return (first + "".join(digits) + "000")[:4]


def _metaphone_lite(word: str) -> str:
    s = re.sub(r"[^A-Za-z]", "", word).upper()
    if not s:
        return ""
    # Collapse simple English phonetic equivalences
    s = re.sub(r"^(KN|GN|PN|WR)", lambda m: m.group(1)[1:], s)
    s = s.replace("PH", "F").replace("SH", "X").replace("CH", "X").replace("TH", "0")
    s = s.replace("CK", "K").replace("QU", "KW").replace("Z", "S").replace("C", "K")
    dedup = [s[0]]
    for ch in s[1:]:
        if ch != dedup[-1]:
            dedup.append(ch)
    out = dedup[0] + "".join(ch for ch in dedup[1:] if ch not in "AEIOU")
    return out[:6]


def _score_pair(a: str, b: str, algorithm: str) -> tuple[float, list[int]]:
    if algorithm == "jaro_winkler":
        return _jaro_winkler(a, b), []
    if algorithm == "damerau":
        return _damerau_similarity(a, b), []
    if algorithm == "trigram":
        return _trigram_jaccard(a, b), []
    if algorithm == "subsequence":
        return _subsequence_score(a, b)
    # Hybrid blend (symmetric edit/phonetic similarity plus subsequence bonus)
    jw = _jaro_winkler(a, b)
    dl = _damerau_similarity(a, b)
    tg = _trigram_jaccard(a, b)
    sub, idxs = _subsequence_score(a, b)
    base_score = 0.40 * jw + 0.35 * dl + 0.25 * tg
    score = max(base_score, 0.72 * sub)
    return score, idxs


def compare_strings(a: str, b: str, case_sensitive: bool = False) -> dict[str, Any]:
    """Compare two strings using multiple fuzzy and phonetic metrics."""
    if not isinstance(a, str) or not isinstance(b, str):
        raise ValueError("a and b must be strings")
    sa = a if case_sensitive else a.lower()
    sb = b if case_sensitive else b.lower()
    dl_dist = _damerau_levenshtein(sa, sb)
    sub_score, sub_indices = _subsequence_score(sa, sb)
    sx_a, sx_b = _soundex(a), _soundex(b)
    mp_a, mp_b = _metaphone_lite(a), _metaphone_lite(b)
    hybrid, _ = _score_pair(sa, sb, "hybrid")
    return {
        "exact_match": sa == sb,
        "jaro": round(_jaro_similarity(sa, sb), 4),
        "jaro_winkler": round(_jaro_winkler(sa, sb), 4),
        "damerau_distance": dl_dist,
        "damerau_similarity": round(_damerau_similarity(sa, sb), 4),
        "trigram_jaccard": round(_trigram_jaccard(sa, sb), 4),
        "subsequence_score": round(sub_score, 4),
        "subsequence_indices": sub_indices,
        "soundex": [sx_a, sx_b],
        "soundex_match": sx_a == sx_b,
        "metaphone_lite": [mp_a, mp_b],
        "hybrid_score": round(hybrid, 4),
    }


def rank_candidates(
    query: str,
    candidates: list[str],
    algorithm: str = "hybrid",
    top_k: int = 10,
    min_score: float = 0.0,
) -> dict[str, Any]:
    """Rank candidate strings against a query."""
    if algorithm not in ("hybrid", "jaro_winkler", "damerau", "trigram", "subsequence"):
        raise ValueError(f"Unsupported algorithm: {algorithm!r}")
    if not isinstance(candidates, list):
        raise ValueError("candidates must be a list of strings")
    q_norm = query.lower()
    scored: list[dict[str, Any]] = []
    for cand in candidates:
        c_str = str(cand)
        sc, idxs = _score_pair(q_norm, c_str.lower(), algorithm)
        if sc >= min_score:
            entry: dict[str, Any] = {"candidate": c_str, "score": round(sc, 4)}
            if idxs:
                entry["matched_indices"] = idxs
            scored.append(entry)
    scored.sort(key=lambda r: (-r["score"], r["candidate"]))
    return {"query": query, "algorithm": algorithm, "total_candidates": len(candidates), "matches": scored[: max(1, top_k)]}


def phonetic_encode(terms: list[str]) -> dict[str, Any]:
    """Encode terms into Soundex and Metaphone-lite codes and group collisions."""
    if not isinstance(terms, list):
        raise ValueError("terms must be a list of strings")
    encodings: list[dict[str, str]] = []
    soundex_groups: dict[str, list[str]] = {}
    meta_groups: dict[str, list[str]] = {}
    for term in terms:
        t = str(term)
        sx = _soundex(t)
        mp = _metaphone_lite(t)
        encodings.append({"term": t, "soundex": sx, "metaphone_lite": mp})
        soundex_groups.setdefault(sx, []).append(t)
        if mp:
            meta_groups.setdefault(mp, []).append(t)
    return {
        "count": len(terms),
        "encodings": encodings,
        "soundex_collisions": {k: v for k, v in soundex_groups.items() if len(v) > 1},
        "metaphone_collisions": {k: v for k, v in meta_groups.items() if len(v) > 1},
    }


def find_duplicate_pairs(
    items: list[str],
    threshold: float = 0.78,
    algorithm: str = "hybrid",
) -> dict[str, Any]:
    """Find near-duplicate string pairs and transitive duplicate clusters."""
    if algorithm not in ("hybrid", "jaro_winkler", "damerau", "trigram"):
        raise ValueError(f"Unsupported algorithm: {algorithm!r}")
    if not isinstance(items, list):
        raise ValueError("items must be a list of strings")
    if not (0.0 <= threshold <= 1.0):
        raise ValueError("threshold must be in [0, 1]")

    pairs: list[dict[str, Any]] = []
    parent = list(range(len(items)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(items)):
        ai = str(items[i]).lower()
        for j in range(i + 1, len(items)):
            aj = str(items[j]).lower()
            sc, _ = _score_pair(ai, aj, algorithm)
            if sc >= threshold:
                pairs.append({"a": str(items[i]), "b": str(items[j]), "score": round(sc, 4)})
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[ri] = rj

    pairs.sort(key=lambda p: -p["score"])
    group_map: dict[int, list[str]] = {}
    for idx, item in enumerate(items):
        group_map.setdefault(find(idx), []).append(str(item))
    clusters = [grp for grp in group_map.values() if len(grp) > 1]
    return {"item_count": len(items), "pair_count": len(pairs), "pairs": pairs, "clusters": clusters}


def autocomplete_filter(query: str, entries: list[str], top_k: int = 10) -> dict[str, Any]:
    """Rank autocomplete suggestions favoring prefix, word-boundary, and subsequence hits."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of strings")
    q = query.strip().lower()
    if not q:
        return {"query": query, "matches": [{"entry": str(e), "score": 1.0, "match_type": "all"} for e in entries[:top_k]]}

    ranked: list[dict[str, Any]] = []
    for raw in entries:
        text = str(raw)
        low = text.lower()
        if low == q:
            ranked.append({"entry": text, "score": 1.0, "match_type": "exact", "matched_indices": list(range(len(q)))})
        elif low.startswith(q):
            sc = round(0.92 + 0.07 * (len(q) / max(1, len(low))), 4)
            ranked.append({"entry": text, "score": sc, "match_type": "prefix", "matched_indices": list(range(len(q)))})
        elif q in low:
            pos = low.index(q)
            at_boundary = pos > 0 and low[pos - 1] in " _-./"
            sc = round((0.82 if at_boundary else 0.72) + 0.05 * (len(q) / max(1, len(low))), 4)
            ranked.append({"entry": text, "score": sc, "match_type": "boundary" if at_boundary else "substring", "matched_indices": list(range(pos, pos + len(q)))})
        else:
            sub_sc, idxs = _subsequence_score(q, low)
            if sub_sc > 0:
                ranked.append({"entry": text, "score": round(sub_sc * 0.70, 4), "match_type": "subsequence", "matched_indices": idxs})
    ranked.sort(key=lambda r: (-r["score"], len(r["entry"]), r["entry"]))
    return {"query": query, "match_count": len(ranked), "matches": ranked[: max(1, top_k)]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compare_strings":
            res = compare_strings(a=args["a"], b=args["b"], case_sensitive=bool(args.get("case_sensitive", False)))
        elif tool_name == "rank_candidates":
            res = rank_candidates(
                query=args["query"],
                candidates=args["candidates"],
                algorithm=str(args.get("algorithm", "hybrid")),
                top_k=int(args.get("top_k", 10)),
                min_score=float(args.get("min_score", 0.0)),
            )
        elif tool_name == "phonetic_encode":
            res = phonetic_encode(terms=args["terms"])
        elif tool_name == "find_duplicate_pairs":
            res = find_duplicate_pairs(
                items=args["items"],
                threshold=float(args.get("threshold", 0.78)),
                algorithm=str(args.get("algorithm", "hybrid")),
            )
        elif tool_name == "autocomplete_filter":
            res = autocomplete_filter(
                query=args["query"],
                entries=args["entries"],
                top_k=int(args.get("top_k", 10)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-algorithm fuzzy string matcher")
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
