"""Local model catalog, VRAM estimator, capability matcher, and discovery manifest merger.

Pure Python 3.12 stdlib implementation handling Ollama/GGUF/llama-style metadata.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-local-llm-registry"

# Effective bits per parameter including typical block metadata overhead.
QUANT_BPP: dict[str, float] = {
    "Q2_K": 2.62,
    "Q3_K": 3.44,
    "Q4_0": 4.5,
    "Q4_K_M": 4.85,
    "Q4": 4.85,
    "Q5_K_M": 5.68,
    "Q5": 5.68,
    "Q6_K": 6.56,
    "Q8_0": 8.5,
    "Q8": 8.5,
    "FP16": 16.0,
    "BF16": 16.0,
    "FP32": 32.0,
}

KV_BYTES_PER_ELEMENT: dict[str, float] = {
    "FP16": 2.0,
    "BF16": 2.0,
    "Q8_0": 1.0,
    "Q4_0": 0.55,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_vram",
        "description": "Estimate model weight memory, KV cache, overhead, and GPU tier by quantization.",
        "inputSchema": {
            "type": "object",
            "required": ["params_b"],
            "properties": {
                "params_b": {"type": "number", "exclusiveMinimum": 0},
                "quantization": {"type": "string", "default": "Q4_K_M"},
                "context_length": {"type": "integer", "minimum": 1, "default": 4096},
                "kv_cache_quant": {"type": "string", "default": "FP16"},
                "layers": {"type": "integer", "minimum": 1},
                "kv_heads": {"type": "integer", "minimum": 1},
                "head_dim": {"type": "integer", "minimum": 1},
                "overhead_gb": {"type": "number", "minimum": 0, "default": 0.75},
                "available_vram_gb": {"type": "number", "minimum": 0},
            },
        },
    },
    {
        "name": "match_models",
        "description": "Filter and rank catalog models by capabilities, context window, format, and VRAM budget.",
        "inputSchema": {
            "type": "object",
            "required": ["models"],
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "required_capabilities": {"type": "array", "items": {"type": "string"}},
                "min_context": {"type": "integer", "minimum": 0, "default": 0},
                "max_vram_gb": {"type": "number", "minimum": 0},
                "formats": {"type": "array", "items": {"type": "string"}},
                "family": {"type": "string"},
                "context_length": {"type": "integer", "minimum": 1, "default": 4096},
                "kv_cache_quant": {"type": "string", "default": "FP16"},
            },
        },
    },
    {
        "name": "merge_manifests",
        "description": "Merge multiple Ollama/GGUF/llama discovery manifests and deduplicate entries.",
        "inputSchema": {
            "type": "object",
            "required": ["manifests"],
            "properties": {
                "manifests": {"type": "array", "items": {"type": "object"}},
                "conflict_policy": {"type": "string", "enum": ["prefer_latest", "prefer_first"], "default": "prefer_latest"},
            },
        },
    },
]


def _normalize_quant(quant: str) -> str:
    key = quant.strip().upper().replace("-", "_")
    if key not in QUANT_BPP:
        raise ValueError(f"Unsupported quantization: {quant!r}. Supported: {sorted(QUANT_BPP)}")
    return key


def _default_arch_for_size(params_b: float) -> tuple[int, int, int]:
    """Approximate (layers, kv_heads, head_dim) for common dense decoder models."""
    if params_b <= 2.0:
        return (24, 4, 64)
    if params_b <= 4.5:
        return (28, 8, 128)
    if params_b <= 10.0:
        return (32, 8, 128)
    if params_b <= 20.0:
        return (40, 8, 128)
    if params_b <= 40.0:
        return (64, 8, 128)
    return (80, 8, 128)


def _gpu_tier(total_gb: float) -> str:
    if total_gb <= 6.0:
        return "6GB entry GPU / integrated"
    if total_gb <= 8.0:
        return "8GB consumer GPU"
    if total_gb <= 12.0:
        return "12GB consumer GPU"
    if total_gb <= 16.0:
        return "16GB consumer/pro GPU"
    if total_gb <= 24.0:
        return "24GB enthusiast GPU"
    if total_gb <= 48.0:
        return "48GB workstation GPU"
    return "80GB+ multi-GPU / datacenter"


def estimate_vram(
    params_b: float,
    quantization: str = "Q4_K_M",
    context_length: int = 4096,
    kv_cache_quant: str = "FP16",
    *,
    layers: int | None = None,
    kv_heads: int | None = None,
    head_dim: int | None = None,
    overhead_gb: float = 0.75,
    available_vram_gb: float | None = None,
) -> dict[str, Any]:
    """Estimate VRAM usage in GiB for weights, KV cache, and runtime overhead."""
    size_b = float(params_b)
    if size_b <= 0:
        raise ValueError("params_b must be > 0")
    ctx = int(context_length)
    if ctx < 1:
        raise ValueError("context_length must be >= 1")
    oh = float(overhead_gb)
    if oh < 0:
        raise ValueError("overhead_gb must be >= 0")

    quant_key = _normalize_quant(quantization)
    kv_key = kv_cache_quant.strip().upper().replace("-", "_")
    if kv_key not in KV_BYTES_PER_ELEMENT:
        raise ValueError(f"Unsupported kv_cache_quant: {kv_cache_quant!r}")

    bpp = QUANT_BPP[quant_key]
    weight_bytes = size_b * 1_000_000_000 * (bpp / 8.0)
    weights_gb = weight_bytes / (1024 ** 3)

    d_layers, d_kv_heads, d_head_dim = _default_arch_for_size(size_b)
    n_layers = int(layers) if layers is not None else d_layers
    n_kv_heads = int(kv_heads) if kv_heads is not None else d_kv_heads
    n_head_dim = int(head_dim) if head_dim is not None else d_head_dim
    if n_layers < 1 or n_kv_heads < 1 or n_head_dim < 1:
        raise ValueError("layers, kv_heads, and head_dim must be >= 1")

    # 2 tensors (K and V) per layer.
    kv_bytes = 2.0 * n_layers * n_kv_heads * n_head_dim * ctx * KV_BYTES_PER_ELEMENT[kv_key]
    kv_cache_gb = kv_bytes / (1024 ** 3)
    total_gb = weights_gb + kv_cache_gb + oh

    result: dict[str, Any] = {
        "params_b": size_b,
        "quantization": quant_key,
        "bits_per_param": bpp,
        "context_length": ctx,
        "kv_cache_quant": kv_key,
        "weights_gb": round(weights_gb, 2),
        "kv_cache_gb": round(kv_cache_gb, 2),
        "overhead_gb": round(oh, 2),
        "total_vram_gb": round(total_gb, 2),
        "recommended_tier": _gpu_tier(total_gb),
    }
    if available_vram_gb is not None:
        avail = float(available_vram_gb)
        if avail < 0:
            raise ValueError("available_vram_gb must be >= 0")
        result["available_vram_gb"] = avail
        result["fits_vram"] = total_gb <= avail
        result["headroom_gb"] = round(avail - total_gb, 2)
    return result


def _normalize_model(raw: dict[str, Any], source: str = "catalog") -> dict[str, Any]:
    model_id = str(raw.get("id") or raw.get("name") or "").strip()
    if not model_id:
        raise ValueError("Each model entry must include 'id' or 'name'")
    quant = str(raw.get("quantization") or "Q4_K_M").upper().replace("-", "_")
    fmt = str(raw.get("format") or "gguf").lower()
    caps = sorted({str(c).strip().lower() for c in raw.get("capabilities", ["chat"]) if str(c).strip()})
    params_b = float(raw.get("params_b", 7.0))
    context_max = int(raw.get("context_length", 8192))
    return {
        "id": model_id,
        "family": str(raw.get("family") or model_id.split(":")[0].split("-")[0]).lower(),
        "format": fmt,
        "params_b": params_b,
        "quantization": quant if quant in QUANT_BPP else "Q4_K_M",
        "context_length": context_max,
        "capabilities": caps,
        "tags": list(raw.get("tags", [])),
        "updated_at": str(raw.get("updated_at") or ""),
        "sources": list(dict.fromkeys([*raw.get("sources", []), source])),
    }


def match_models(
    models: list[dict[str, Any]],
    *,
    required_capabilities: list[str] | None = None,
    min_context: int = 0,
    max_vram_gb: float | None = None,
    formats: list[str] | None = None,
    family: str | None = None,
    context_length: int = 4096,
    kv_cache_quant: str = "FP16",
) -> dict[str, Any]:
    """Filter and score local model catalog entries against target constraints."""
    if not isinstance(models, list):
        raise ValueError("models must be a list")
    req_caps = {c.strip().lower() for c in (required_capabilities or []) if c.strip()}
    allowed_fmts = {f.strip().lower() for f in (formats or []) if f.strip()}
    fam_filter = family.strip().lower() if family else None

    matched: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for raw in models:
        norm = _normalize_model(raw)
        est = estimate_vram(
            norm["params_b"],
            norm["quantization"],
            context_length=min(context_length, norm["context_length"]) if norm["context_length"] > 0 else context_length,
            kv_cache_quant=kv_cache_quant,
            available_vram_gb=max_vram_gb,
        )
        reasons: list[str] = []
        if not req_caps.issubset(set(norm["capabilities"])):
            missing = sorted(req_caps - set(norm["capabilities"]))
            reasons.append(f"missing_capabilities:{','.join(missing)}")
        if norm["context_length"] < min_context:
            reasons.append(f"context_too_small:{norm['context_length']}<{min_context}")
        if allowed_fmts and norm["format"] not in allowed_fmts:
            reasons.append(f"format_mismatch:{norm['format']}")
        if fam_filter and norm["family"] != fam_filter:
            reasons.append(f"family_mismatch:{norm['family']}")
        if max_vram_gb is not None and not est.get("fits_vram", False):
            reasons.append(f"vram_exceeded:{est['total_vram_gb']}>{max_vram_gb}")

        if reasons:
            rejected.append({"id": norm["id"], "reasons": reasons})
        else:
            score = round(norm["params_b"] * 2.0 + len(norm["capabilities"]) * 3.0 + min(norm["context_length"], 131072) / 16384.0, 2)
            matched.append({**norm, "vram_estimate": est, "fit_score": score})

    matched.sort(key=lambda m: (-m["fit_score"], m["vram_estimate"]["total_vram_gb"], m["id"]))
    return {"matched_count": len(matched), "rejected_count": len(rejected), "matches": matched, "rejected": rejected}


def merge_manifests(
    manifests: list[dict[str, Any]],
    conflict_policy: str = "prefer_latest",
) -> dict[str, Any]:
    """Merge multiple discovery manifests and deduplicate by canonical model key."""
    if not isinstance(manifests, list) or not manifests:
        raise ValueError("manifests must be a non-empty list")
    if conflict_policy not in {"prefer_latest", "prefer_first"}:
        raise ValueError(f"Unsupported conflict_policy: {conflict_policy!r}")

    registry: dict[str, dict[str, Any]] = {}
    duplicates_merged = 0
    total_input = 0

    for idx, manifest in enumerate(manifests):
        if not isinstance(manifest, dict):
            raise ValueError("Each manifest must be an object")
        source = str(manifest.get("source") or f"manifest-{idx + 1}")
        items = manifest.get("models", [])
        if not isinstance(items, list):
            raise ValueError(f"Manifest {source!r} field 'models' must be a list")
        for raw in items:
            total_input += 1
            norm = _normalize_model(raw, source=source)
            key = f"{norm['family']}:{norm['params_b']:g}:{norm['quantization']}"
            if key not in registry:
                registry[key] = norm
                continue
            duplicates_merged += 1
            existing = registry[key]
            merged_sources = list(dict.fromkeys([*existing["sources"], *norm["sources"]]))
            merged_caps = sorted(set(existing["capabilities"]) | set(norm["capabilities"]))
            merged_tags = sorted(set(existing["tags"]) | set(norm["tags"]))
            use_new = conflict_policy == "prefer_latest" and (
                not existing["updated_at"] or norm["updated_at"] >= existing["updated_at"]
            )
            winner = dict(norm if use_new else existing)
            winner["sources"] = merged_sources
            winner["capabilities"] = merged_caps
            winner["tags"] = merged_tags
            winner["context_length"] = max(existing["context_length"], norm["context_length"])
            registry[key] = winner

    merged = sorted(registry.values(), key=lambda m: (m["family"], m["params_b"], m["quantization"], m["id"]))
    return {
        "input_entries": total_input,
        "unique_models": len(merged),
        "duplicates_merged": duplicates_merged,
        "conflict_policy": conflict_policy,
        "models": merged,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH/SuperAI tool calls."""
    args = arguments or {}
    try:
        if not isinstance(args, dict):
            return {"ok": False, "error": "arguments must be an object"}
        if tool_name == "estimate_vram":
            return {
                "ok": True,
                "result": estimate_vram(
                    args["params_b"],
                    quantization=str(args.get("quantization", "Q4_K_M")),
                    context_length=int(args.get("context_length", 4096)),
                    kv_cache_quant=str(args.get("kv_cache_quant", "FP16")),
                    layers=args.get("layers"),
                    kv_heads=args.get("kv_heads"),
                    head_dim=args.get("head_dim"),
                    overhead_gb=float(args.get("overhead_gb", 0.75)),
                    available_vram_gb=args.get("available_vram_gb"),
                ),
            }
        if tool_name == "match_models":
            return {
                "ok": True,
                "result": match_models(
                    args["models"],
                    required_capabilities=args.get("required_capabilities"),
                    min_context=int(args.get("min_context", 0)),
                    max_vram_gb=args.get("max_vram_gb"),
                    formats=args.get("formats"),
                    family=args.get("family"),
                    context_length=int(args.get("context_length", 4096)),
                    kv_cache_quant=str(args.get("kv_cache_quant", "FP16")),
                ),
            }
        if tool_name == "merge_manifests":
            return {
                "ok": True,
                "result": merge_manifests(
                    args["manifests"],
                    conflict_policy=str(args.get("conflict_policy", "prefer_latest")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Local LLM Registry")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    response = handle_tool(parsed.tool, args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
