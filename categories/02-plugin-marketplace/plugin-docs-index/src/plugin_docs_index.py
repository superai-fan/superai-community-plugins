"""Multi-plugin README/SKILL cross-catalog full-text indexer.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-docs-index"

_EN_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
_STOPWORDS = frozenset({"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "into", "your"})

_COVERAGE_CHECKS: list[tuple[str, tuple[str, ...]]] = [
    ("features", ("feature", "功能", "特性")),
    ("tools", ("tool", "工具")),
    ("cli", ("cli", "command", "命令行")),
    ("api", ("python api", "api", "示例", "example")),
    ("license", ("license", "mit", "许可证")),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_docs_index",
        "description": "Build a bilingual inverted full-text index across plugin README/SKILL documents.",
        "inputSchema": {
            "type": "object",
            "required": ["documents"],
            "properties": {
                "documents": {"type": "array"},
            },
        },
    },
    {
        "name": "search_docs_index",
        "description": "Search an inverted docs index with TF-IDF ranking and highlighted snippets.",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "index": {"type": "object"},
                "documents": {"type": "array"},
                "query": {"type": "string"},
                "top_k": {"type": "integer"},
                "category": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_doc_coverage",
        "description": "Audit plugin documentation completeness and bilingual section coverage.",
        "inputSchema": {
            "type": "object",
            "required": ["documents"],
            "properties": {
                "documents": {"type": "array"},
            },
        },
    },
    {
        "name": "generate_doc_sitemap",
        "description": "Generate a unified cross-catalog documentation sitemap with anchors.",
        "inputSchema": {
            "type": "object",
            "required": ["documents"],
            "properties": {
                "documents": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
    {
        "name": "find_broken_doc_refs",
        "description": "Detect broken internal anchor links and missing cross-plugin references.",
        "inputSchema": {
            "type": "object",
            "required": ["documents"],
            "properties": {
                "documents": {"type": "array"},
            },
        },
    },
]


def _slugify_anchor(heading: str) -> str:
    cleaned = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", heading.strip().lower())
    return re.sub(r"\s+", "-", cleaned).strip("-")


def _tokenize(text: str) -> list[str]:
    lower = text.lower()
    tokens = [tok for tok in _EN_TOKEN_RE.findall(lower) if tok not in _STOPWORDS]
    for run in _CJK_RUN_RE.findall(lower):
        if len(run) == 1:
            tokens.append(run)
        else:
            for i in range(len(run) - 1):
                tokens.append(run[i : i + 2])
    return tokens


def _extract_headings(content: str) -> list[dict[str, Any]]:
    headings: list[dict[str, Any]] = []
    in_fence = False
    for line in content.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _HEADING_RE.match(line)
        if match:
            title = match.group(2).strip()
            headings.append({"level": len(match.group(1)), "title": title, "anchor": _slugify_anchor(title)})
    return headings


def _normalize_documents(raw_docs: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_docs, list):
        raise ValueError("'documents' must be a list.")
    docs: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_docs):
        if not isinstance(item, dict):
            raise ValueError(f"Document #{idx} must be an object.")
        pid = str(item.get("plugin_id") or item.get("id") or "").strip()
        if not pid:
            raise ValueError(f"Document #{idx} requires 'plugin_id'.")
        content = str(item.get("content") or "")
        doc_kind = str(item.get("doc_type") or "README").strip().upper()
        category = str(item.get("category") or "uncategorized").strip()
        docs.append({"plugin_id": pid, "doc_type": doc_kind, "category": category, "content": content})
    return docs


def _tool_build_docs_index(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_documents(args.get("documents"))
    postings: dict[str, list[dict[str, Any]]] = {}
    doc_records: dict[str, dict[str, Any]] = {}
    total_tokens = 0

    for doc in docs:
        doc_id = f"{doc['plugin_id']}::{doc['doc_type']}"
        tokens = _tokenize(doc["content"])
        counts = Counter(tokens)
        total_tokens += len(tokens)
        headings = _extract_headings(doc["content"])
        doc_records[doc_id] = {
            "doc_id": doc_id,
            "plugin_id": doc["plugin_id"],
            "doc_type": doc["doc_type"],
            "category": doc["category"],
            "length": len(tokens),
            "headings": headings,
            "text": doc["content"],
        }
        for term, freq in counts.items():
            postings.setdefault(term, []).append({"doc_id": doc_id, "tf": freq})

    sorted_postings = {term: sorted(entries, key=lambda e: e["doc_id"]) for term, entries in sorted(postings.items())}
    return {
        "doc_count": len(doc_records),
        "vocab_size": len(sorted_postings),
        "total_tokens": total_tokens,
        "documents": doc_records,
        "postings": sorted_postings,
    }


def _make_snippet(text: str, terms: list[str], radius: int = 55) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if not flat:
        return ""
    lower = flat.lower()
    hit_pos = -1
    for term in terms:
        pos = lower.find(term)
        if pos >= 0 and (hit_pos == -1 or pos < hit_pos):
            hit_pos = pos
    if hit_pos < 0:
        snippet = flat[: radius * 2]
    else:
        start = max(0, hit_pos - radius)
        end = min(len(flat), hit_pos + radius)
        snippet = flat[start:end]
        if start > 0:
            snippet = "..." + snippet
        if end < len(flat):
            snippet = snippet + "..."
    for term in sorted(set(terms), key=len, reverse=True):
        if len(term) >= 2:
            snippet = re.sub(re.escape(term), lambda m: f"**{m.group(0)}**", snippet, flags=re.IGNORECASE)
    return snippet


def _tool_search_docs_index(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("Missing non-empty 'query'.")
    if "index" in args and isinstance(args["index"], dict):
        index = args["index"]
    elif "documents" in args:
        index = _tool_build_docs_index({"documents": args["documents"]})
    else:
        raise ValueError("Provide either 'index' or 'documents'.")

    top_k = max(1, int(args.get("top_k", 10)))
    category_filter = str(args.get("category") or "").strip().lower()
    q_terms = _tokenize(query)
    if not q_terms:
        return {"query": query, "hits": [], "total_hits": 0}

    doc_map: dict[str, dict[str, Any]] = index.get("documents", {})
    postings: dict[str, list[dict[str, Any]]] = index.get("postings", {})
    n_docs = max(1, len(doc_map))
    scores: dict[str, float] = {}
    matched_terms: dict[str, set[str]] = {}

    for term in q_terms:
        plist = postings.get(term)
        if not plist:
            continue
        idf = math.log((n_docs + 1.0) / (len(plist) + 1.0)) + 1.0
        for post in plist:
            doc_id = post["doc_id"]
            rec = doc_map.get(doc_id)
            if not rec:
                continue
            if category_filter and rec.get("category", "").lower() != category_filter:
                continue
            tf_norm = 1.0 + math.log(max(1, post["tf"]))
            scores[doc_id] = scores.get(doc_id, 0.0) + tf_norm * idf
            matched_terms.setdefault(doc_id, set()).add(term)

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    hits: list[dict[str, Any]] = []
    for doc_id, score in ranked[:top_k]:
        rec = doc_map[doc_id]
        terms_hit = sorted(matched_terms.get(doc_id, set()))
        hits.append(
            {
                "doc_id": doc_id,
                "plugin_id": rec["plugin_id"],
                "doc_type": rec["doc_type"],
                "category": rec["category"],
                "score": round(score, 4),
                "matched_terms": terms_hit,
                "snippet": _make_snippet(rec.get("text", ""), terms_hit),
            }
        )
    return {"query": query, "hits": hits, "total_hits": len(ranked)}


def _tool_audit_doc_coverage(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_documents(args.get("documents"))
    items: list[dict[str, Any]] = []
    for doc in docs:
        lower = doc["content"].lower()
        found: list[str] = []
        missing: list[str] = []
        for label, keywords in _COVERAGE_CHECKS:
            if any(kw in lower for kw in keywords):
                found.append(label)
            else:
                missing.append(label)
        has_cjk = bool(_CJK_RUN_RE.search(doc["content"]))
        has_en = bool(_EN_TOKEN_RE.search(lower))
        bilingual = has_cjk and has_en
        score = round(100.0 * (len(found) + (1 if bilingual else 0)) / (len(_COVERAGE_CHECKS) + 1), 1)
        items.append(
            {
                "plugin_id": doc["plugin_id"],
                "doc_type": doc["doc_type"],
                "coverage_pct": score,
                "bilingual": bilingual,
                "found_sections": found,
                "missing_sections": missing,
            }
        )
    avg = round(sum(i["coverage_pct"] for i in items) / max(1, len(items)), 1)
    return {
        "documents": items,
        "summary": {
            "doc_count": len(items),
            "avg_coverage_pct": avg,
            "bilingual_count": sum(1 for i in items if i["bilingual"]),
            "full_coverage_count": sum(1 for i in items if not i["missing_sections"] and i["bilingual"]),
        },
    }


def _tool_generate_doc_sitemap(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_documents(args.get("documents"))
    title = str(args.get("title") or "Plugin Documentation Sitemap").strip()
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for doc in docs:
        by_cat.setdefault(doc["category"], []).append(doc)

    entries: list[dict[str, Any]] = []
    lines = [f"# {title}", ""]
    for cat in sorted(by_cat.keys()):
        lines.append(f"## {cat}")
        lines.append("")
        for doc in sorted(by_cat[cat], key=lambda d: (d["plugin_id"], d["doc_type"])):
            headings = _extract_headings(doc["content"])
            anchors = [h["anchor"] for h in headings if h["anchor"]]
            entries.append(
                {
                    "plugin_id": doc["plugin_id"],
                    "doc_type": doc["doc_type"],
                    "category": cat,
                    "anchors": anchors,
                }
            )
            anchor_str = ", ".join(f"`#{a}`" for a in anchors[:6]) or "_no headings_"
            lines.append(f"- `{doc['plugin_id']}` ({doc['doc_type']}): {anchor_str}")
        lines.append("")

    return {"markdown": "\n".join(lines).rstrip() + "\n", "entries": entries, "category_count": len(by_cat)}


def _tool_find_broken_doc_refs(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_documents(args.get("documents"))
    anchors_by_plugin: dict[str, set[str]] = {}
    known_plugins = {d["plugin_id"] for d in docs}
    for doc in docs:
        anchors_by_plugin.setdefault(doc["plugin_id"], set()).update(
            h["anchor"] for h in _extract_headings(doc["content"]) if h["anchor"]
        )

    broken: list[dict[str, Any]] = []
    for doc in docs:
        pid = doc["plugin_id"]
        for target in _MD_LINK_RE.findall(doc["content"]):
            ref = target.strip()
            if not ref or ref.startswith(("http://", "https://", "mailto:")):
                continue
            if ref.startswith("#"):
                anchor = ref[1:].strip().lower()
                if anchor and anchor not in anchors_by_plugin.get(pid, set()):
                    broken.append({"plugin_id": pid, "target": ref, "reason": "missing_anchor"})
            elif ref.startswith("plugin:"):
                other = ref.split(":", 1)[1].strip()
                if other and other not in known_plugins:
                    broken.append({"plugin_id": pid, "target": ref, "reason": "missing_plugin_ref"})

    return {
        "broken_refs": broken,
        "summary": {
            "docs_checked": len(docs),
            "broken_count": len(broken),
        },
    }


_DISPATCH = {
    "build_docs_index": _tool_build_docs_index,
    "search_docs_index": _tool_search_docs_index,
    "audit_doc_coverage": _tool_audit_doc_coverage,
    "generate_doc_sitemap": _tool_generate_doc_sitemap,
    "find_broken_doc_refs": _tool_find_broken_doc_refs,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-docs-index")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
