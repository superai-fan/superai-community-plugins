"""Pure-stdlib streaming Reservoir Sampling (Algorithm R / A-Res), Stratified Sampling, and drift checks."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-reservoir-sample"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "algorithm_r",
        "description": "Perform deterministic uniform Reservoir Sampling (Algorithm R) of size k.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "k": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["items", "k"],
        },
    },
    {
        "name": "weighted_ares",
        "description": "Perform deterministic weighted Reservoir Sampling (Algorithm A-Res) over {item, weight} entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["items", "k"],
        },
    },
    {
        "name": "stratified_sample",
        "description": "Draw proportional or balanced stratified samples grouped by stratum_key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "stratum_key": {"type": "string"},
                "k": {"type": "integer"},
                "allocation": {"type": "string", "enum": ["proportional", "equal"]},
                "seed": {"type": "integer"},
            },
            "required": ["items", "stratum_key", "k"],
        },
    },
    {
        "name": "frequency_summary",
        "description": "Compute top frequencies, cardinality, and Shannon entropy for a sequence of items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "key": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "check_drift",
        "description": "Compare baseline vs sample numeric or categorical distributions using KS-lite and TVD.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array"},
                "sample": {"type": "array"},
                "mode": {"type": "string", "enum": ["auto", "numeric", "categorical"]},
                "threshold": {"type": "number"},
            },
            "required": ["baseline", "sample"],
        },
    },
]


def algorithm_r(items: list[Any], k: int, seed: int = 42) -> dict[str, Any]:
    """Uniform streaming Reservoir Sampling (Algorithm R)."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    if k < 1:
        raise ValueError("k must be a positive integer")
    rng = random.Random(int(seed))
    reservoir: list[Any] = []
    replacements = 0
    for idx, item in enumerate(items):
        if idx < k:
            reservoir.append(item)
        else:
            j = rng.randint(0, idx)
            if j < k:
                reservoir[j] = item
                replacements += 1
    return {
        "algorithm": "algorithm_r",
        "seed": int(seed),
        "input_count": len(items),
        "requested_k": k,
        "sample_count": len(reservoir),
        "sample_ratio": round(len(reservoir) / max(1, len(items)), 4) if items else 0.0,
        "replacements": replacements,
        "sample": reservoir,
    }


def weighted_ares(items: list[dict[str, Any]], k: int, seed: int = 42) -> dict[str, Any]:
    """Weighted streaming Reservoir Sampling (Efraimidis-Spirakis Algorithm A-Res)."""
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    if k < 1:
        raise ValueError("k must be a positive integer")
    rng = random.Random(int(seed))
    heap: list[tuple[float, int, Any, float]] = []
    total_weight = 0.0
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict) or "weight" not in raw:
            raise ValueError(f"Item {idx} must be an object containing 'weight'")
        w = float(raw["weight"])
        if w <= 0.0:
            raise ValueError(f"Item {idx} weight must be positive")
        total_weight += w
        u = max(1e-12, rng.random())
        key = u ** (1.0 / w)
        payload = raw.get("item", raw)
        if len(heap) < k:
            heapq.heappush(heap, (key, idx, payload, w))
        elif key > heap[0][0]:
            heapq.heapreplace(heap, (key, idx, payload, w))

    ordered = sorted(heap, key=lambda t: (-t[0], t[1]))
    sample_weight = sum(t[3] for t in ordered)
    return {
        "algorithm": "weighted_ares",
        "seed": int(seed),
        "input_count": len(items),
        "sample_count": len(ordered),
        "total_weight": round(total_weight, 4),
        "sample_weight": round(sample_weight, 4),
        "sample": [t[2] for t in ordered],
    }


