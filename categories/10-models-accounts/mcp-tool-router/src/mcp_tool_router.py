"""Pure-stdlib offline natural-language-to-MCP-tool matcher and disambiguator."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-mcp-tool-router"

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*|[\u4e00-\u9fff]")
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])[+-]?\d+(?:\.\d+)?(?![A-Za-z0-9_])")
_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL_RE = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
_QUOTED_RE = re.compile(r'"([^"]+)"|\'([^\']+)\'')

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "route_query",
        "description": "Rank candidate MCP tools for a natural-language query with confidence and margin alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "tools": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
                "margin_threshold": {"type": "number"},
            },
            "required": ["query", "tools"],
        },
    },
    {
        "name": "extract_arg_signals",
        "description": "Detect typed argument signals (numbers, dates, emails, URLs, quoted strings, JSON) in a query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "evaluate_routing",
        "description": "Measure top-1 and top-K routing accuracy across labeled query-tool test cases.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cases": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
                "margin_threshold": {"type": "number"},
            },
            "required": ["cases", "tools"],
        },
    },
    {
        "name": "check_ambiguity_pairs",
        "description": "Identify queries in a test list where top-1 vs top-2 margin falls below threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "string"}},
                "tools": {"type": "array", "items": {"type": "object"}},
                "margin_threshold": {"type": "number"},
            },
            "required": ["queries", "tools"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in _WORD_RE.findall(text.lower()):
        if "_" in raw:
            tokens.extend(p for p in raw.split("_") if p)
        else:
            tokens.append(raw)
    return tokens


def extract_arg_signals(query: str) -> dict[str, Any]:
    """Extract typed value cues present in a natural-language query."""
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    quoted = [m.group(1) or m.group(2) for m in _QUOTED_RE.finditer(query)]
    has_json = ("{" in query and "}" in query) or ("[" in query and "]" in query)
    signals = {
        "numbers": _NUM_RE.findall(query),
        "dates": _DATE_RE.findall(query),
        "emails": _EMAIL_RE.findall(query),
        "urls": _URL_RE.findall(query),
        "quoted": quoted,
        "has_json_like": has_json,
    }
    return {
        "signal_types": [k for k, v in signals.items() if v],
        "signals": signals,
    }


def _arg_extractability(schema: dict[str, Any] | None, sig: dict[str, Any], q_terms: set[str]) -> float:
    if not isinstance(schema, dict):
        return 0.5
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required", []) if isinstance(schema.get("required"), list) else []
    if not required:
        return 1.0
    matched = 0
    s = sig["signals"]
    for req in required:
        p = props.get(req, {}) if isinstance(props.get(req), dict) else {}
        ptype = str(p.get("type", "string")).lower()
        req_tokens = set(_tokenize(req))
        if req_tokens & q_terms:
            matched += 1
        elif ptype in ("integer", "number") and s["numbers"]:
            matched += 1
        elif ptype in ("object", "array") and s["has_json_like"]:
            matched += 1
        elif "email" in req.lower() and s["emails"]:
            matched += 1
        elif ("url" in req.lower() or "uri" in req.lower()) and s["urls"]:
            matched += 1
        elif "date" in req.lower() and s["dates"]:
            matched += 1
        elif ptype == "string" and (s["quoted"] or len(q_terms) >= 2):
            matched += 0.6
    return min(1.0, matched / len(required))


def _build_tool_docs(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    for idx, t in enumerate(tools):
        if not isinstance(t, dict):
            continue
        name = str(t.get("name", f"tool-{idx}"))
        desc = str(t.get("description", ""))
        tags = t.get("intent_tags", [])
        tag_text = " ".join(str(x) for x in tags) if isinstance(tags, list) else ""
        schema = t.get("inputSchema") if isinstance(t.get("inputSchema"), dict) else {}
        props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
        param_text = " ".join(f"{k} {v.get('description', '')}" for k, v in props.items() if isinstance(v, dict))
        full_text = f"{name} {desc} {tag_text} {param_text}"
        terms = _tokenize(full_text)
        docs.append({
            "name": name,
            "schema": schema,
            "name_terms": set(_tokenize(name)),
            "param_terms": set(_tokenize(" ".join(props.keys()))),
            "tag_terms": set(_tokenize(tag_text)),
            "terms": terms,
            "term_set": set(terms),
        })
    return docs


def _bm25_scores(q_terms: list[str], docs: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    n = len(docs)
    if not q_terms or n == 0:
        return [0.0] * n
    avg_dl = sum(len(d["terms"]) for d in docs) / n or 1.0
    df: Counter[str] = Counter()
    for d in docs:
        for term in d["term_set"]:
            df[term] += 1
    out: list[float] = []
    for d in docs:
        tf = Counter(d["terms"])
        dl = len(d["terms"])
        sc = 0.0
        for qt in q_terms:
            freq = tf.get(qt, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5))
            denom = freq + k1 * (1.0 - b + b * dl / avg_dl)
            sc += idf * (freq * (k1 + 1.0) / denom)
        out.append(sc)
    return out


def route_query(
    query: str,
    tools: list[dict[str, Any]],
    top_k: int = 3,
    margin_threshold: float = 0.12,
) -> dict[str, Any]:
    """Rank candidate MCP tools for a natural-language query."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    if not (0.0 <= margin_threshold <= 1.0):
        raise ValueError("margin_threshold must be in [0.0, 1.0]")

    docs = _build_tool_docs(tools)
    q_terms = _tokenize(query)
    q_set = set(q_terms)
    sig = extract_arg_signals(query)
    bm25_raw = _bm25_scores(q_terms, docs)
    max_bm25 = max(bm25_raw) if bm25_raw else 0.0

    ranked: list[dict[str, Any]] = []
    for doc, raw_b in zip(docs, bm25_raw):
        bm25_norm = (raw_b / max_bm25) if max_bm25 > 0 else 0.0
        name_hit = (len(q_set & doc["name_terms"]) / len(doc["name_terms"])) if doc["name_terms"] else 0.0
        tag_hit = (len(q_set & doc["tag_terms"]) / max(1, len(q_set))) if doc["tag_terms"] and q_set else 0.0
        param_hit = (len(q_set & doc["param_terms"]) / max(1, len(doc["param_terms"]))) if doc["param_terms"] else 0.0
        arg_ext = _arg_extractability(doc["schema"], sig, q_set)
        combined = 0.55 * bm25_norm + 0.20 * name_hit + 0.10 * tag_hit + 0.05 * param_hit + 0.10 * arg_ext
        ranked.append({
            "tool": doc["name"],
            "score": round(combined, 4),
            "breakdown": {
                "bm25": round(bm25_norm, 4),
                "name_overlap": round(name_hit, 4),
                "tag_overlap": round(tag_hit, 4),
                "param_overlap": round(param_hit, 4),
                "arg_extractability": round(arg_ext, 4),
            },
        })

    ranked.sort(key=lambda item: (-item["score"], item["tool"]))
    top = ranked[:top_k]
    margin = round(top[0]["score"] - top[1]["score"], 4) if len(top) >= 2 else (top[0]["score"] if top else 0.0)
    ambiguous = len(top) >= 2 and margin < margin_threshold
    return {
        "query": query,
        "top_tool": top[0]["tool"] if top else None,
        "top_score": top[0]["score"] if top else 0.0,
        "margin_to_second": margin,
        "ambiguous": ambiguous,
        "alert": f"Low routing margin ({margin:.4f} < {margin_threshold:.4f}) between '{top[0]['tool']}' and '{top[1]['tool']}'." if ambiguous else None,
        "signals": sig["signal_types"],
        "candidates": top,
    }


