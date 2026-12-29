"""Pure-stdlib support reply macro matcher, {{var}} validator, and catalog auditor."""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-support-macro-kit"

_VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_STOP_EN = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "my", "i", "we", "you", "can", "how", "do"}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_support_macros",
        "description": "Rank support macros for a customer query using bilingual TF-IDF and keyword scoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "macros": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["query", "macros"],
        },
    },
    {
        "name": "validate_macro_vars",
        "description": "Validate {{var}} bindings against placeholders in a macro template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "variables": {"type": "object"},
            },
            "required": ["template", "variables"],
        },
    },
    {
        "name": "render_support_macro",
        "description": "Render a macro template after verifying required {{var}} bindings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "variables": {"type": "object"},
                "allow_missing": {"type": "boolean"},
            },
            "required": ["template", "variables"],
        },
    },
    {
        "name": "audit_macro_catalog",
        "description": "Audit a macro library for overlapping triggers, stale entries, and missing descriptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "macros": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "stale_days": {"type": "integer"},
                "overlap_threshold": {"type": "number"},
            },
            "required": ["macros"],
        },
    },
    {
        "name": "score_deflection_fit",
        "description": "Recommend auto-reply, agent-assist, or human-handoff based on macro match score and margin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "macros": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["query", "macros"],
        },
    },
]


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.append(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.append(run)
        else:
            for i in range(len(run) - 1):
                out.append(run[i : i + 2])
    return out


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


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def validate_macro_vars(template: str, variables: dict[str, Any]) -> dict[str, Any]:
    """Check required {{var}} placeholders against provided variable bindings."""
    if not isinstance(template, str):
        raise ValueError("template must be a string")
    if not isinstance(variables, dict):
        raise ValueError("variables must be an object")
    required = list(dict.fromkeys(_VAR_RE.findall(template)))
    missing = [k for k in required if k not in variables]
    empty = [k for k in required if k in variables and (variables[k] is None or str(variables[k]).strip() == "")]
    unused = [k for k in variables if k not in required]
    return {
        "valid": not missing and not empty,
        "required_vars": required,
        "missing_vars": missing,
        "empty_vars": empty,
        "unused_vars": unused,
    }


def render_support_macro(
    template: str,
    variables: dict[str, Any],
    allow_missing: bool = False,
) -> dict[str, Any]:
    """Safely substitute {{var}} placeholders inside a macro template."""
    check = validate_macro_vars(template, variables)
    if not check["valid"] and not allow_missing:
        raise ValueError(f"Macro variable validation failed: missing={check['missing_vars']}, empty={check['empty_vars']}")

    def _sub(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in variables and variables[key] is not None and str(variables[key]).strip() != "":
            return str(variables[key])
        return match.group(0)

    rendered = _VAR_RE.sub(_sub, template)
    return {
        "rendered": rendered,
        "validation": check,
    }


def match_support_macros(
    query: str,
    macros: list[dict[str, Any]],
    top_k: int = 3,
) -> dict[str, Any]:
    """Rank macros against a customer query using TF-IDF similarity and keyword boost."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(macros, list) or not macros:
        raise ValueError("macros must be a non-empty list of objects")
    if top_k < 1:
        raise ValueError("top_k must be >= 1")

    macro_docs = []
    for m in macros:
        kws = " ".join(str(k) for k in m.get("keywords", [])) if isinstance(m.get("keywords"), list) else ""
        macro_docs.append(f"{m.get('title', '')} {kws} {m.get('body', m.get('template', ''))}")
    vecs = _tfidf([query.strip()] + macro_docs)
    q_vec = vecs[0]
    q_low = query.lower()

    ranked: list[dict[str, Any]] = []
    for idx, m in enumerate(macros):
        sim = _cosine(q_vec, vecs[idx + 1])
        kws = [str(k).strip() for k in m.get("keywords", [])] if isinstance(m.get("keywords"), list) else []
        kw_hits = [k for k in kws if k and (k.lower() in q_low or k in query)]
        boost = min(0.45, len(kw_hits) * 0.18)
        score = round(min(1.0, sim + boost), 3)
        ranked.append({
            "id": str(m.get("id", f"MAC-{idx + 1:03d}")),
            "title": str(m.get("title", "")),
            "score": score,
            "tfidf_similarity": round(sim, 3),
            "matched_keywords": kw_hits,
            "required_vars": list(dict.fromkeys(_VAR_RE.findall(str(m.get("body", m.get("template", "")))))),
        })

    ranked.sort(key=lambda r: (-r["score"], r["id"]))
    top = ranked[:top_k]
    return {
        "query": query.strip(),
        "macro_count": len(macros),
        "matches": top,
    }


def score_deflection_fit(query: str, macros: list[dict[str, Any]]) -> dict[str, Any]:
    """Recommend auto_reply, agent_assist, or human_handoff from top macro confidence and margin."""
    matched = match_support_macros(query, macros, top_k=2)
    hits = matched["matches"]
    top_score = hits[0]["score"] if hits else 0.0
    runner_up = hits[1]["score"] if len(hits) > 1 else 0.0
    margin = round(top_score - runner_up, 3)

    if top_score >= 0.55 and margin >= 0.12:
        mode = "auto_reply"
    elif top_score >= 0.30:
        mode = "agent_assist"
    else:
        mode = "human_handoff"

    return {
        "recommendation": mode,
        "top_macro_id": hits[0]["id"] if hits else None,
        "top_score": top_score,
        "runner_up_score": runner_up,
        "margin": margin,
        "matches": hits,
    }


def audit_macro_catalog(
    macros: list[dict[str, Any]],
    as_of_date: str | None = None,
    stale_days: int = 180,
    overlap_threshold: float = 0.65,
) -> dict[str, Any]:
    """Audit a macro library for overlapping triggers, stale entries, and missing metadata."""
    if not isinstance(macros, list) or not macros:
        raise ValueError("macros must be a non-empty list of objects")
    if stale_days < 1:
        raise ValueError("stale_days must be >= 1")
    as_of = dt.date.fromisoformat(as_of_date.strip()) if as_of_date else None

    stale: list[dict[str, Any]] = []
    missing_meta: list[str] = []
    token_sets: list[tuple[str, set[str]]] = []

    for idx, m in enumerate(macros, start=1):
        mid = str(m.get("id", f"MAC-{idx:03d}"))
        title = str(m.get("title", "")).strip()
        kws = [str(k) for k in m.get("keywords", [])] if isinstance(m.get("keywords"), list) else []
        if not title or not kws:
            missing_meta.append(mid)
        if as_of and m.get("updated_at"):
            try:
                upd = dt.date.fromisoformat(str(m["updated_at"]).strip())
                age = (as_of - upd).days
                if age > stale_days:
                    stale.append({"id": mid, "updated_at": upd.isoformat(), "age_days": age})
            except ValueError:
                missing_meta.append(mid)
        token_sets.append((mid, set(_tokens(f"{title} {' '.join(kws)}"))))

    overlaps: list[dict[str, Any]] = []
    for i in range(len(token_sets)):
        id_a, set_a = token_sets[i]
        for j in range(i + 1, len(token_sets)):
            id_b, set_b = token_sets[j]
            sim = _jaccard(set_a, set_b)
            if sim >= overlap_threshold:
                overlaps.append({"macro_a": id_a, "macro_b": id_b, "similarity": round(sim, 3)})

    health = max(0, 100 - len(overlaps) * 15 - len(stale) * 10 - len(set(missing_meta)) * 8)
    return {
        "macro_count": len(macros),
        "health_score": health,
        "stale_macros": stale,
        "overlapping_pairs": overlaps,
        "missing_metadata_ids": sorted(set(missing_meta)),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "match_support_macros":
            result = match_support_macros(payload["query"], payload["macros"], int(payload.get("top_k", 3)))
        elif name == "validate_macro_vars":
            result = validate_macro_vars(payload["template"], payload["variables"])
        elif name == "render_support_macro":
            result = render_support_macro(
                payload["template"],
                payload["variables"],
                bool(payload.get("allow_missing", False)),
            )
        elif name == "audit_macro_catalog":
            result = audit_macro_catalog(
                payload["macros"],
                payload.get("as_of_date"),
                int(payload.get("stale_days", 180)),
                float(payload.get("overlap_threshold", 0.65)),
            )
        elif name == "score_deflection_fit":
            result = score_deflection_fit(payload["query"], payload["macros"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Support reply macro matcher and variable validator")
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
