"""Pure-stdlib glossary extractor, variant detector, and terminology consistency checker."""

from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-glossary-term-sync"

_ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,7}\b")
_CAMEL_RE = re.compile(r"\b[a-z]+[A-Z][A-Za-z0-9]*\b")
_SNAKE_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
_KEBAB_RE = re.compile(r"\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+\b")
_PASCAL_RE = re.compile(r"\b[A-Z][a-z]+[A-Z][A-Za-z0-9]*\b")
_DEF_PAREN_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,7})\s*\(([A-Za-z][A-Za-z0-9 \-]{3,48})\)")
_DEF_EN_RE = re.compile(r"\b([A-Z][A-Za-z0-9_\-]{1,24})\s+(?:stands for|means|refers to|is defined as)\s+([^.;\n]{4,72})", re.IGNORECASE)
_DEF_ZH_RE = re.compile(r"([A-Za-z][A-Za-z0-9_\-]{1,20}|[\u4e00-\u9fff]{2,8})\s*(?:是指|指的是|定义为|简称)\s*([^。；\n]{2,48})")
_STOP_ACRONYMS = {"OK", "AM", "PM", "US", "UK", "ID", "VS", "OR", "AND", "NOT", "FOR", "THE", "FYI", "TODO", "NOTE"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_glossary_terms",
        "description": "Extract acronyms, technical identifiers, and inline definitions from texts or transcripts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "texts": {"type": "array", "items": {"type": "string"}},
                "min_freq": {"type": "integer"},
                "include_acronyms": {"type": "boolean"},
            },
            "required": ["texts"],
        },
    },
    {
        "name": "detect_term_variants",
        "description": "Group camelCase, snake_case, kebab-case, casing, and bilingual alias variants across texts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "texts": {"type": "array", "items": {"type": "string"}},
                "known_aliases": {"type": "object"},
            },
            "required": ["texts"],
        },
    },
    {
        "name": "check_terminology_consistency",
        "description": "Check text against a canonical glossary mapping and flag inconsistent term usages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "canonical_glossary": {"type": "object"},
            },
            "required": ["text", "canonical_glossary"],
        },
    },
    {
        "name": "suggest_canonical_map",
        "description": "Propose a canonical glossary mapping from detected variants using frequency dominance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "texts": {"type": "array", "items": {"type": "string"}},
                "known_aliases": {"type": "object"},
            },
            "required": ["texts"],
        },
    },
    {
        "name": "export_glossary_table",
        "description": "Export extracted glossary terms or canonical mappings as Markdown, CSV, or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "terms": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "csv", "json"]},
                "title": {"type": "string"},
            },
            "required": ["terms"],
        },
    },
]


