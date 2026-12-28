"""Pure-stdlib knowledge-graph triple quality and ontology consistency auditor."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-kg-triple-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_triples",
        "description": "Audit (s, p, o) triples against ontology domain/range, cardinality, inverse, symmetry, transitivity, and entity hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array", "items": {"type": "object"}},
                "entities": {"type": "object"},
                "schema": {"type": "object"},
            },
            "required": ["triples"],
        },
    },
    {
        "name": "check_cardinality",
        "description": "Validate predicate min/max cardinality constraints per subject entity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
                "entities": {"type": "object"},
            },
            "required": ["triples", "schema"],
        },
    },
    {
        "name": "check_properties",
        "description": "Check inverse, symmetric, and transitive predicate rules and suggest missing triples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
            },
            "required": ["triples", "schema"],
        },
    },
    {
        "name": "find_orphans_dangling",
        "description": "Find dangling references, orphan nodes, duplicate triples, and self-loops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array", "items": {"type": "object"}},
                "entities": {"type": "object"},
            },
            "required": ["triples"],
        },
    },
    {
        "name": "triple_stats",
        "description": "Compute triple count, unique subjects/predicates/objects, and relation frequencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triples": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["triples"],
        },
    },
]


def _normalize_triples(triples: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    """Validate and extract normalized (subject, predicate, object) tuples."""
    if not isinstance(triples, list):
        raise ValueError("triples must be a list")
    out: list[tuple[str, str, str]] = []
    for idx, raw in enumerate(triples):
        if isinstance(raw, (list, tuple)) and len(raw) == 3:
            s, p, o = str(raw[0]).strip(), str(raw[1]).strip(), str(raw[2]).strip()
        elif isinstance(raw, dict):
            s = str(raw.get("subject", raw.get("s", ""))).strip()
            p = str(raw.get("predicate", raw.get("p", ""))).strip()
            o = str(raw.get("object", raw.get("o", ""))).strip()
        else:
            raise ValueError(f"Triple at index {idx} must be a 3-element array or object")
        if not s or not p or not o:
            raise ValueError(f"Triple at index {idx} requires non-empty subject, predicate, and object")
        out.append((s, p, o))
    return out


def _normalize_entities(entities: dict[str, Any] | None) -> dict[str, str]:
    """Normalize optional {entity_id: type_str} map."""
    if not entities:
        return {}
    if not isinstance(entities, dict):
        raise ValueError("entities must be an object mapping id -> type")
    out: dict[str, str] = {}
    for k, v in entities.items():
        if isinstance(v, dict):
            out[str(k).strip()] = str(v.get("type", "unknown")).strip().lower()
        else:
            out[str(k).strip()] = str(v).strip().lower()
    return out


def _predicate_specs(schema: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Extract normalized predicate rules from an ontology schema dict."""
    if not schema:
        return {}
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    raw_preds = schema.get("predicates", {})
    if not isinstance(raw_preds, dict):
        raise ValueError("schema.predicates must be an object")
    return {str(k).strip(): (v if isinstance(v, dict) else {}) for k, v in raw_preds.items()}


