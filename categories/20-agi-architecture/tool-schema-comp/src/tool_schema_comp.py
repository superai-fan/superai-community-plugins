"""MCP tool catalog token-footprint analyzer, lossless schema compressor, and parity verifier."""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-schema-comp"

NON_CONTRACT_KEYS = frozenset({"$comment", "title", "examples", "deprecated"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "measure_footprint",
        "description": "Measure per-tool and total token footprint for an MCP tool catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "compress_catalog",
        "description": "Losslessly compress MCP tool specs by stripping non-contract metadata and shortening verbose prose.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "max_desc_chars": {"type": "integer", "default": 110},
                "max_prop_desc_chars": {"type": "integer", "default": 60},
                "drop_prop_descriptions": {"type": "boolean", "default": False},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "verify_contract_parity",
        "description": "Verify that original and compressed tool catalogs preserve identical parameter contracts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_tools": {"type": "array", "items": {"type": "object"}},
                "compressed_tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["original_tools", "compressed_tools"],
        },
    },
    {
        "name": "recommend_trim_targets",
        "description": "Recommend the highest-impact tools to trim or split to meet a catalog token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "target_budget_tokens": {"type": "integer"},
            },
            "required": ["tools", "target_budget_tokens"],
        },
    },
]


def _estimate_tokens(obj: Any) -> int:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", raw))
    words = len(re.findall(r"[A-Za-z0-9_]+", raw))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", raw))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.2 + punct * 0.4)))