def _normalize_key(term: str) -> str:
    """Fold camelCase, snake_case, kebab-case, spaces, and case into a comparison key."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", term.strip())
    return re.sub(r"[\s_\-]+", "", spaced).lower()


def _validate_texts(texts: Any) -> list[str]:
    if not isinstance(texts, list) or not texts:
        raise ValueError("texts must be a non-empty list of strings")
    out = [str(t) for t in texts if str(t).strip()]
    if not out:
        raise ValueError("texts must contain at least one non-empty string")
    return out


def extract_glossary_terms(
    texts: list[str],
    min_freq: int = 1,
    include_acronyms: bool = True,
) -> dict[str, Any]:
    """Extract acronyms, style-specific technical identifiers, and inline definitions."""
    docs = _validate_texts(texts)
    if min_freq < 1:
        raise ValueError("min_freq must be >= 1")

    counts: collections.Counter[str] = collections.Counter()
    kinds: dict[str, str] = {}
    definitions: dict[str, str] = {}

    for doc in docs:
        for m in _DEF_PAREN_RE.finditer(doc):
            acr, full = m.group(1), m.group(2).strip()
            definitions.setdefault(acr, full)
        for m in _DEF_EN_RE.finditer(doc):
            definitions.setdefault(m.group(1).strip(), m.group(2).strip())
        for m in _DEF_ZH_RE.finditer(doc):
            definitions.setdefault(m.group(1).strip(), m.group(2).strip())

        if include_acronyms:
            for m in _ACRONYM_RE.finditer(doc):
                tok = m.group(0)
                if tok not in _STOP_ACRONYMS:
                    counts[tok] += 1
                    kinds.setdefault(tok, "acronym")
        for kind, pat in (
            ("camelCase", _CAMEL_RE),
            ("PascalCase", _PASCAL_RE),
            ("snake_case", _SNAKE_RE),
            ("kebab-case", _KEBAB_RE),
        ):
            for m in pat.finditer(doc):
                tok = m.group(0)
                counts[tok] += 1
                kinds.setdefault(tok, kind)

    terms: list[dict[str, Any]] = []
    for term, freq in counts.most_common():
        if freq < min_freq:
            continue
        terms.append({
            "term": term,
            "kind": kinds.get(term, "term"),
            "normalized_key": _normalize_key(term),
            "count": freq,
            "definition": definitions.get(term, ""),
        })

    for def_term, def_text in definitions.items():
        if not any(t["term"] == def_term for t in terms):
            terms.append({
                "term": def_term,
                "kind": "defined_term",
                "normalized_key": _normalize_key(def_term),
                "count": 1,
                "definition": def_text,
            })

    terms.sort(key=lambda x: (-x["count"], x["term"].lower()))
    return {
        "document_count": len(docs),
        "term_count": len(terms),
        "definition_count": sum(1 for t in terms if t["definition"]),
        "terms": terms,
    }


def detect_term_variants(
    texts: list[str],
    known_aliases: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Detect formatting, casing, separator, and bilingual alias variants across texts."""
    docs = _validate_texts(texts)
    if known_aliases is not None and not isinstance(known_aliases, dict):
        raise ValueError("known_aliases must be an object mapping canonical terms to alias lists")

    combined = "\n".join(docs)
    groups: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)

    for pat in (_CAMEL_RE, _PASCAL_RE, _SNAKE_RE, _KEBAB_RE):
        for m in pat.finditer(combined):
            tok = m.group(0)
            groups[_normalize_key(tok)][tok] += 1

    # Also match spaced two-word lowercase/title phrases that collide with an existing normalized key
    existing_keys = set(groups.keys())
    for m in re.finditer(r"\b([A-Za-z]{2,}\s+[A-Za-z]{2,}(?:\s+[A-Za-z]{2,})?)\b", combined):
        phrase = m.group(1)
        nk = _normalize_key(phrase)
        if nk in existing_keys:
            groups[nk][phrase] += 1

    variant_clusters: list[dict[str, Any]] = []
    for nk, counter in groups.items():
        if len(counter) >= 2:
            ordered = counter.most_common()
            total = sum(counter.values())
            variant_clusters.append({
                "normalized_key": nk,
                "kind": "style_variant",
                "suggested_canonical": ordered[0][0],
                "total_occurrences": total,
                "variants": [{"form": form, "count": cnt} for form, cnt in ordered],
                "confidence": round(ordered[0][1] / total, 2) if total else 0.0,
            })

    if known_aliases:
        for canonical, aliases in known_aliases.items():
            if not isinstance(aliases, list):
                continue
            counter = collections.Counter()
            for candidate in [canonical] + [str(a) for a in aliases]:
                if not candidate.strip():
                    continue
                if re.search(r"[\u4e00-\u9fff]", candidate):
                    hits = combined.count(candidate)
                else:
                    hits = len(re.findall(r"(?<!\w)" + re.escape(candidate) + r"(?!\w)", combined, re.IGNORECASE))
                if hits > 0:
                    counter[candidate] += hits
            if len(counter) >= 2:
                ordered = counter.most_common()
                total = sum(counter.values())
                variant_clusters.append({
                    "normalized_key": _normalize_key(canonical),
                    "kind": "alias_variant",
                    "suggested_canonical": canonical,
                    "total_occurrences": total,
                    "variants": [{"form": form, "count": cnt} for form, cnt in ordered],
                    "confidence": round(counter.get(canonical, ordered[0][1]) / total, 2) if total else 0.0,
                })

    variant_clusters.sort(key=lambda c: (-c["total_occurrences"], c["normalized_key"]))
    return {
        "document_count": len(docs),
        "conflict_count": len(variant_clusters),
        "clusters": variant_clusters,
    }


