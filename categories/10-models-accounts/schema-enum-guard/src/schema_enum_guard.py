"""Pure-stdlib LLM constrained-value and enum canonicalizer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-schema-enum-guard"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "canonicalize_value",
        "description": "Validate and canonicalize an extracted value against allowed enums, aliases, and regex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"description": "Extracted raw value."},
                "allowed": {"type": "array", "items": {"type": "string"}},
                "aliases": {"type": "object"},
                "pattern": {"type": "string"},
                "min_confidence": {"type": "number"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "guard_record",
        "description": "Validate and canonicalize constrained fields in a single extracted record.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "object"},
                "rules": {"type": "object"},
                "min_confidence": {"type": "number"},
            },
            "required": ["record", "rules"],
        },
    },
    {
        "name": "batch_guard",
        "description": "Guard a batch of extracted records and emit drift/hallucination statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "rules": {"type": "object"},
                "min_confidence": {"type": "number"},
            },
            "required": ["records", "rules"],
        },
    },
    {
        "name": "audit_enum_set",
        "description": "Audit an enum list and optional aliases for near-duplicate labels or collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "allowed": {"type": "array", "items": {"type": "string"}},
                "aliases": {"type": "object"},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["allowed"],
        },
    },
]


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def _sep_norm(text: str) -> str:
    return re.sub(r"[\s_\-]+", "", text.strip().lower())


def _similarity(a: str, b: str) -> float:
    na, nb = a.strip().lower(), b.strip().lower()
    denom = max(len(na), len(nb), 1)
    return 1.0 - (_levenshtein(na, nb) / denom)


def canonicalize_value(
    value: Any,
    allowed: list[str] | None = None,
    aliases: dict[str, str] | None = None,
    pattern: str | None = None,
    min_confidence: float = 0.72,
) -> dict[str, Any]:
    """Resolve a single extracted value onto an enum/alias/regex specification."""
    if not (0.0 <= min_confidence <= 1.0):
        raise ValueError("min_confidence must be in [0.0, 1.0]")
    raw = "" if value is None else str(value)
    trimmed = raw.strip()

    if allowed is not None:
        if not isinstance(allowed, list) or not allowed:
            raise ValueError("allowed must be a non-empty list when provided")
        allowed_strs = [str(x) for x in allowed]
        # 1. Exact match
        if raw in allowed_strs:
            return {"valid": True, "canonical": raw, "method": "exact", "confidence": 1.0, "hallucinated": False, "suggestions": []}
        # 2. Trimmed / case-insensitive match
        low_map = {a.lower(): a for a in allowed_strs}
        if trimmed.lower() in low_map:
            return {"valid": True, "canonical": low_map[trimmed.lower()], "method": "case_fold", "confidence": 0.98, "hallucinated": False, "suggestions": []}
        # 3. Separator-normalized match ("High Priority" -> "high_priority")
        sep_map = {_sep_norm(a): a for a in allowed_strs}
        if _sep_norm(trimmed) in sep_map:
            return {"valid": True, "canonical": sep_map[_sep_norm(trimmed)], "method": "separator_norm", "confidence": 0.95, "hallucinated": False, "suggestions": []}
        # 4. Alias lookup
        if isinstance(aliases, dict):
            alias_low = {str(k).strip().lower(): str(v) for k, v in aliases.items()}
            if trimmed.lower() in alias_low and alias_low[trimmed.lower()] in allowed_strs:
                return {"valid": True, "canonical": alias_low[trimmed.lower()], "method": "alias", "confidence": 0.94, "hallucinated": False, "suggestions": []}
        # 5. Fuzzy Levenshtein match
        scored = sorted(
            ((round(_similarity(trimmed, a), 4), a) for a in allowed_strs),
            key=lambda item: (-item[0], item[1]),
        )
        best_sim, best_val = scored[0]
        if best_sim >= min_confidence:
            return {
                "valid": True,
                "canonical": best_val,
                "method": "fuzzy_edit",
                "confidence": best_sim,
                "hallucinated": False,
                "suggestions": [s[1] for s in scored[:3]],
            }
        return {
            "valid": False,
            "canonical": None,
            "method": "rejected",
            "confidence": best_sim,
            "hallucinated": True,
            "suggestions": [s[1] for s in scored[:3]],
        }

    if pattern is not None:
        try:
            matched = re.fullmatch(pattern, trimmed) is not None
        except re.error as exc:
            raise ValueError(f"invalid regex pattern: {exc}") from exc
        return {
            "valid": matched,
            "canonical": trimmed if matched else None,
            "method": "regex" if matched else "regex_mismatch",
            "confidence": 1.0 if matched else 0.0,
            "hallucinated": not matched,
            "suggestions": [],
        }

    return {"valid": True, "canonical": trimmed, "method": "passthrough", "confidence": 1.0, "hallucinated": False, "suggestions": []}


def guard_record(
    record: dict[str, Any],
    rules: dict[str, Any],
    min_confidence: float = 0.72,
) -> dict[str, Any]:
    """Validate and canonicalize constrained fields in an extracted record."""
    if not isinstance(record, dict) or not isinstance(rules, dict):
        raise ValueError("record and rules must be objects")
    out_record = dict(record)
    field_reports: dict[str, Any] = {}
    errors: list[dict[str, str]] = []
    drift_count = 0
    hallucination_count = 0

    for field, rule in rules.items():
        if not isinstance(rule, dict):
            continue
        if field not in record or record[field] is None:
            if rule.get("nullable"):
                field_reports[field] = {"valid": True, "method": "null_allowed", "confidence": 1.0}
                continue
            if "default" in rule:
                out_record[field] = rule["default"]
                field_reports[field] = {"valid": True, "method": "default_applied", "confidence": 1.0}
                drift_count += 1
                continue
            errors.append({"field": field, "code": "missing_field", "message": f"Missing required field '{field}'."})
            field_reports[field] = {"valid": False, "method": "missing", "confidence": 0.0}
            continue

        res = canonicalize_value(
            value=record[field],
            allowed=rule.get("allowed"),
            aliases=rule.get("aliases"),
            pattern=rule.get("pattern"),
            min_confidence=float(rule.get("min_confidence", min_confidence)),
        )
        field_reports[field] = res
        if res["valid"]:
            if res["method"] != "exact" and res["method"] != "regex":
                drift_count += 1
            out_record[field] = res["canonical"]
        else:
            hallucination_count += 1
            errors.append({
                "field": field,
                "code": "out_of_domain",
                "message": f"Value {record[field]!r} rejected (best={res['suggestions'][:2]}).",
            })

    return {
        "valid": len(errors) == 0,
        "canonical_record": out_record,
        "drift_count": drift_count,
        "hallucination_count": hallucination_count,
        "errors": errors,
        "field_reports": field_reports,
    }


def batch_guard(
    records: list[dict[str, Any]],
    rules: dict[str, Any],
    min_confidence: float = 0.72,
) -> dict[str, Any]:
    """Guard a batch of records and summarize valid, drifted, and hallucinated rates."""
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list")
    results: list[dict[str, Any]] = []
    valid_count = 0
    total_drift = 0
    total_halluc = 0

    for rec in records:
        rep = guard_record(rec, rules, min_confidence=min_confidence)
        results.append(rep)
        if rep["valid"]:
            valid_count += 1
        total_drift += rep["drift_count"]
        total_halluc += rep["hallucination_count"]

    n = len(records)
    return {
        "record_count": n,
        "valid_count": valid_count,
        "valid_rate": round(valid_count / n, 4),
        "total_drifts": total_drift,
        "total_hallucinations": total_halluc,
        "results": results,
    }


def audit_enum_set(
    allowed: list[str],
    aliases: dict[str, str] | None = None,
    similarity_threshold: float = 0.8,
) -> dict[str, Any]:
    """Audit an enum list and aliases for near-duplicate labels or collisions."""
    if not isinstance(allowed, list) or not allowed:
        raise ValueError("allowed must be a non-empty list")
    if not (0.5 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be in [0.5, 1.0]")
    vals = [str(x) for x in allowed]
    near_dups: list[dict[str, Any]] = []
    for i in range(len(vals)):
        for j in range(i + 1, len(vals)):
            sim = _similarity(vals[i], vals[j])
            if sim >= similarity_threshold:
                near_dups.append({"a": vals[i], "b": vals[j], "similarity": round(sim, 4)})

    bad_aliases: list[dict[str, str]] = []
    if isinstance(aliases, dict):
        allowed_set = set(vals)
        for k, v in aliases.items():
            if str(v) not in allowed_set:
                bad_aliases.append({"alias": str(k), "target": str(v), "reason": "target_not_in_allowed"})

    return {
        "enum_count": len(vals),
        "clean": not near_dups and not bad_aliases,
        "near_duplicates": near_dups,
        "bad_aliases": bad_aliases,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "canonicalize_value":
            result = canonicalize_value(
                value=args["value"],
                allowed=args.get("allowed"),
                aliases=args.get("aliases"),
                pattern=args.get("pattern"),
                min_confidence=float(args.get("min_confidence", 0.72)),
            )
        elif tool_name == "guard_record":
            result = guard_record(
                record=args["record"],
                rules=args["rules"],
                min_confidence=float(args.get("min_confidence", 0.72)),
            )
        elif tool_name == "batch_guard":
            result = batch_guard(
                records=args["records"],
                rules=args["rules"],
                min_confidence=float(args.get("min_confidence", 0.72)),
            )
        elif tool_name == "audit_enum_set":
            result = audit_enum_set(
                allowed=args["allowed"],
                aliases=args.get("aliases"),
                similarity_threshold=float(args.get("similarity_threshold", 0.8)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="LLM enum and constrained-value canonicalizer")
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