def _shorten_prose(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", text.strip())
    if len(clean) <= max_chars:
        return clean
    first_sent = re.split(r"(?<=[.!?。！？])\s+", clean)[0]
    if 12 <= len(first_sent) <= max_chars:
        return first_sent
    clipped = clean[: max(1, max_chars - 3)].rstrip(" ,;:-")
    return clipped + "..."


def _count_non_contract(schema: Any) -> int:
    if isinstance(schema, dict):
        return sum(1 for k in schema if k in NON_CONTRACT_KEYS) + sum(_count_non_contract(v) for v in schema.values())
    if isinstance(schema, list):
        return sum(_count_non_contract(item) for item in schema)
    return 0


def measure_footprint(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure token overhead for each tool spec in a catalog."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    rows = []
    total = 0
    for tool in tools:
        toks = _estimate_tokens(tool)
        total += toks
        schema = tool.get("inputSchema", {})
        props = schema.get("properties", {}) if isinstance(schema, dict) else {}
        rows.append(
            {
                "name": str(tool.get("name", "unnamed")),
                "estimated_tokens": toks,
                "param_count": len(props),
                "description_chars": len(str(tool.get("description", ""))),
                "non_contract_keys": _count_non_contract(schema),
            }
        )
    rows.sort(key=lambda r: (-r["estimated_tokens"], r["name"]))
    return {"plugin_id": PLUGIN_ID, "tool_count": len(tools), "total_tokens": total, "tools": rows}


def _compact_schema(schema: dict[str, Any], max_prop_desc_chars: int, drop_prop_descs: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in schema.items():
        if key in NON_CONTRACT_KEYS:
            continue
        if key == "description" and isinstance(val, str):
            if drop_prop_descs:
                continue
            out[key] = _shorten_prose(val, max_prop_desc_chars)
        elif key == "properties" and isinstance(val, dict):
            out[key] = {
                pk: (_compact_schema(pv, max_prop_desc_chars, drop_prop_descs) if isinstance(pv, dict) else pv)
                for pk, pv in val.items()
            }
        elif key == "items" and isinstance(val, dict):
            out[key] = _compact_schema(val, max_prop_desc_chars, drop_prop_descs)
        else:
            out[key] = copy.deepcopy(val)
    return out


def compress_catalog(
    tools: list[dict[str, Any]],
    max_desc_chars: int = 110,
    max_prop_desc_chars: int = 60,
    drop_prop_descriptions: bool = False,
) -> dict[str, Any]:
    """Compress tool descriptions and strip non-contract metadata losslessly."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    orig_tokens = sum(_estimate_tokens(t) for t in tools)
    compressed = []
    for tool in tools:
        new_t: dict[str, Any] = {
            "name": tool["name"],
            "description": _shorten_prose(str(tool.get("description", "")), max_desc_chars),
        }
        schema = tool.get("inputSchema")
        if isinstance(schema, dict):
            new_t["inputSchema"] = _compact_schema(schema, max_prop_desc_chars, drop_prop_descriptions)
        compressed.append(new_t)

    comp_tokens = sum(_estimate_tokens(t) for t in compressed)
    saved = max(0, orig_tokens - comp_tokens)
    parity = verify_contract_parity(tools, compressed)
    return {
        "plugin_id": PLUGIN_ID,
        "original_tokens": orig_tokens,
        "compressed_tokens": comp_tokens,
        "tokens_saved": saved,
        "savings_ratio": round(saved / max(1, orig_tokens), 4),
        "contract_parity_ok": parity["parity_ok"],
        "compressed_tools": compressed,
    }


def _contract_sig(schema: dict[str, Any]) -> dict[str, Any]:
    props = schema.get("properties", {}) if isinstance(schema.get("properties"), dict) else {}
    return {
        "type": schema.get("type"),
        "required": sorted(str(r) for r in schema.get("required", [])),
        "properties": {
            k: {
                "type": v.get("type"),
                "enum": v.get("enum"),
                "minimum": v.get("minimum"),
                "maximum": v.get("maximum"),
            }
            for k, v in sorted(props.items())
            if isinstance(v, dict)
        },
    }


def verify_contract_parity(original_tools: list[dict[str, Any]], compressed_tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Check that compressed tools preserve names, types, required keys, enums, and bounds."""
    orig_map = {str(t["name"]): t for t in original_tools}
    comp_map = {str(t["name"]): t for t in compressed_tools}
    mismatches = []

    if set(orig_map.keys()) != set(comp_map.keys()):
        mismatches.append("Tool name sets differ between original and compressed catalogs.")
    for name in sorted(set(orig_map.keys()) & set(comp_map.keys())):
        o_sig = _contract_sig(orig_map[name].get("inputSchema", {}))
        c_sig = _contract_sig(comp_map[name].get("inputSchema", {}))
        if o_sig != c_sig:
            mismatches.append(f"Contract mismatch for tool '{name}'.")

    return {"plugin_id": PLUGIN_ID, "parity_ok": len(mismatches) == 0, "mismatches": mismatches}


def recommend_trim_targets(tools: list[dict[str, Any]], target_budget_tokens: int) -> dict[str, Any]:
    """Identify which tools to compress first to hit target_budget_tokens."""
    if target_budget_tokens < 1:
        raise ValueError("target_budget_tokens must be positive")
    fp = measure_footprint(tools)
    overage = max(0, fp["total_tokens"] - target_budget_tokens)
    comp = compress_catalog(tools, max_desc_chars=80, max_prop_desc_chars=40, drop_prop_descriptions=True)
    comp_map = {t["name"]: _estimate_tokens(t) for t in comp["compressed_tools"]}

    candidates = []
    for row in fp["tools"]:
        gain = max(0, row["estimated_tokens"] - comp_map.get(row["name"], row["estimated_tokens"]))
        candidates.append({"name": row["name"], "current_tokens": row["estimated_tokens"], "potential_savings": gain, "non_contract_keys": row["non_contract_keys"]})
    candidates.sort(key=lambda c: (-c["potential_savings"], -c["current_tokens"], c["name"]))

    return {
        "plugin_id": PLUGIN_ID,
        "current_tokens": fp["total_tokens"],
        "target_budget_tokens": target_budget_tokens,
        "overage_tokens": overage,
        "within_budget": overage == 0,
        "max_lossless_savings": comp["tokens_saved"],
        "projected_tokens_after_trim": comp["compressed_tokens"],
        "targets": candidates,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "measure_footprint":
        return measure_footprint(tools=args["tools"])
    if name == "compress_catalog":
        return compress_catalog(
            tools=args["tools"],
            max_desc_chars=int(args.get("max_desc_chars", 110)),
            max_prop_desc_chars=int(args.get("max_prop_desc_chars", 60)),
            drop_prop_descriptions=bool(args.get("drop_prop_descriptions", False)),
        )
    if name == "verify_contract_parity":
        return verify_contract_parity(original_tools=args["original_tools"], compressed_tools=args["compressed_tools"])
    if name == "recommend_trim_targets":
        return recommend_trim_targets(tools=args["tools"], target_budget_tokens=int(args["target_budget_tokens"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="MCP Tool Catalog Token-Footprint Compressor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
