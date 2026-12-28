"""Policy QA Matcher: version precedence, effective-date filtering, exception cues, and citation-locked drafts."""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-policy-qa-matcher"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "filter_active_policies",
        "description": "Filter policy records by effective/expiry dates for an as_of date and resolve latest version precedence.",
        "parameters": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "description": "Policy dicts with policy_id, version, effective_date, optional expires_date, status, text."},
                "as_of": {"type": "string", "description": "ISO date YYYY-MM-DD (default today's date)."},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "extract_exception_clauses",
        "description": "Extract and highlight exception, carve-out, or waiver clauses from policy text.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Policy text body."}},
            "required": ["text"],
        },
    },
    {
        "name": "match_policy_snippets",
        "description": "Match a user query against active highest-version policy snippets with exception detection.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "User policy question."},
                "policies": {"type": "array", "description": "Policy records."},
                "as_of": {"type": "string", "description": "Optional ISO date YYYY-MM-DD."},
                "top_k": {"type": "integer", "description": "Max snippets returned (default 3)."},
            },
            "required": ["query", "policies"],
        },
    },
    {
        "name": "draft_citation_locked_answer",
        "description": "Compose a draft policy answer locked strictly to verbatim matched citations and exception callouts.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Policy question."},
                "policies": {"type": "array", "description": "Policy records."},
                "as_of": {"type": "string", "description": "Optional ISO date YYYY-MM-DD."},
            },
            "required": ["query", "policies"],
        },
    },
    {
        "name": "render_policy_qa_report",
        "description": "Render Markdown or JSON report with citation-locked draft, versions, and exceptions.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Policy question."},
                "policies": {"type": "array", "description": "Policy records."},
                "as_of": {"type": "string", "description": "Optional ISO date YYYY-MM-DD."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["query", "policies"],
        },
    },
]

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]")
_EXCEPTION_RE = re.compile(
    r"(?:\b(?:except(?:\s+for|\s+when|\s+where)?|unless|provided\s+that|excluding|waiver|override|special\s+case|not\s+applicable\s+to|subject\s+to\s+vp)\b|除外|例外|除非|不适用|豁免|特殊情况|但以下情形)",
    re.IGNORECASE,
)
_STOP = {"what", "when", "where", "which", "how", "can", "does", "the", "and", "for", "with", "are", "is", "to", "in", "of", "on", "my", "our", "请问", "什么", "如何", "是否"}


def _parse_iso_date(raw: Any) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _version_tuple(raw: Any) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(raw or "0"))
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums[:4])


def _tokens(text: str) -> set[str]:
    lowered = text.lower()
    out: set[str] = set()
    cjk: list[str] = []
    for tok in _TOKEN_RE.findall(lowered):
        if len(tok) == 1 and "\u4e00" <= tok <= "\u9fff":
            cjk.append(tok)
            continue
        if cjk:
            out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
            cjk.clear()
        if len(tok) >= 2 and tok not in _STOP:
            out.add(tok)
    if cjk:
        out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
    return out


