"""Pure-stdlib offline container image layer-manifest differ and slimming advisor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-docker-layer-diff"

_MB = 1024 * 1024

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_layers",
        "description": "Compare v1 vs v2 container layer manifests for size delta, shared prefix, and cache-bust index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "v1": {"type": "array"},
                "v2": {"type": "array"},
            },
            "required": ["v1", "v2"],
        },
    },
    {
        "name": "find_bloat_hotspots",
        "description": "Rank largest container image layers and flag package/build bloat cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array"},
                "top_n": {"type": "integer"},
            },
            "required": ["layers"],
        },
    },
    {
        "name": "recommend_slimming",
        "description": "Generate prioritized slimming and layer-ordering recommendations for a manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array"},
            },
            "required": ["layers"],
        },
    },
    {
        "name": "summarize_manifest",
        "description": "Summarize layer count, total size in MB, empty layers, and largest-layer share.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array"},
            },
            "required": ["layers"],
        },
    },
    {
        "name": "check_size_budget",
        "description": "Evaluate an image manifest (and optional baseline) against CI size and growth budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidate": {"type": "array"},
                "baseline": {"type": "array"},
                "max_total_mb": {"type": "number"},
                "max_growth_mb": {"type": "number"},
            },
            "required": ["candidate"],
        },
    },
]


def _normalize_layers(layers: Any, label: str = "layers") -> list[dict[str, Any]]:
    if not isinstance(layers, list) or not layers:
        raise ValueError(f"{label} must be a non-empty list of layer objects")
    norm: list[dict[str, Any]] = []
    for idx, item in enumerate(layers):
        if not isinstance(item, dict):
            raise ValueError(f"Layer {idx} in {label} must be an object")
        digest = str(item.get("digest") or item.get("id") or f"layer-{idx}")
        size = max(0, int(item.get("size_bytes") or item.get("size") or 0))
        cmd = str(item.get("command") or item.get("created_by") or "")
        norm.append({"index": idx, "digest": digest, "size_bytes": size, "size_mb": round(size / _MB, 3), "command": cmd})
    return norm


def summarize_manifest(layers: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute summary metrics for a container layer manifest."""
    norm = _normalize_layers(layers)
    total_bytes = sum(l["size_bytes"] for l in norm)
    empty_count = sum(1 for l in norm if l["size_bytes"] == 0)
    largest = max(norm, key=lambda l: l["size_bytes"])
    top_share = round((largest["size_bytes"] / total_bytes) * 100.0, 2) if total_bytes > 0 else 0.0
    return {
        "layer_count": len(norm),
        "empty_layer_count": empty_count,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / _MB, 3),
        "largest_layer": {"index": largest["index"], "digest": largest["digest"], "size_mb": largest["size_mb"], "share_pct": top_share},
    }