def evaluate_routing(
    cases: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    top_k: int = 3,
    margin_threshold: float = 0.12,
) -> dict[str, Any]:
    """Evaluate top-1 and top-K routing accuracy over labeled query cases."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a non-empty list")
    top1_hits = 0
    topk_hits = 0
    ambiguous_count = 0
    details: list[dict[str, Any]] = []

    for idx, case in enumerate(cases):
        if not isinstance(case, dict) or "query" not in case or "expected" not in case:
            raise ValueError(f"case[{idx}] must include 'query' and 'expected'")
        res = route_query(str(case["query"]), tools, top_k=top_k, margin_threshold=margin_threshold)
        expected = str(case["expected"])
        cand_names = [c["tool"] for c in res["candidates"]]
        t1 = res["top_tool"] == expected
        tk = expected in cand_names
        if t1:
            top1_hits += 1
        if tk:
            topk_hits += 1
        if res["ambiguous"]:
            ambiguous_count += 1
        details.append({
            "query": case["query"],
            "expected": expected,
            "predicted": res["top_tool"],
            "top1_correct": t1,
            "topk_correct": tk,
            "margin": res["margin_to_second"],
            "ambiguous": res["ambiguous"],
        })

    n = len(cases)
    return {
        "case_count": n,
        "top1_accuracy": round(top1_hits / n, 4),
        "topk_accuracy": round(topk_hits / n, 4),
        "ambiguous_rate": round(ambiguous_count / n, 4),
        "details": details,
    }


def check_ambiguity_pairs(
    queries: list[str],
    tools: list[dict[str, Any]],
    margin_threshold: float = 0.12,
) -> dict[str, Any]:
    """Find queries where top-1 vs top-2 score margin is below margin_threshold."""
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    flagged: list[dict[str, Any]] = []
    for q in queries:
        res = route_query(str(q), tools, top_k=2, margin_threshold=margin_threshold)
        if res["ambiguous"]:
            flagged.append({
                "query": q,
                "top_tool": res["candidates"][0]["tool"],
                "runner_up": res["candidates"][1]["tool"],
                "margin": res["margin_to_second"],
            })
    return {
        "query_count": len(queries),
        "ambiguous_count": len(flagged),
        "flagged": flagged,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "route_query":
            result = route_query(
                query=args["query"],
                tools=args["tools"],
                top_k=int(args.get("top_k", 3)),
                margin_threshold=float(args.get("margin_threshold", 0.12)),
            )
        elif tool_name == "extract_arg_signals":
            result = extract_arg_signals(args["query"])
        elif tool_name == "evaluate_routing":
            result = evaluate_routing(
                cases=args["cases"],
                tools=args["tools"],
                top_k=int(args.get("top_k", 3)),
                margin_threshold=float(args.get("margin_threshold", 0.12)),
            )
        elif tool_name == "check_ambiguity_pairs":
            result = check_ambiguity_pairs(
                queries=args["queries"],
                tools=args["tools"],
                margin_threshold=float(args.get("margin_threshold", 0.12)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline MCP tool intent router")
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