def find_orphans_dangling(
    triples: list[dict[str, Any]],
    entities: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Detect dangling references, orphan entities, duplicate triples, and self-loops."""
    norm = _normalize_triples(triples)
    ent_map = _normalize_entities(entities)
    seen: Counter[tuple[str, str, str]] = Counter(norm)
    duplicates = [
        {"subject": s, "predicate": p, "object": o, "count": cnt}
        for (s, p, o), cnt in sorted(seen.items())
        if cnt > 1
    ]
    self_loops = [
        {"subject": s, "predicate": p, "object": o}
        for s, p, o in sorted(seen.keys())
        if s == o
    ]
    referenced = {s for s, _, _ in norm}.union(o for _, _, o in norm)
    dangling = sorted(referenced - set(ent_map.keys())) if ent_map else []
    orphans = sorted(set(ent_map.keys()) - referenced) if ent_map else []
    return {
        "duplicate_count": len(duplicates),
        "self_loop_count": len(self_loops),
        "dangling_count": len(dangling),
        "orphan_count": len(orphans),
        "duplicates": duplicates,
        "self_loops": self_loops,
        "dangling_entities": dangling,
        "orphan_nodes": orphans,
    }


def check_cardinality(
    triples: list[dict[str, Any]],
    schema: dict[str, Any],
    entities: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate min/max predicate cardinality per subject."""
    norm = _normalize_triples(triples)
    ent_map = _normalize_entities(entities)
    specs = _predicate_specs(schema)
    counts: dict[tuple[str, str], set[str]] = defaultdict(set)
    subjects: set[str] = set()
    for s, p, o in norm:
        counts[(s, p)].add(o)
        subjects.add(s)
    if ent_map:
        subjects.update(ent_map.keys())

    violations: list[dict[str, Any]] = []
    for pred, rule in sorted(specs.items()):
        max_c = rule.get("max_cardinality")
        min_c = rule.get("min_cardinality")
        dom = str(rule.get("domain", "") or "").strip().lower()
        for subj in sorted(subjects):
            if dom and ent_map and ent_map.get(subj) != dom:
                continue
            vals = counts.get((subj, pred), set())
            cnt = len(vals)
            if max_c is not None and cnt > int(max_c):
                violations.append({
                    "kind": "max_cardinality_exceeded",
                    "subject": subj,
                    "predicate": pred,
                    "actual": cnt,
                    "limit": int(max_c),
                    "values": sorted(vals),
                })
            if min_c is not None and cnt < int(min_c):
                violations.append({
                    "kind": "min_cardinality_missing",
                    "subject": subj,
                    "predicate": pred,
                    "actual": cnt,
                    "required": int(min_c),
                })
    return {
        "valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
    }


def check_properties(
    triples: list[dict[str, Any]],
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Verify inverse, symmetric, and transitive predicate rules and suggest missing triples."""
    norm = _normalize_triples(triples)
    triple_set = set(norm)
    specs = _predicate_specs(schema)
    missing_inverse: list[dict[str, str]] = []
    symmetry_violations: list[dict[str, str]] = []
    transitivity_violations: list[dict[str, Any]] = []
    by_pred: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for s, p, o in sorted(triple_set):
        by_pred[p].append((s, o))

    suggested: set[tuple[str, str, str]] = set()
    for pred, rule in sorted(specs.items()):
        pairs = by_pred.get(pred, [])
        inv = rule.get("inverse_of")
        if inv:
            inv_name = str(inv).strip()
            for s, o in pairs:
                if (o, inv_name, s) not in triple_set:
                    missing_inverse.append({
                        "subject": s,
                        "predicate": pred,
                        "object": o,
                        "missing_inverse": f"({o}, {inv_name}, {s})",
                    })
                    suggested.add((o, inv_name, s))
        if rule.get("symmetric") is True:
            for s, o in pairs:
                if s != o and (o, pred, s) not in triple_set:
                    symmetry_violations.append({
                        "subject": s,
                        "predicate": pred,
                        "object": o,
                        "expected": f"({o}, {pred}, {s})",
                    })
                    suggested.add((o, pred, s))
        if rule.get("transitive") is True:
            adj: dict[str, set[str]] = defaultdict(set)
            for s, o in pairs:
                adj[s].add(o)
            for s, o in pairs:
                for z in sorted(adj.get(o, set())):
                    if z != s and (s, pred, z) not in triple_set:
                        transitivity_violations.append({
                            "via": o,
                            "chain": [s, o, z],
                            "predicate": pred,
                            "missing": f"({s}, {pred}, {z})",
                        })
                        suggested.add((s, pred, z))

    return {
        "inverse_violation_count": len(missing_inverse),
        "symmetry_violation_count": len(symmetry_violations),
        "transitivity_violation_count": len(transitivity_violations),
        "missing_inverse": missing_inverse,
        "symmetry_violations": symmetry_violations,
        "transitivity_violations": transitivity_violations,
        "suggested_triples": [
            {"subject": s, "predicate": p, "object": o}
            for s, p, o in sorted(suggested)
        ],
    }


def _check_domain_range(
    norm: list[tuple[str, str, str]],
    ent_map: dict[str, str],
    specs: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Validate predicate existence and domain/range entity types."""
    type_violations: list[dict[str, Any]] = []
    unknown_preds: list[dict[str, str]] = []
    strict = bool(specs)
    for s, p, o in sorted(set(norm)):
        if strict and p not in specs:
            unknown_preds.append({"subject": s, "predicate": p, "object": o})
            continue
        rule = specs.get(p, {})
        dom = str(rule.get("domain", "") or "").strip().lower()
        rng = str(rule.get("range", "") or "").strip().lower()
        if dom and s in ent_map and ent_map[s] != dom:
            type_violations.append({
                "kind": "domain_mismatch",
                "subject": s,
                "predicate": p,
                "object": o,
                "expected_type": dom,
                "actual_type": ent_map[s],
            })
        if rng and o in ent_map and ent_map[o] != rng:
            type_violations.append({
                "kind": "range_mismatch",
                "subject": s,
                "predicate": p,
                "object": o,
                "expected_type": rng,
                "actual_type": ent_map[o],
            })
    return type_violations, unknown_preds


def triple_stats(triples: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize counts, unique nodes, and predicate distribution."""
    norm = _normalize_triples(triples)
    subjects = {s for s, _, _ in norm}
    objects = {o for _, _, o in norm}
    entities = subjects.union(objects)
    preds = Counter(p for _, p, _ in norm)
    return {
        "triple_count": len(norm),
        "unique_triple_count": len(set(norm)),
        "unique_subjects": len(subjects),
        "unique_objects": len(objects),
        "unique_entities": len(entities),
        "predicate_counts": dict(sorted(preds.items())),
    }


def audit_triples(
    triples: list[dict[str, Any]],
    entities: dict[str, Any] | None = None,
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run full triple quality and ontology consistency audit."""
    norm = _normalize_triples(triples)
    ent_map = _normalize_entities(entities)
    specs = _predicate_specs(schema)

    hygiene = find_orphans_dangling(triples, entities=entities)
    card = check_cardinality(triples, schema or {}, entities=entities)
    props = check_properties(triples, schema or {})
    type_viols, unknown_preds = _check_domain_range(norm, ent_map, specs)

    penalty = (
        hygiene["duplicate_count"] * 3
        + hygiene["self_loop_count"] * 4
        + hygiene["dangling_count"] * 6
        + hygiene["orphan_count"] * 2
        + card["violation_count"] * 10
        + props["inverse_violation_count"] * 5
        + props["symmetry_violation_count"] * 5
        + props["transitivity_violation_count"] * 4
        + len(type_viols) * 10
        + len(unknown_preds) * 4
    )
    score = max(0, 100 - penalty)
    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "stats": triple_stats(triples),
        "hygiene": hygiene,
        "cardinality": card,
        "properties": props,
        "type_violations": type_viols,
        "unknown_predicates": unknown_preds,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_triples":
            result = audit_triples(
                args["triples"],
                entities=args.get("entities"),
                schema=args.get("schema"),
            )
        elif tool_name == "check_cardinality":
            result = check_cardinality(
                args["triples"],
                args["schema"],
                entities=args.get("entities"),
            )
        elif tool_name == "check_properties":
            result = check_properties(args["triples"], args["schema"])
        elif tool_name == "find_orphans_dangling":
            result = find_orphans_dangling(args["triples"], entities=args.get("entities"))
        elif tool_name == "triple_stats":
            result = triple_stats(args["triples"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Knowledge-graph triple quality auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
