"""Pure-stdlib NDJSON/JSONL streaming-style parser, filter, schema inferer, and sharder."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-json-lines-stream"
_MISSING = object()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_jsonl",
        "description": "Parse and validate NDJSON/JSONL text with line-level error recovery.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl_text": {"type": "string"},
                "require_objects": {"type": "boolean"},
                "strict": {"type": "boolean"},
                "max_errors": {"type": "integer"},
            },
            "required": ["jsonl_text"],
        },
    },
    {
        "name": "filter_jsonl",
        "description": "Filter JSONL records using dotted-path predicate conditions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl_text": {"type": "string"},
                "predicates": {"type": "array", "items": {"type": "object"}},
                "match_mode": {"type": "string", "enum": ["all", "any"]},
                "limit": {"type": "integer"},
            },
            "required": ["jsonl_text", "predicates"],
        },
    },
    {
        "name": "project_flatten_jsonl",
        "description": "Project selected fields and/or flatten nested JSONL objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl_text": {"type": "string"},
                "fields": {"type": "array", "items": {"type": "string"}},
                "flatten": {"type": "boolean"},
                "separator": {"type": "string"},
            },
            "required": ["jsonl_text"],
        },
    },
    {
        "name": "infer_jsonl_schema",
        "description": "Infer unified field schema, types, null/missing stats, and conflicts across JSONL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl_text": {"type": "string"},
                "max_samples": {"type": "integer"},
            },
            "required": ["jsonl_text"],
        },
    },
    {
        "name": "dedupe_partition_jsonl",
        "description": "Deduplicate JSONL records by key fields and/or partition into deterministic shards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl_text": {"type": "string"},
                "dedupe_keys": {"type": "array", "items": {"type": "string"}},
                "keep": {"type": "string", "enum": ["first", "last"]},
                "shards": {"type": "integer"},
                "partition_key": {"type": "string"},
            },
            "required": ["jsonl_text"],
        },
    },
]


def _json_type(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, int):
        return "integer"
    if isinstance(val, float):
        return "number"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return type(val).__name__


def _get_dotted(record: Any, path: str) -> Any:
    cur = record
    for seg in path.split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and seg.isdigit() and 0 <= int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return _MISSING
    return cur


def _flatten_obj(obj: Any, sep: str = ".", prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(obj, dict) and obj:
        for k, v in obj.items():
            full = f"{prefix}{sep}{k}" if prefix else str(k)
            if isinstance(v, dict) and v:
                out.update(_flatten_obj(v, sep, full))
            else:
                out[full] = v
    elif prefix:
        out[prefix] = obj
    return out


def _to_jsonl(records: list[Any]) -> str:
    return "\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in records) + ("\n" if records else "")


def parse_jsonl(
    jsonl_text: str,
    require_objects: bool = False,
    strict: bool = False,
    max_errors: int = 50,
) -> dict[str, Any]:
    """Parse and validate NDJSON/JSONL text line by line with error recovery."""
    if not isinstance(jsonl_text, str):
        raise ValueError("jsonl_text must be a string")
    records: list[Any] = []
    errors: list[dict[str, Any]] = []
    blank_lines = 0
    total_non_blank = 0

    for line_no, raw in enumerate(jsonl_text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            blank_lines += 1
            continue
        total_non_blank += 1
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            if strict:
                raise ValueError(f"Line {line_no}: invalid JSON: {exc.msg}") from exc
            if len(errors) < max_errors:
                errors.append({"line": line_no, "error": exc.msg, "snippet": stripped[:80]})
            continue
        if require_objects and not isinstance(obj, dict):
            msg = f"Expected JSON object, got {_json_type(obj)}"
            if strict:
                raise ValueError(f"Line {line_no}: {msg}")
            if len(errors) < max_errors:
                errors.append({"line": line_no, "error": msg, "snippet": stripped[:80]})
            continue
        records.append(obj)

    valid_ratio = round(len(records) / total_non_blank, 4) if total_non_blank else 1.0
    return {
        "total_non_blank_lines": total_non_blank,
        "blank_lines": blank_lines,
        "valid_count": len(records),
        "error_count": len(errors),
        "valid_ratio": valid_ratio,
        "records": records,
        "errors": errors,
    }


def _match_predicate(record: Any, pred: dict[str, Any]) -> bool:
    field = str(pred.get("field", ""))
    op = str(pred.get("op", "eq"))
    target = pred.get("value")
    actual = _get_dotted(record, field)
    if op == "exists":
        want = True if target is None else bool(target)
        return (actual is not _MISSING) == want
    if actual is _MISSING:
        return op == "ne"
    if op == "eq":
        return type(actual) is type(target) and actual == target if isinstance(actual, bool) or isinstance(target, bool) else actual == target
    if op == "ne":
        return actual != target
    if op in ("gt", "gte", "lt", "lte"):
        if type(actual) is bool or type(target) is bool:
            return False
        try:
            if op == "gt":
                return actual > target
            if op == "gte":
                return actual >= target
            if op == "lt":
                return actual < target
            return actual <= target
        except TypeError:
            return False
    if op == "contains":
        if isinstance(actual, str) and isinstance(target, str):
            return target in actual
        if isinstance(actual, (list, dict)):
            return target in actual
        return False
    if op == "in":
        return isinstance(target, list) and actual in target
    if op == "regex":
        return isinstance(actual, str) and isinstance(target, str) and re.search(target, actual) is not None
    raise ValueError(f"Unsupported predicate operator: {op!r}")


def filter_jsonl(
    jsonl_text: str,
    predicates: list[dict[str, Any]],
    match_mode: str = "all",
    limit: int | None = None,
) -> dict[str, Any]:
    """Filter JSONL records matching predicate conditions."""
    if not isinstance(predicates, list) or not predicates:
        raise ValueError("predicates must be a non-empty list")
    if match_mode not in ("all", "any"):
        raise ValueError("match_mode must be 'all' or 'any'")
    parsed = parse_jsonl(jsonl_text, require_objects=False, strict=False)
    matched: list[Any] = []
    for rec in parsed["records"]:
        checks = [_match_predicate(rec, p) for p in predicates]
        ok = all(checks) if match_mode == "all" else any(checks)
        if ok:
            matched.append(rec)
            if limit is not None and len(matched) >= limit:
                break
    return {
        "input_valid_count": parsed["valid_count"],
        "input_error_count": parsed["error_count"],
        "matched_count": len(matched),
        "records": matched,
        "jsonl": _to_jsonl(matched),
    }


def project_flatten_jsonl(
    jsonl_text: str,
    fields: list[str] | None = None,
    flatten: bool = False,
    separator: str = ".",
) -> dict[str, Any]:
    """Project selected dotted fields and/or flatten nested JSONL objects."""
    parsed = parse_jsonl(jsonl_text, require_objects=True, strict=False)
    projected: list[dict[str, Any]] = []
    for rec in parsed["records"]:
        if fields:
            item: dict[str, Any] = {}
            for path in fields:
                val = _get_dotted(rec, path)
                if val is not _MISSING:
                    item[path] = val
            projected.append(_flatten_obj(item, sep=separator) if flatten else item)
        elif flatten:
            projected.append(_flatten_obj(rec, sep=separator))
        else:
            projected.append(rec)
    return {
        "count": len(projected),
        "input_error_count": parsed["error_count"],
        "records": projected,
        "jsonl": _to_jsonl(projected),
    }


def infer_jsonl_schema(jsonl_text: str, max_samples: int = 3) -> dict[str, Any]:
    """Infer unified field schema and type/null statistics across JSONL objects."""
    parsed = parse_jsonl(jsonl_text, require_objects=True, strict=False)
    records = parsed["records"]
    total = len(records)
    stats: dict[str, dict[str, Any]] = {}

    for rec in records:
        flat = _flatten_obj(rec, sep=".")
        for key, val in flat.items():
            entry = stats.setdefault(key, {
                "present": 0,
                "null_count": 0,
                "types": set(),
                "samples": [],
            })
            entry["present"] += 1
            tname = _json_type(val)
            entry["types"].add(tname)
            if val is None:
                entry["null_count"] += 1
            elif len(entry["samples"]) < max_samples and val not in entry["samples"]:
                entry["samples"].append(val)

    fields_out: dict[str, dict[str, Any]] = {}
    conflicts: list[str] = []
    for key in sorted(stats.keys()):
        st = stats[key]
        types_sorted = sorted(st["types"])
        non_null_types = [t for t in types_sorted if t != "null"]
        has_conflict = len(non_null_types) > 1
        if has_conflict:
            conflicts.append(key)
        fields_out[key] = {
            "types": types_sorted,
            "present_count": st["present"],
            "missing_count": total - st["present"],
            "null_count": st["null_count"],
            "presence_ratio": round(st["present"] / total, 4) if total else 0.0,
            "type_conflict": has_conflict,
            "samples": st["samples"],
        }

    return {
        "record_count": total,
        "error_count": parsed["error_count"],
        "field_count": len(fields_out),
        "conflict_fields": conflicts,
        "fields": fields_out,
    }


def dedupe_partition_jsonl(
    jsonl_text: str,
    dedupe_keys: list[str] | None = None,
    keep: str = "first",
    shards: int = 1,
    partition_key: str | None = None,
) -> dict[str, Any]:
    """Deduplicate JSONL records by key(s) and partition deterministically into shards."""
    if keep not in ("first", "last"):
        raise ValueError("keep must be 'first' or 'last'")
    if shards < 1 or shards > 64:
        raise ValueError("shards must be between 1 and 64")
    parsed = parse_jsonl(jsonl_text, require_objects=False, strict=False)
    records = parsed["records"]

    if dedupe_keys:
        if keep == "first":
            seen: set[str] = set()
            deduped: list[Any] = []
            for rec in records:
                key_tuple = [None if _get_dotted(rec, k) is _MISSING else _get_dotted(rec, k) for k in dedupe_keys]
                sig = json.dumps(key_tuple, sort_keys=True, ensure_ascii=False)
                if sig not in seen:
                    seen.add(sig)
                    deduped.append(rec)
        else:
            seen_map: dict[str, Any] = {}
            order: list[str] = []
            for rec in records:
                key_tuple = [None if _get_dotted(rec, k) is _MISSING else _get_dotted(rec, k) for k in dedupe_keys]
                sig = json.dumps(key_tuple, sort_keys=True, ensure_ascii=False)
                if sig not in seen_map:
                    order.append(sig)
                seen_map[sig] = rec
            deduped = [seen_map[s] for s in order]
    else:
        deduped = list(records)

    buckets: list[list[Any]] = [[] for _ in range(shards)]
    for idx, rec in enumerate(deduped):
        if shards == 1:
            bucket_idx = 0
        elif partition_key:
            pval = _get_dotted(rec, partition_key)
            raw = "" if pval is _MISSING else json.dumps(pval, sort_keys=True, ensure_ascii=False)
            digest = hashlib.sha256(raw.encode("utf-8")).digest()
            bucket_idx = int.from_bytes(digest[:4], "big") % shards
        else:
            bucket_idx = idx % shards
        buckets[bucket_idx].append(rec)

    return {
        "input_count": len(records),
        "deduped_count": len(deduped),
        "duplicates_removed": len(records) - len(deduped),
        "shard_count": shards,
        "shard_sizes": [len(b) for b in buckets],
        "shards": [{"index": i, "count": len(b), "jsonl": _to_jsonl(b), "records": b} for i, b in enumerate(buckets)],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_jsonl":
            res = parse_jsonl(
                jsonl_text=args["jsonl_text"],
                require_objects=bool(args.get("require_objects", False)),
                strict=bool(args.get("strict", False)),
                max_errors=int(args.get("max_errors", 50)),
            )
        elif tool_name == "filter_jsonl":
            res = filter_jsonl(
                jsonl_text=args["jsonl_text"],
                predicates=args["predicates"],
                match_mode=str(args.get("match_mode", "all")),
                limit=int(args["limit"]) if args.get("limit") is not None else None,
            )
        elif tool_name == "project_flatten_jsonl":
            res = project_flatten_jsonl(
                jsonl_text=args["jsonl_text"],
                fields=args.get("fields"),
                flatten=bool(args.get("flatten", False)),
                separator=str(args.get("separator", ".")),
            )
        elif tool_name == "infer_jsonl_schema":
            res = infer_jsonl_schema(
                jsonl_text=args["jsonl_text"],
                max_samples=int(args.get("max_samples", 3)),
            )
        elif tool_name == "dedupe_partition_jsonl":
            res = dedupe_partition_jsonl(
                jsonl_text=args["jsonl_text"],
                dedupe_keys=args.get("dedupe_keys"),
                keep=str(args.get("keep", "first")),
                shards=int(args.get("shards", 1)),
                partition_key=args.get("partition_key"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="NDJSON/JSONL stream processor")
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