def stratified_sample(
    items: list[dict[str, Any]],
    stratum_key: str,
    k: int,
    allocation: str = "proportional",
    seed: int = 42,
) -> dict[str, Any]:
    """Draw a proportional or equal stratified sample across a grouping attribute."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    if k < 1:
        raise ValueError("k must be a positive integer")
    if allocation not in ("proportional", "equal"):
        raise ValueError("allocation must be 'proportional' or 'equal'")

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"Item {idx} must be an object")
        label = str(raw.get(stratum_key, "__missing__"))
        groups[label].append(raw)

    total = len(items)
    eff_k = min(k, total)
    strata_names = sorted(groups.keys())
    quotas: dict[str, int] = {}

    if allocation == "equal":
        base = eff_k // len(strata_names)
        for name in strata_names:
            quotas[name] = min(len(groups[name]), base)
        rem = eff_k - sum(quotas.values())
        while rem > 0:
            progressed = False
            for name in strata_names:
                if rem > 0 and quotas[name] < len(groups[name]):
                    quotas[name] += 1
                    rem -= 1
                    progressed = True
            if not progressed:
                break
    else:
        floors: dict[str, int] = {}
        fracs: list[tuple[float, str]] = []
        for name in strata_names:
            exact = (len(groups[name]) / total) * eff_k
            fl = math.floor(exact)
            floors[name] = fl
            fracs.append((exact - fl, name))
        quotas = dict(floors)
        rem = eff_k - sum(quotas.values())
        fracs.sort(key=lambda t: (-t[0], t[1]))
        for _, name in fracs:
            if rem == 0:
                break
            if quotas[name] < len(groups[name]):
                quotas[name] += 1
                rem -= 1

    sampled: list[dict[str, Any]] = []
    breakdown: dict[str, dict[str, int]] = {}
    for s_idx, name in enumerate(strata_names):
        q = quotas[name]
        sub = algorithm_r(groups[name], q, seed=seed + s_idx * 97)["sample"] if q > 0 else []
        sampled.extend(sub)
        breakdown[name] = {"population": len(groups[name]), "sampled": len(sub)}

    return {
        "allocation": allocation,
        "stratum_key": stratum_key,
        "input_count": total,
        "sample_count": len(sampled),
        "strata": breakdown,
        "sample": sampled,
    }


def frequency_summary(items: list[Any], key: str | None = None, top_k: int = 10) -> dict[str, Any]:
    """Compute cardinality, top frequencies, and Shannon entropy."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    vals = [
        str(x.get(key)) if (key and isinstance(x, dict)) else str(x)
        for x in items
    ]
    counts = Counter(vals)
    total = len(vals)
    entropy = -sum((c / total) * math.log2(c / total) for c in counts.values())
    max_ent = math.log2(len(counts)) if len(counts) > 1 else 1.0
    return {
        "total_items": total,
        "unique_values": len(counts),
        "entropy_bits": round(entropy, 4),
        "normalized_entropy": round(entropy / max_ent, 4) if len(counts) > 1 else 0.0,
        "top_values": [
            {"value": v, "count": c, "share": round(c / total, 4)}
            for v, c in counts.most_common(max(1, int(top_k)))
        ],
    }


def _ks_stat(xs: list[float], ys: list[float]) -> float:
    """Two-sample Kolmogorov-Smirnov supremum CDF difference."""
    sx = sorted(xs)
    sy = sorted(ys)
    nx, ny = len(sx), len(sy)
    ix = iy = 0
    max_d = 0.0
    while ix < nx and iy < ny:
        if sx[ix] <= sy[iy]:
            ix += 1
        else:
            iy += 1
        d = abs((ix / nx) - (iy / ny))
        if d > max_d:
            max_d = d
    return max_d


def check_drift(
    baseline: list[Any],
    sample: list[Any],
    mode: str = "auto",
    threshold: float = 0.2,
) -> dict[str, Any]:
    """Compare baseline vs sample distributions via KS-lite or TVD."""
    if not isinstance(baseline, list) or not baseline or not isinstance(sample, list) or not sample:
        raise ValueError("baseline and sample must be non-empty lists")
    if mode not in ("auto", "numeric", "categorical"):
        raise ValueError("mode must be 'auto', 'numeric', or 'categorical'")

    use_num = mode == "numeric"
    if mode == "auto":
        use_num = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in baseline + sample)

    if use_num:
        bx = [float(x) for x in baseline]
        sy = [float(y) for y in sample]
        stat = _ks_stat(bx, sy)
        b_mean = sum(bx) / len(bx)
        s_mean = sum(sy) / len(sy)
        return {
            "mode": "numeric",
            "metric": "ks_stat",
            "statistic": round(stat, 4),
            "threshold": threshold,
            "drift_detected": stat > threshold,
            "baseline_mean": round(b_mean, 4),
            "sample_mean": round(s_mean, 4),
            "mean_delta": round(s_mean - b_mean, 4),
        }

    bc = Counter(str(x) for x in baseline)
    sc = Counter(str(y) for y in sample)
    nb, ns = len(baseline), len(sample)
    cats = sorted(set(bc).union(sc))
    tvd = 0.5 * sum(abs((bc.get(c, 0) / nb) - (sc.get(c, 0) / ns)) for c in cats)
    return {
        "mode": "categorical",
        "metric": "tvd",
        "statistic": round(tvd, 4),
        "threshold": threshold,
        "drift_detected": tvd > threshold,
        "category_count": len(cats),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "algorithm_r":
            result = algorithm_r(args["items"], int(args["k"]), seed=int(args.get("seed", 42)))
        elif tool_name == "weighted_ares":
            result = weighted_ares(args["items"], int(args["k"]), seed=int(args.get("seed", 42)))
        elif tool_name == "stratified_sample":
            result = stratified_sample(
                args["items"],
                args["stratum_key"],
                int(args["k"]),
                allocation=str(args.get("allocation", "proportional")),
                seed=int(args.get("seed", 42)),
            )
        elif tool_name == "frequency_summary":
            result = frequency_summary(args["items"], key=args.get("key"), top_k=int(args.get("top_k", 10)))
        elif tool_name == "check_drift":
            result = check_drift(
                args["baseline"],
                args["sample"],
                mode=str(args.get("mode", "auto")),
                threshold=float(args.get("threshold", 0.2)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Streaming reservoir and stratified sampler")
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