def check_terminology_consistency(
    text: str,
    canonical_glossary: dict[str, list[str]],
) -> dict[str, Any]:
    """Audit text against canonical terms and disallowed alias/variant forms."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    if not isinstance(canonical_glossary, dict) or not canonical_glossary:
        raise ValueError("canonical_glossary must be a non-empty object")

    violations: list[dict[str, Any]] = []
    canonical_hits = 0

    for line_no, line in enumerate(text.splitlines(), start=1):
        for canonical, variants in canonical_glossary.items():
            if not isinstance(variants, list):
                continue
            if re.search(r"[\u4e00-\u9fff]", canonical):
                canonical_hits += line.count(canonical)
            else:
                canonical_hits += len(re.findall(r"(?<!\w)" + re.escape(canonical) + r"(?!\w)", line))
            for bad in variants:
                bad_s = str(bad).strip()
                if not bad_s or bad_s == canonical:
                    continue
                if re.search(r"[\u4e00-\u9fff]", bad_s):
                    matches = [m.start() for m in re.finditer(re.escape(bad_s), line)]
                else:
                    matches = [m.start() for m in re.finditer(r"(?<!\w)" + re.escape(bad_s) + r"(?!\w)", line)]
                for _pos in matches:
                    violations.append({
                        "line": line_no,
                        "found": bad_s,
                        "expected": canonical,
                        "excerpt": line.strip()[:120],
                    })

    total_mentions = canonical_hits + len(violations)
    score = round((canonical_hits / total_mentions) * 100.0, 1) if total_mentions > 0 else 100.0
    return {
        "consistent": len(violations) == 0,
        "canonical_hits": canonical_hits,
        "violation_count": len(violations),
        "consistency_score": score,
        "violations": violations,
    }


def suggest_canonical_map(
    texts: list[str],
    known_aliases: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Generate a suggested canonical glossary mapping from detected variant clusters."""
    detected = detect_term_variants(texts, known_aliases=known_aliases)
    mapping: dict[str, list[str]] = {}
    rationale: list[dict[str, Any]] = []
    for cl in detected["clusters"]:
        canon = cl["suggested_canonical"]
        others = [v["form"] for v in cl["variants"] if v["form"] != canon]
        if others:
            mapping[canon] = others
            rationale.append({
                "canonical": canon,
                "replace_variants": others,
                "kind": cl["kind"],
                "confidence": cl["confidence"],
                "total_occurrences": cl["total_occurrences"],
            })
    return {
        "canonical_count": len(mapping),
        "canonical_glossary": mapping,
        "rationale": rationale,
    }


def export_glossary_table(
    terms: list[dict[str, Any]],
    fmt: str = "markdown",
    title: str = "Project Glossary",
) -> dict[str, Any]:
    """Export glossary entries as Markdown table, CSV, or JSON."""
    if not isinstance(terms, list):
        raise ValueError("terms must be a list of objects")
    if fmt not in ("markdown", "csv", "json"):
        raise ValueError("fmt must be 'markdown', 'csv', or 'json'")

    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, "terms": terms}, ensure_ascii=False, indent=2)}

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["term", "kind", "count", "definition"])
        for t in terms:
            if isinstance(t, dict):
                writer.writerow([t.get("term", ""), t.get("kind", ""), t.get("count", 0), t.get("definition", "")])
        return {"format": "csv", "rendered": buf.getvalue().strip()}

    lines = [
        f"# {title}",
        "",
        "| Term | Kind | Count | Definition |",
        "| --- | --- | ---: | --- |",
    ]
    for t in terms:
        if isinstance(t, dict):
            term = str(t.get("term", "")).replace("|", "\\|")
            kind = str(t.get("kind", "")).replace("|", "\\|")
            cnt = t.get("count", 0)
            defn = str(t.get("definition", "")).replace("|", "\\|")
            lines.append(f"| `{term}` | {kind} | {cnt} | {defn} |")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "extract_glossary_terms":
            result = extract_glossary_terms(
                payload["texts"],
                int(payload.get("min_freq", 1)),
                bool(payload.get("include_acronyms", True)),
            )
        elif name == "detect_term_variants":
            result = detect_term_variants(payload["texts"], payload.get("known_aliases"))
        elif name == "check_terminology_consistency":
            result = check_terminology_consistency(payload["text"], payload["canonical_glossary"])
        elif name == "suggest_canonical_map":
            result = suggest_canonical_map(payload["texts"], payload.get("known_aliases"))
        elif name == "export_glossary_table":
            result = export_glossary_table(
                payload["terms"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Project Glossary")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Glossary extractor and terminology consistency checker")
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
