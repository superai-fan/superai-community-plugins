"""Offline analytical DPO, IPO, and SimPO-lite preference-optimization calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-dpo-loss-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_dpo_loss",
        "description": "Compute DPO/cDPO loss, implicit rewards, margin, and gradient weight for one pair.",
        "inputSchema": {
            "type": "object",
            "required": ["pi_chosen", "pi_rejected", "ref_chosen", "ref_rejected"],
            "properties": {
                "pi_chosen": {"type": "number"},
                "pi_rejected": {"type": "number"},
                "ref_chosen": {"type": "number"},
                "ref_rejected": {"type": "number"},
                "beta": {"type": "number", "default": 0.1},
                "label_smoothing": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "sweep_beta",
        "description": "Sweep KL-beta values to inspect reward margin sharpness and gradient saturation.",
        "inputSchema": {
            "type": "object",
            "required": ["pi_chosen", "pi_rejected", "ref_chosen", "ref_rejected"],
            "properties": {
                "pi_chosen": {"type": "number"},
                "pi_rejected": {"type": "number"},
                "ref_chosen": {"type": "number"},
                "ref_rejected": {"type": "number"},
                "betas": {"type": "array", "items": {"type": "number"}},
                "label_smoothing": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "compare_objectives",
        "description": "Compare DPO, IPO, and SimPO-lite losses on the same preference pair.",
        "inputSchema": {
            "type": "object",
            "required": ["pi_chosen", "pi_rejected", "ref_chosen", "ref_rejected"],
            "properties": {
                "pi_chosen": {"type": "number"},
                "pi_rejected": {"type": "number"},
                "ref_chosen": {"type": "number"},
                "ref_rejected": {"type": "number"},
                "beta": {"type": "number", "default": 0.1},
                "simpo_beta": {"type": "number", "default": 2.0},
                "simpo_gamma": {"type": "number", "default": 0.5},
                "chosen_len": {"type": "integer", "default": 1},
                "rejected_len": {"type": "integer", "default": 1},
            },
        },
    },
    {
        "name": "batch_eval_pairs",
        "description": "Evaluate a batch of preference pairs for mean loss, reward accuracy, and noisy pairs.",
        "inputSchema": {
            "type": "object",
            "required": ["pairs"],
            "properties": {
                "pairs": {"type": "array", "items": {"type": "object"}},
                "beta": {"type": "number", "default": 0.1},
                "label_smoothing": {"type": "number", "default": 0.0},
                "noisy_margin_threshold": {"type": "number", "default": -0.5},
            },
        },
    },
]


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _log_sigmoid(x: float) -> float:
    if x >= 0:
        return -math.log1p(math.exp(-x))
    return x - math.log1p(math.exp(x))


def _dpo_core(
    pi_c: float,
    pi_r: float,
    ref_c: float,
    ref_r: float,
    beta: float,
    smoothing: float,
) -> dict[str, Any]:
    if beta <= 0:
        raise ValueError("'beta' must be > 0.")
    if not (0.0 <= smoothing < 0.5):
        raise ValueError("'label_smoothing' must be within [0, 0.5).")

    logratio_c = pi_c - ref_c
    logratio_r = pi_r - ref_r
    reward_c = beta * logratio_c
    reward_r = beta * logratio_r
    margin = reward_c - reward_r

    loss = -((1.0 - smoothing) * _log_sigmoid(margin) + smoothing * _log_sigmoid(-margin))
    grad_weight = abs((1.0 - smoothing) * _sigmoid(-margin) - smoothing * _sigmoid(margin))
    win_prob = _sigmoid(margin)
    return {
        "beta": round(beta, 5),
        "label_smoothing": round(smoothing, 4),
        "chosen_reward": round(reward_c, 5),
        "rejected_reward": round(reward_r, 5),
        "reward_margin": round(margin, 5),
        "loss": round(loss, 5),
        "gradient_weight": round(grad_weight, 5),
        "chosen_win_prob": round(win_prob, 5),
        "reward_accurate": margin > 0.0,
    }


def _tool_calc_dpo_loss(args: dict[str, Any]) -> dict[str, Any]:
    return _dpo_core(
        float(args["pi_chosen"]),
        float(args["pi_rejected"]),
        float(args["ref_chosen"]),
        float(args["ref_rejected"]),
        float(args.get("beta", 0.1)),
        float(args.get("label_smoothing", 0.0)),
    )


def _tool_sweep_beta(args: dict[str, Any]) -> dict[str, Any]:
    betas_raw = args.get("betas") or [0.02, 0.05, 0.1, 0.2, 0.5, 1.0]
    if not isinstance(betas_raw, list) or not betas_raw:
        raise ValueError("'betas' must be a non-empty array.")
    pi_c = float(args["pi_chosen"])
    pi_r = float(args["pi_rejected"])
    ref_c = float(args["ref_chosen"])
    ref_r = float(args["ref_rejected"])
    smoothing = float(args.get("label_smoothing", 0.0))

    points = [_dpo_core(pi_c, pi_r, ref_c, ref_r, float(b), smoothing) for b in betas_raw]
    saturated = [p["beta"] for p in points if p["gradient_weight"] < 0.05]
    return {
        "point_count": len(points),
        "min_loss_beta": min(points, key=lambda p: p["loss"])["beta"],
        "saturated_betas": saturated,
        "sweep": points,
    }


def _tool_compare_objectives(args: dict[str, Any]) -> dict[str, Any]:
    pi_c = float(args["pi_chosen"])
    pi_r = float(args["pi_rejected"])
    ref_c = float(args["ref_chosen"])
    ref_r = float(args["ref_rejected"])
    beta = float(args.get("beta", 0.1))
    simpo_beta = float(args.get("simpo_beta", 2.0))
    simpo_gamma = float(args.get("simpo_gamma", 0.5))
    len_c = max(1, int(args.get("chosen_len", 1)))
    len_r = max(1, int(args.get("rejected_len", 1)))
    if beta <= 0 or simpo_beta <= 0:
        raise ValueError("'beta' and 'simpo_beta' must be > 0.")

    dpo = _dpo_core(pi_c, pi_r, ref_c, ref_r, beta, 0.0)
    h_val = (pi_c - ref_c) - (pi_r - ref_r)
    ipo_target = 1.0 / (2.0 * beta)
    ipo_loss = (h_val - ipo_target) ** 2

    avg_lp_c = pi_c / len_c
    avg_lp_r = pi_r / len_r
    simpo_margin = simpo_beta * (avg_lp_c - avg_lp_r) - simpo_gamma
    simpo_loss = -_log_sigmoid(simpo_margin)

    objectives = {
        "dpo": {"loss": dpo["loss"], "margin": dpo["reward_margin"], "grad_weight": dpo["gradient_weight"]},
        "ipo": {"loss": round(ipo_loss, 5), "target_margin": round(ipo_target, 5), "raw_logratio_diff": round(h_val, 5)},
        "simpo_lite": {
            "loss": round(simpo_loss, 5),
            "margin": round(simpo_margin, 5),
            "grad_weight": round(_sigmoid(-simpo_margin), 5),
            "chosen_avg_logprob": round(avg_lp_c, 5),
            "rejected_avg_logprob": round(avg_lp_r, 5),
        },
    }
    return {
        "beta": round(beta, 5),
        "chosen_len": len_c,
        "rejected_len": len_r,
        "length_ratio": round(len_c / len_r, 4),
        "objectives": objectives,
    }


def _tool_batch_eval_pairs(args: dict[str, Any]) -> dict[str, Any]:
    pairs = args.get("pairs")
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("'pairs' must be a non-empty array.")
    beta = float(args.get("beta", 0.1))
    smoothing = float(args.get("label_smoothing", 0.0))
    noisy_thresh = float(args.get("noisy_margin_threshold", -0.5))

    rows: list[dict[str, Any]] = []
    noisy_ids: list[str] = []
    for idx, p in enumerate(pairs):
        if not isinstance(p, dict):
            raise ValueError(f"Pair at index {idx} must be an object.")
        pid = str(p.get("id", f"pair_{idx + 1}"))
        res = _dpo_core(
            float(p["pi_chosen"]),
            float(p["pi_rejected"]),
            float(p["ref_chosen"]),
            float(p["ref_rejected"]),
            beta,
            smoothing,
        )
        if res["reward_margin"] <= noisy_thresh:
            noisy_ids.append(pid)
        rows.append({"id": pid, **res})

    margins = sorted(r["reward_margin"] for r in rows)
    n = len(rows)
    acc = sum(1 for r in rows if r["reward_accurate"]) / n
    return {
        "pair_count": n,
        "mean_loss": round(sum(r["loss"] for r in rows) / n, 5),
        "mean_margin": round(sum(margins) / n, 5),
        "median_margin": round(margins[n // 2], 5),
        "mean_grad_weight": round(sum(r["gradient_weight"] for r in rows) / n, 5),
        "reward_accuracy": round(acc, 4),
        "noisy_candidates": noisy_ids,
        "pairs": rows,
    }


_DISPATCH = {
    "calc_dpo_loss": _tool_calc_dpo_loss,
    "sweep_beta": _tool_sweep_beta,
    "compare_objectives": _tool_compare_objectives,
    "batch_eval_pairs": _tool_batch_eval_pairs,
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
    parser = argparse.ArgumentParser(description="DPO Loss & Margin Calculator CLI")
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
