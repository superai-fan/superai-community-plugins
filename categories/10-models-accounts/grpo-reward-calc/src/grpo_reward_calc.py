"""Offline analytical RLVR/GRPO advantage, KL-penalty, and reward-hacking calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-grpo-reward-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_group_advantages",
        "description": "Compute GRPO group-relative advantages (with optional Dr.GRPO centering).",
        "inputSchema": {
            "type": "object",
            "required": ["rewards"],
            "properties": {
                "rewards": {"type": "array", "items": {"type": "number"}},
                "eps": {"type": "number", "default": 1e-6},
                "scale_by_std": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "calc_grpo_loss",
        "description": "Compute clipped GRPO surrogate loss and Schulman k3 KL penalty.",
        "inputSchema": {
            "type": "object",
            "required": ["rewards", "log_ratio", "ref_log_ratio"],
            "properties": {
                "rewards": {"type": "array", "items": {"type": "number"}},
                "log_ratio": {"type": "array", "items": {"type": "number"}},
                "ref_log_ratio": {"type": "array", "items": {"type": "number"}},
                "clip_eps": {"type": "number", "default": 0.2},
                "kl_beta": {"type": "number", "default": 0.04},
                "scale_by_std": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "detect_reward_hacking",
        "description": "Detect length-reward inflation, degenerate groups, and outlier reward spikes.",
        "inputSchema": {
            "type": "object",
            "required": ["rollouts"],
            "properties": {
                "rollouts": {"type": "array", "items": {"type": "object"}},
                "length_corr_threshold": {"type": "number", "default": 0.45},
                "z_outlier_threshold": {"type": "number", "default": 2.5},
            },
        },
    },
    {
        "name": "sweep_kl_coeff",
        "description": "Sweep KL penalty coefficients beta to analyze total loss and KL dominance.",
        "inputSchema": {
            "type": "object",
            "required": ["rewards", "log_ratio", "ref_log_ratio"],
            "properties": {
                "rewards": {"type": "array", "items": {"type": "number"}},
                "log_ratio": {"type": "array", "items": {"type": "number"}},
                "ref_log_ratio": {"type": "array", "items": {"type": "number"}},
                "betas": {"type": "array", "items": {"type": "number"}},
                "clip_eps": {"type": "number", "default": 0.2},
            },
        },
    },
]


def _float_list(raw: Any, name: str) -> list[float]:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"'{name}' must be a non-empty array of numbers.")
    out: list[float] = []
    for val in raw:
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
            raise ValueError(f"'{name}' must contain only finite numbers.")
        out.append(float(val))
    return out


def _advantages_core(rewards: list[float], eps: float = 1e-6, scale_by_std: bool = True) -> dict[str, Any]:
    if eps <= 0:
        raise ValueError("'eps' must be > 0.")
    n = len(rewards)
    mean_r = sum(rewards) / n
    var_r = sum((r - mean_r) ** 2 for r in rewards) / n
    std_r = math.sqrt(var_r)
    degenerate = std_r < 1e-8
    if degenerate:
        advs = [0.0] * n
    elif scale_by_std:
        advs = [(r - mean_r) / (std_r + eps) for r in rewards]
    else:
        advs = [r - mean_r for r in rewards]
    return {
        "group_size": n,
        "mean_reward": round(mean_r, 5),
        "std_reward": round(std_r, 5),
        "min_reward": round(min(rewards), 5),
        "max_reward": round(max(rewards), 5),
        "degenerate": degenerate,
        "scale_by_std": scale_by_std,
        "advantages": [round(a, 5) for a in advs],
    }


def _loss_core(
    rewards: list[float],
    log_ratio: list[float],
    ref_log_ratio: list[float],
    clip_eps: float,
    kl_beta: float,
    scale_by_std: bool,
) -> dict[str, Any]:
    n = len(rewards)
    if len(log_ratio) != n or len(ref_log_ratio) != n:
        raise ValueError("'rewards', 'log_ratio', and 'ref_log_ratio' must share equal length.")
    if clip_eps <= 0 or clip_eps >= 1.0:
        raise ValueError("'clip_eps' must be within (0, 1).")
    if kl_beta < 0:
        raise ValueError("'kl_beta' must be >= 0.")

    adv_info = _advantages_core(rewards, scale_by_std=scale_by_std)
    advs = adv_info["advantages"]

    pg_losses: list[float] = []
    kl_terms: list[float] = []
    clipped = 0
    for adv, lr, rlr in zip(advs, log_ratio, ref_log_ratio):
        ratio = math.exp(max(-20.0, min(20.0, lr)))
        clamped = max(1.0 - clip_eps, min(1.0 + clip_eps, ratio))
        if abs(ratio - clamped) > 1e-12:
            clipped += 1
        surr1 = ratio * adv
        surr2 = clamped * adv
        pg_losses.append(-min(surr1, surr2))
        # Schulman k3 unbiased non-negative KL estimator: exp(rlr) - rlr - 1
        safe_rlr = max(-20.0, min(20.0, rlr))
        kl_terms.append(max(0.0, math.exp(safe_rlr) - safe_rlr - 1.0))

    mean_pg = sum(pg_losses) / n
    mean_kl = sum(kl_terms) / n
    kl_pen = kl_beta * mean_kl
    total_loss = mean_pg + kl_pen
    denom = abs(mean_pg) + kl_pen
    return {
        "group_size": n,
        "kl_beta": round(kl_beta, 5),
        "clip_eps": round(clip_eps, 4),
        "degenerate_group": adv_info["degenerate"],
        "pg_loss": round(mean_pg, 5),
        "mean_kl_k3": round(mean_kl, 5),
        "kl_penalty": round(kl_pen, 5),
        "total_loss": round(total_loss, 5),
        "clip_fraction": round(clipped / n, 4),
        "kl_share_pct": round((kl_pen / denom) * 100.0, 2) if denom > 0 else 0.0,
    }


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return (num / (dx * dy)) if (dx > 0 and dy > 0) else 0.0


def _tool_calc_group_advantages(args: dict[str, Any]) -> dict[str, Any]:
    rewards = _float_list(args.get("rewards"), "rewards")
    return _advantages_core(
        rewards,
        eps=float(args.get("eps", 1e-6)),
        scale_by_std=bool(args.get("scale_by_std", True)),
    )


def _tool_calc_grpo_loss(args: dict[str, Any]) -> dict[str, Any]:
    return _loss_core(
        _float_list(args.get("rewards"), "rewards"),
        _float_list(args.get("log_ratio"), "log_ratio"),
        _float_list(args.get("ref_log_ratio"), "ref_log_ratio"),
        float(args.get("clip_eps", 0.2)),
        float(args.get("kl_beta", 0.04)),
        bool(args.get("scale_by_std", True)),
    )


def _tool_detect_reward_hacking(args: dict[str, Any]) -> dict[str, Any]:
    rollouts = args.get("rollouts")
    if not isinstance(rollouts, list) or len(rollouts) < 2:
        raise ValueError("'rollouts' must contain at least 2 rollout objects.")
    len_thresh = float(args.get("length_corr_threshold", 0.45))
    z_thresh = float(args.get("z_outlier_threshold", 2.5))

    rewards: list[float] = []
    lengths: list[float] = []
    groups: dict[str, list[float]] = {}
    for idx, row in enumerate(rollouts):
        if not isinstance(row, dict):
            raise ValueError(f"Rollout at index {idx} must be an object.")
        r = float(row["reward"])
        length = float(row.get("length", 0.0))
        gid = str(row.get("group_id", "g0"))
        rewards.append(r)
        lengths.append(length)
        groups.setdefault(gid, []).append(r)

    mean_r = sum(rewards) / len(rewards)
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in rewards) / len(rewards))
    outliers: list[dict[str, Any]] = []
    if std_r > 1e-8:
        for idx, r in enumerate(rewards):
            z = (r - mean_r) / std_r
            if abs(z) >= z_thresh:
                outliers.append(
                    {
                        "id": str(rollouts[idx].get("id", f"r_{idx}")),
                        "reward": round(r, 4),
                        "z_score": round(z, 3),
                    }
                )

    degenerate_groups = []
    for gid, vals in sorted(groups.items()):
        if len(vals) >= 2 and (max(vals) - min(vals)) < 1e-8:
            degenerate_groups.append(gid)

    len_corr = _pearson(lengths, rewards) if any(l > 0 for l in lengths) else 0.0
    flags: list[str] = []
    if abs(len_corr) >= len_thresh:
        flags.append("length_reward_correlation")
    if outliers:
        flags.append("reward_outliers")
    if degenerate_groups:
        flags.append("degenerate_groups")

    return {
        "rollout_count": len(rollouts),
        "length_reward_corr": round(len_corr, 4),
        "degenerate_groups": degenerate_groups,
        "outlier_count": len(outliers),
        "outliers": outliers,
        "flags": flags,
        "hacking_risk": "high" if len(flags) >= 2 else ("medium" if flags else "low"),
    }


def _tool_sweep_kl_coeff(args: dict[str, Any]) -> dict[str, Any]:
    rewards = _float_list(args.get("rewards"), "rewards")
    lr = _float_list(args.get("log_ratio"), "log_ratio")
    rlr = _float_list(args.get("ref_log_ratio"), "ref_log_ratio")
    clip_eps = float(args.get("clip_eps", 0.2))
    betas = [float(b) for b in (args.get("betas") or [0.0, 0.01, 0.04, 0.1, 0.25])]

    rows = [_loss_core(rewards, lr, rlr, clip_eps, beta, True) for beta in betas]
    kl_dominated = [r["kl_beta"] for r in rows if r["kl_share_pct"] >= 50.0]
    return {
        "sweep_count": len(rows),
        "kl_dominated_betas": kl_dominated,
        "rows": rows,
    }


_DISPATCH = {
    "calc_group_advantages": _tool_calc_group_advantages,
    "calc_grpo_loss": _tool_calc_grpo_loss,
    "detect_reward_hacking": _tool_detect_reward_hacking,
    "sweep_kl_coeff": _tool_sweep_kl_coeff,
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
    parser = argparse.ArgumentParser(description="GRPO Reward Calculator CLI")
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