def extract_exception_clauses(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    clauses = [c.strip() for c in re.split(r"[.;。；\n]+", text) if c.strip()]
    found: list[dict[str, str]] = []
    for clause in clauses:
        m = _EXCEPTION_RE.search(clause)
        if m:
            found.append({"cue": m.group(0), "clause": clause})
    return {"has_exceptions": bool(found), "exception_count": len(found), "exceptions": found}


def filter_active_policies(policies: list[dict[str, Any]], as_of: str | None = None) -> dict[str, Any]:
    if not isinstance(policies, list) or not policies:
        raise ValueError("policies must be a non-empty list of objects.")
    target_date = _parse_iso_date(as_of) if as_of else date.today()
    if target_date is None:
        raise ValueError("as_of must be YYYY-MM-DD.")

    eligible_by_id: dict[str, list[dict[str, Any]]] = {}
    excluded: list[dict[str, str]] = []
    for idx, raw in enumerate(policies, start=1):
        if not isinstance(raw, dict):
            continue
        pid = str(raw.get("policy_id") or raw.get("id") or f"POL-{idx}").strip()
        status = str(raw.get("status") or "active").strip().lower()
        if status in {"draft", "deprecated", "archived", "revoked"}:
            excluded.append({"policy_id": pid, "version": str(raw.get("version") or "0"), "reason": f"status_{status}"})
            continue
        eff = _parse_iso_date(raw.get("effective_date"))
        exp = _parse_iso_date(raw.get("expires_date") or raw.get("expiry_date"))
        if eff and eff > target_date:
            excluded.append({"policy_id": pid, "version": str(raw.get("version") or "0"), "reason": "not_yet_effective"})
            continue
        if exp and exp < target_date:
            excluded.append({"policy_id": pid, "version": str(raw.get("version") or "0"), "reason": "expired"})
            continue
        eligible_by_id.setdefault(pid, []).append(raw)

    active: list[dict[str, Any]] = []
    superseded: list[dict[str, str]] = []
    for pid, group in eligible_by_id.items():
        group.sort(
            key=lambda p: (
                _version_tuple(p.get("version")),
                _parse_iso_date(p.get("effective_date")) or date.min,
            ),
            reverse=True,
        )
        winner = group[0]
        active.append({
            "policy_id": pid,
            "title": str(winner.get("title") or pid).strip(),
            "version": str(winner.get("version") or "1.0"),
            "effective_date": str(winner.get("effective_date") or ""),
            "text": str(winner.get("text") or "").strip(),
        })
        for old in group[1:]:
            superseded.append({"policy_id": pid, "version": str(old.get("version") or "0"), "superseded_by": str(winner.get("version") or "1.0")})

    active.sort(key=lambda a: a["policy_id"])
    return {
        "as_of": target_date.isoformat(),
        "active_count": len(active),
        "superseded_count": len(superseded),
        "excluded_count": len(excluded),
        "active": active,
        "superseded": superseded,
        "excluded": excluded,
    }


def match_policy_snippets(
    query: str,
    policies: list[dict[str, Any]],
    as_of: str | None = None,
    top_k: int = 3,
) -> dict[str, Any]:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string.")
    filtered = filter_active_policies(policies, as_of=as_of)
    q_tok = _tokens(query)
    scored: list[dict[str, Any]] = []
    for pol in filtered["active"]:
        p_tok = _tokens(f"{pol['title']} {pol['text']}")
        inter = q_tok & p_tok
        if not inter:
            continue
        q_cov = len(inter) / max(1, len(q_tok))
        jac = len(inter) / max(1, len(q_tok | p_tok))
        score = round(min(1.0, 0.65 * q_cov + 0.35 * jac), 4)
        exc = extract_exception_clauses(pol["text"])
        scored.append({
            **pol,
            "score": score,
            "matched_terms": sorted(inter)[:8],
            "has_exceptions": exc["has_exceptions"],
            "exceptions": exc["exceptions"],
            "citation": f"[{pol['policy_id']} v{pol['version']}]",
        })
    scored.sort(key=lambda s: (-s["score"], s["policy_id"]))
    top = scored[: max(1, int(top_k))]
    return {
        "as_of": filtered["as_of"],
        "query": query.strip(),
        "active_policy_count": filtered["active_count"],
        "match_count": len(top),
        "matches": top,
    }


def draft_citation_locked_answer(
    query: str,
    policies: list[dict[str, Any]],
    as_of: str | None = None,
) -> dict[str, Any]:
    matched = match_policy_snippets(query, policies, as_of=as_of, top_k=3)
    if not matched["matches"]:
        return {
            "grounded": False,
            "confidence": 0.0,
            "draft_answer": "No active policy snippet matched this query. Escalate to the policy owner for guidance.",
            "citations": [],
            "exceptions": [],
        }

    top = matched["matches"][0]
    all_exceptions: list[dict[str, str]] = []
    citations: list[dict[str, str]] = []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s*", top["text"]) if s.strip()]
    lead = sentences[0] if sentences else top["text"][:160]
    answer_parts = [f"According to {top['title']} {top['citation']}: \"{lead}\""]

    for m in matched["matches"][:2]:
        citations.append({
            "citation": m["citation"],
            "policy_id": m["policy_id"],
            "version": m["version"],
            "effective_date": m["effective_date"],
            "verbatim_excerpt": m["text"][:180],
        })
        for exc in m["exceptions"]:
            all_exceptions.append({"citation": m["citation"], "cue": exc["cue"], "clause": exc["clause"]})

    if all_exceptions:
        answer_parts.append(f"Exception noted {all_exceptions[0]['citation']}: \"{all_exceptions[0]['clause']}\"")

    return {
        "grounded": True,
        "confidence": top["score"],
        "draft_answer": " ".join(answer_parts),
        "citations": citations,
        "exceptions": all_exceptions,
        "citation_locked": True,
    }


def render_policy_qa_report(
    query: str,
    policies: list[dict[str, Any]],
    as_of: str | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    draft = draft_citation_locked_answer(query, policies, as_of=as_of)
    filt = filter_active_policies(policies, as_of=as_of)
    payload = {"as_of": filt["as_of"], "draft": draft, "superseded": filt["superseded"], "excluded": filt["excluded"]}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Policy QA Match Report",
        "",
        f"- **Query**: {query}",
        f"- **As Of**: {filt['as_of']}",
        f"- **Grounded**: `{draft['grounded']}` (confidence {draft['confidence']})",
        "",
        "## Citation-Locked Draft",
        "",
        draft["draft_answer"],
    ]
    if draft["exceptions"]:
        lines.extend(["", "## Highlighted Exceptions", ""])
        for ex in draft["exceptions"]:
            lines.append(f"- {ex['citation']} (`{ex['cue']}`): {ex['clause']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "filter_active_policies":
            res = filter_active_policies(params.get("policies", []), params.get("as_of"))
        elif name == "extract_exception_clauses":
            res = extract_exception_clauses(params.get("text", ""))
        elif name == "match_policy_snippets":
            res = match_policy_snippets(params.get("query", ""), params.get("policies", []), params.get("as_of"), int(params.get("top_k", 3)))
        elif name == "draft_citation_locked_answer":
            res = draft_citation_locked_answer(params.get("query", ""), params.get("policies", []), params.get("as_of"))
        elif name == "render_policy_qa_report":
            res = render_policy_qa_report(params.get("query", ""), params.get("policies", []), params.get("as_of"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Policy QA Matcher CLI")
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
