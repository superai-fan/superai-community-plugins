"""Offline LoRA, QLoRA, and DoRA fine-tuning parameter and VRAM calculator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-lora-param-calc"

_MODULE_SHAPES = {
    "q_proj": ("h", "h"),
    "k_proj": ("h", "h"),
    "v_proj": ("h", "h"),
    "o_proj": ("h", "h"),
    "gate_proj": ("h", "f"),
    "up_proj": ("h", "f"),
    "down_proj": ("f", "h"),
}
_DEFAULT_TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj")
_OPT_BYTES = {"adamw": 8.0, "adamw_8bit": 2.0, "sgd_momentum": 4.0}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_lora_params",
        "description": "Compute trainable parameter count, ratio, and checkpoint size for LoRA/QLoRA/DoRA.",
        "inputSchema": {
            "type": "object",
            "required": ["base_params_b", "num_layers", "hidden_dim", "rank"],
            "properties": {
                "base_params_b": {"type": "number"},
                "num_layers": {"type": "integer"},
                "hidden_dim": {"type": "integer"},
                "ffn_dim": {"type": "integer"},
                "rank": {"type": "integer"},
                "target_modules": {"type": "array", "items": {"type": "string"}},
                "mode": {"type": "string", "default": "lora"},
                "adapter_dtype_bytes": {"type": "number", "default": 2.0},
            },
        },
    },
    {
        "name": "estimate_training_vram",
        "description": "Estimate base weights, adapter, gradient, optimizer, and activation VRAM plus FLOPs.",
        "inputSchema": {
            "type": "object",
            "required": ["base_params_b", "num_layers", "hidden_dim", "rank"],
            "properties": {
                "mode": {"type": "string", "default": "lora"},
                "base_params_b": {"type": "number"},
                "num_layers": {"type": "integer"},
                "hidden_dim": {"type": "integer"},
                "ffn_dim": {"type": "integer"},
                "rank": {"type": "integer"},
                "target_modules": {"type": "array", "items": {"type": "string"}},
                "optimizer": {"type": "string", "default": "adamw"},
                "batch_size": {"type": "integer", "default": 2},
                "seq_len": {"type": "integer", "default": 2048},
                "grad_checkpointing": {"type": "boolean", "default": True},
                "total_tokens_m": {"type": "number", "default": 10.0},
                "gpu_vram_gb": {"type": "number"},
            },
        },
    },
    {
        "name": "compare_finetune_modes",
        "description": "Compare full fine-tuning, LoRA, QLoRA, and DoRA memory and compute requirements.",
        "inputSchema": {
            "type": "object",
            "required": ["base_params_b", "num_layers", "hidden_dim", "rank"],
            "properties": {
                "base_params_b": {"type": "number"},
                "num_layers": {"type": "integer"},
                "hidden_dim": {"type": "integer"},
                "ffn_dim": {"type": "integer"},
                "rank": {"type": "integer"},
                "batch_size": {"type": "integer", "default": 2},
                "seq_len": {"type": "integer", "default": 2048},
                "gpu_vram_gb": {"type": "number", "default": 24.0},
            },
        },
    },
    {
        "name": "recommend_rank_config",
        "description": "Find the highest feasible LoRA/QLoRA rank fitting a target GPU VRAM budget.",
        "inputSchema": {
            "type": "object",
            "required": ["base_params_b", "num_layers", "hidden_dim", "gpu_vram_gb"],
            "properties": {
                "base_params_b": {"type": "number"},
                "num_layers": {"type": "integer"},
                "hidden_dim": {"type": "integer"},
                "ffn_dim": {"type": "integer"},
                "gpu_vram_gb": {"type": "number"},
                "candidate_ranks": {"type": "array", "items": {"type": "integer"}},
                "batch_size": {"type": "integer", "default": 2},
                "seq_len": {"type": "integer", "default": 2048},
            },
        },
    },
]


def _resolve_dim(code: str, hidden: int, ffn: int) -> int:
    return hidden if code == "h" else ffn


def _calc_params_core(
    base_params_b: float,
    num_layers: int,
    hidden_dim: int,
    ffn_dim: int,
    rank: int,
    target_modules: list[str],
    mode: str,
    adapter_dtype_bytes: float,
) -> dict[str, Any]:
    if base_params_b <= 0 or num_layers < 1 or hidden_dim < 1 or ffn_dim < 1:
        raise ValueError("base_params_b, num_layers, hidden_dim, and ffn_dim must be positive.")
    mode_norm = mode.strip().lower()
    if mode_norm not in ("full", "lora", "qlora", "dora"):
        raise ValueError("mode must be one of 'full', 'lora', 'qlora', or 'dora'.")
    base_params = base_params_b * 1e9
    if mode_norm == "full":
        trainable = base_params
        targets: list[str] = ["all_params"]
    else:
        if rank < 1:
            raise ValueError("'rank' must be >= 1 for adapter modes.")
        targets = [str(m).strip() for m in target_modules] if target_modules else list(_DEFAULT_TARGETS)
        per_layer = 0
        for mod in targets:
            spec = _MODULE_SHAPES.get(mod)
            if spec is None:
                raise ValueError(f"Unknown target module '{mod}'.")
            d_in = _resolve_dim(spec[0], hidden_dim, ffn_dim)
            d_out = _resolve_dim(spec[1], hidden_dim, ffn_dim)
            per_layer += rank * (d_in + d_out)
            if mode_norm == "dora":
                # DoRA adds a learnable magnitude vector of size d_out per adapted projection
                per_layer += d_out
        trainable = float(per_layer * num_layers)

    ratio_pct = (trainable / base_params) * 100.0
    adapter_mb = (trainable * adapter_dtype_bytes) / (1024.0**2)
    return {
        "mode": mode_norm,
        "rank": 0 if mode_norm == "full" else rank,
        "target_modules": targets,
        "base_params_b": round(base_params_b, 3),
        "trainable_params": int(round(trainable)),
        "trainable_params_m": round(trainable / 1e6, 3),
        "trainable_ratio_pct": round(ratio_pct, 4),
        "adapter_checkpoint_mb": round(adapter_mb, 2),
    }


def _estimate_vram_core(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode", "lora")).strip().lower()
    base_b = float(args["base_params_b"])
    layers = int(args["num_layers"])
    hidden = int(args["hidden_dim"])
    ffn = int(args.get("ffn_dim", hidden * 4))
    rank = int(args.get("rank", 16))
    targets = args.get("target_modules") or list(_DEFAULT_TARGETS)
    optimizer = str(args.get("optimizer", "adamw")).strip().lower()
    if optimizer not in _OPT_BYTES:
        raise ValueError(f"optimizer must be one of {', '.join(_OPT_BYTES.keys())}.")
    batch = max(1, int(args.get("batch_size", 2)))
    seq_len = max(1, int(args.get("seq_len", 2048)))
    ckpt = bool(args.get("grad_checkpointing", True))
    tokens_m = max(0.01, float(args.get("total_tokens_m", 10.0)))

    p_info = _calc_params_core(base_b, layers, hidden, ffn, rank, targets, mode, 2.0)
    trainable = float(p_info["trainable_params"])

    base_bytes_per_param = 0.55 if mode == "qlora" else 2.0
    base_gb = (base_b * 1e9 * base_bytes_per_param) / (1024.0**3)
    adapter_gb = (trainable * 2.0) / (1024.0**3) if mode != "full" else 0.0
    grad_gb = (trainable * 2.0) / (1024.0**3)
    opt_gb = (trainable * _OPT_BYTES[optimizer]) / (1024.0**3)

    # Analytical activation memory estimate (bytes)
    factor = 2.0 if ckpt else 10.0
    act_bytes = batch * seq_len * hidden * layers * factor * 2.0
    act_gb = act_bytes / (1024.0**3)
    overhead_gb = 0.8 + (0.4 if mode == "dora" else 0.0)
    total_gb = base_gb + adapter_gb + grad_gb + opt_gb + act_gb + overhead_gb

    # Full FT ~6N FLOPs/token; adapter FT skips most base-weight grad matmuls (~4N)
    flop_mult = 6.0 if mode == "full" else (4.2 if mode == "dora" else 4.0)
    if ckpt:
        flop_mult += 1.0
    total_flops_t = (flop_mult * base_b * 1e9 * (tokens_m * 1e6)) / 1e12

    gpu_cap = args.get("gpu_vram_gb")
    fits = True if gpu_cap is None else total_gb <= float(gpu_cap)
    return {
        **p_info,
        "optimizer": optimizer,
        "grad_checkpointing": ckpt,
        "vram_breakdown_gb": {
            "base_weights": round(base_gb, 3),
            "adapters": round(adapter_gb, 3),
            "gradients": round(grad_gb, 3),
            "optimizer_states": round(opt_gb, 3),
            "activations": round(act_gb, 3),
            "overhead": round(overhead_gb, 3),
        },
        "total_vram_gb": round(total_gb, 3),
        "fits_gpu_budget": fits,
        "estimated_training_tflops": round(total_flops_t, 2),
    }


def _tool_calc_lora_params(args: dict[str, Any]) -> dict[str, Any]:
    hidden = int(args["hidden_dim"])
    return _calc_params_core(
        base_params_b=float(args["base_params_b"]),
        num_layers=int(args["num_layers"]),
        hidden_dim=hidden,
        ffn_dim=int(args.get("ffn_dim", hidden * 4)),
        rank=int(args["rank"]),
        target_modules=args.get("target_modules") or list(_DEFAULT_TARGETS),
        mode=str(args.get("mode", "lora")),
        adapter_dtype_bytes=float(args.get("adapter_dtype_bytes", 2.0)),
    )


def _tool_estimate_training_vram(args: dict[str, Any]) -> dict[str, Any]:
    return _estimate_vram_core(args)


def _tool_compare_finetune_modes(args: dict[str, Any]) -> dict[str, Any]:
    gpu_gb = float(args.get("gpu_vram_gb", 24.0))
    rows: list[dict[str, Any]] = []
    for mode, opt in (("full", "adamw"), ("lora", "adamw"), ("qlora", "adamw_8bit"), ("dora", "adamw_8bit")):
        res = _estimate_vram_core(
            {
                **args,
                "mode": mode,
                "optimizer": opt,
                "grad_checkpointing": True,
                "gpu_vram_gb": gpu_gb,
            }
        )
        rows.append(
            {
                "mode": mode,
                "optimizer": opt,
                "trainable_ratio_pct": res["trainable_ratio_pct"],
                "total_vram_gb": res["total_vram_gb"],
                "fits_gpu_budget": res["fits_gpu_budget"],
                "estimated_training_tflops": res["estimated_training_tflops"],
            }
        )
    fitting = [r["mode"] for r in rows if r["fits_gpu_budget"]]
    lowest = min(rows, key=lambda r: r["total_vram_gb"])
    return {
        "gpu_vram_gb": gpu_gb,
        "lowest_vram_mode": lowest["mode"],
        "fitting_modes": fitting,
        "modes": rows,
    }


def _tool_recommend_rank_config(args: dict[str, Any]) -> dict[str, Any]:
    gpu_gb = float(args["gpu_vram_gb"])
    ranks = sorted({int(r) for r in (args.get("candidate_ranks") or [8, 16, 32, 64])}, reverse=True)
    feasible: list[dict[str, Any]] = []
    for mode, opt in (("lora", "adamw"), ("lora", "adamw_8bit"), ("qlora", "adamw_8bit")):
        for rank in ranks:
            if rank < 1:
                continue
            res = _estimate_vram_core(
                {**args, "mode": mode, "optimizer": opt, "rank": rank, "grad_checkpointing": True, "gpu_vram_gb": gpu_gb}
            )
            if res["fits_gpu_budget"]:
                feasible.append(
                    {
                        "mode": mode,
                        "optimizer": opt,
                        "rank": rank,
                        "total_vram_gb": res["total_vram_gb"],
                        "headroom_gb": round(gpu_gb - res["total_vram_gb"], 3),
                        "trainable_params_m": res["trainable_params_m"],
                    }
                )
    if not feasible:
        return {"feasible": False, "gpu_vram_gb": gpu_gb, "recommended": None, "alternatives": []}
    best = max(feasible, key=lambda c: (c["rank"], c["mode"] == "lora", c["headroom_gb"]))
    return {
        "feasible": True,
        "gpu_vram_gb": gpu_gb,
        "recommended": best,
        "alternatives": feasible[:5],
    }


_DISPATCH = {
    "calc_lora_params": _tool_calc_lora_params,
    "estimate_training_vram": _tool_estimate_training_vram,
    "compare_finetune_modes": _tool_compare_finetune_modes,
    "recommend_rank_config": _tool_recommend_rank_config,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="LoRA & QLoRA Parameter Calculator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