def diff_layers(v1: list[dict[str, Any]], v2: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare v1 and v2 layer manifests and pinpoint the first cache-busting shift."""
    l1 = _normalize_layers(v1, "v1")
    l2 = _normalize_layers(v2, "v2")
    s1 = sum(l["size_bytes"] for l in l1)
    s2 = sum(l["size_bytes"] for l in l2)
    delta = s2 - s1

    shared_prefix = 0
    for a, b in zip(l1, l2):
        if a["digest"] == b["digest"]:
            shared_prefix += 1
        else:
            break

    first_shift = shared_prefix if shared_prefix < max(len(l1), len(l2)) else None
    repush_bytes = sum(l["size_bytes"] for l in l2[shared_prefix:])
    d1_set = {l["digest"] for l in l1}
    d2_set = {l["digest"] for l in l2}
    added = [l for l in l2 if l["digest"] not in d1_set]
    removed = [l for l in l1 if l["digest"] not in d2_set]
    largest_added = max(added, key=lambda l: l["size_bytes"]) if added else None

    return {
        "v1_total_mb": round(s1 / _MB, 3),
        "v2_total_mb": round(s2 / _MB, 3),
        "size_delta_bytes": delta,
        "size_delta_mb": round(delta / _MB, 3),
        "size_delta_pct": round((delta / s1) * 100.0, 2) if s1 > 0 else 0.0,
        "shared_prefix_layers": shared_prefix,
        "first_cache_bust_index": first_shift,
        "repush_bytes": repush_bytes,
        "repush_mb": round(repush_bytes / _MB, 3),
        "added_layer_count": len(added),
        "removed_layer_count": len(removed),
        "largest_added_layer": largest_added,
        "added_layers": added,
        "removed_layers": removed,
    }


def _classify_layer_cue(cmd: str, size_bytes: int) -> str | None:
    low = cmd.lower()
    if size_bytes >= 20 * _MB and "apt-get" in low and "rm -rf /var/lib/apt/lists" not in low:
        return "uncleaned_apt_cache"
    if size_bytes >= 20 * _MB and "pip install" in low and "--no-cache-dir" not in low:
        return "uncleaned_pip_cache"
    if size_bytes >= 30 * _MB and any(k in low for k in ("gcc", "build-essential", "clang", "go build", "cargo build")):
        return "build_toolchain_in_runtime"
    if size_bytes >= 25 * _MB and any(k in low for k in ("copy . ", "copy ./")):
        return "broad_context_copy"
    return None


def find_bloat_hotspots(layers: list[dict[str, Any]], top_n: int = 5) -> dict[str, Any]:
    """Rank largest layers and flag recognizable bloat cues."""
    norm = _normalize_layers(layers)
    total = sum(l["size_bytes"] for l in norm) or 1
    ranked = []
    for l in sorted(norm, key=lambda x: x["size_bytes"], reverse=True)[: max(1, int(top_n))]:
        ranked.append({
            **l,
            "share_pct": round((l["size_bytes"] / total) * 100.0, 2),
            "cue": _classify_layer_cue(l["command"], l["size_bytes"]),
        })
    return {"total_mb": round(sum(l["size_bytes"] for l in norm) / _MB, 3), "hotspots": ranked}


def recommend_slimming(layers: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate actionable container slimming recommendations."""
    norm = _normalize_layers(layers)
    recs: list[dict[str, Any]] = []
    cue_advice = {
        "uncleaned_apt_cache": "Remove /var/lib/apt/lists/* in the same RUN instruction to shrink layer size.",
        "uncleaned_pip_cache": "Pass --no-cache-dir to pip install to avoid storing wheels in the image.",
        "build_toolchain_in_runtime": "Move compilers/build tools to a builder stage and COPY only runtime artifacts.",
        "broad_context_copy": "Narrow COPY paths and maintain .dockerignore to prevent copying build artifacts.",
    }
    for l in norm:
        cue = _classify_layer_cue(l["command"], l["size_bytes"])
        if cue:
            recs.append({
                "layer_index": l["index"],
                "size_mb": l["size_mb"],
                "cue": cue,
                "recommendation": cue_advice[cue],
                "est_saving_mb": round(l["size_mb"] * (0.6 if cue == "build_toolchain_in_runtime" else 0.25), 2),
            })
    if len(norm) > 15:
        recs.append({
            "layer_index": -1,
            "size_mb": 0.0,
            "cue": "excessive_layer_count",
            "recommendation": f"Consolidate related RUN commands ({len(norm)} layers present) to reduce metadata overhead.",
            "est_saving_mb": 0.0,
        })
    est_total = round(sum(r["est_saving_mb"] for r in recs), 2)
    return {"recommendation_count": len(recs), "estimated_total_saving_mb": est_total, "recommendations": recs}


def check_size_budget(
    candidate: list[dict[str, Any]],
    baseline: list[dict[str, Any]] | None = None,
    max_total_mb: float = 500.0,
    max_growth_mb: float = 25.0,
) -> dict[str, Any]:
    """Enforce CI total image size and growth delta budgets."""
    cand_sum = summarize_manifest(candidate)
    failures: list[str] = []
    if cand_sum["total_mb"] > max_total_mb:
        failures.append(f"total_mb {cand_sum['total_mb']} exceeds budget {max_total_mb}")
    growth_mb = 0.0
    if baseline is not None:
        d = diff_layers(baseline, candidate)
        growth_mb = d["size_delta_mb"]
        if growth_mb > max_growth_mb:
            failures.append(f"size growth +{growth_mb} MB exceeds budget {max_growth_mb} MB")
    return {
        "passed": len(failures) == 0,
        "total_mb": cand_sum["total_mb"],
        "growth_mb": growth_mb,
        "failures": failures,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "diff_layers":
            result = diff_layers(payload["v1"], payload["v2"])
        elif name == "find_bloat_hotspots":
            result = find_bloat_hotspots(payload["layers"], top_n=int(payload.get("top_n", 5)))
        elif name == "recommend_slimming":
            result = recommend_slimming(payload["layers"])
        elif name == "summarize_manifest":
            result = summarize_manifest(payload["layers"])
        elif name == "check_size_budget":
            result = check_size_budget(
                payload["candidate"],
                baseline=payload.get("baseline"),
                max_total_mb=float(payload.get("max_total_mb", 500.0)),
                max_growth_mb=float(payload.get("max_growth_mb", 25.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline container image layer differ")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
