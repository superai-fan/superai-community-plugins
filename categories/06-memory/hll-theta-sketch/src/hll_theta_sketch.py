"""Pure-Python Theta Sketch cardinality engine with set algebra and CI bounds."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-hll-theta-sketch"

_DENOM = float(1 << 64)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_sketch",
        "description": "Build a Theta Sketch transitioning from exact mode to sampling mode at k entries.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "k": {"type": "integer", "default": 64},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items"],
        },
    },
    {
        "name": "set_operation",
        "description": "Execute union, intersection, or a_not_b purely at the Theta Sketch level.",
        "parameters": {
            "type": "object",
            "properties": {
                "items_left": {"type": "array"},
                "items_right": {"type": "array"},
                "op": {"type": "string", "default": "union"},
                "k": {"type": "integer", "default": 64},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items_left", "items_right"],
        },
    },
    {
        "name": "estimate_jaccard",
        "description": "Estimate Jaccard similarity |A n B| / |A u B| using two Theta Sketches.",
        "parameters": {
            "type": "object",
            "properties": {
                "items_left": {"type": "array"},
                "items_right": {"type": "array"},
                "k": {"type": "integer", "default": 128},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items_left", "items_right"],
        },
    },
    {
        "name": "error_curve",
        "description": "Sweep nominal sketch size k and report empirical vs theoretical RSE.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "k_values": {"type": "array", "default": [16, 32, 64, 128, 256]},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items"],
        },
    },
    {
        "name": "compare_vs_exact",
        "description": "Compare Theta Sketch memory footprint and relative error against exact sets.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "k": {"type": "integer", "default": 64},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items"],
        },
    },
]


def _hash_u64(item: str, seed: int) -> int:
    digest = hashlib.sha256(f"{seed}:{item}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


class _ThetaSketch:
    """KMV-based Theta Sketch supporting exact-to-sampling mode and set algebra."""

    def __init__(self, k: int = 64, seed: int = 42, theta: int | None = None, hashes: set[int] | None = None) -> None:
        if k < 4:
            raise ValueError("k must be >= 4")
        self.k = k
        self.seed = seed
        self.max_hash = 1 << 64
        self.theta = self.max_hash if theta is None else theta
        self.entries: set[int] = set(hashes) if hashes else set()

    def update(self, item: str) -> None:
        h = _hash_u64(item, self.seed)
        if h >= self.theta or h in self.entries:
            return
        self.entries.add(h)
        if len(self.entries) > self.k:
            kth = max(self.entries)
            self.entries.remove(kth)
            self.theta = kth

    @property
    def is_exact(self) -> bool:
        return self.theta == self.max_hash

    @property
    def theta_float(self) -> float:
        return self.theta / _DENOM

    def estimate(self) -> float:
        if self.is_exact:
            return float(len(self.entries))
        return len(self.entries) / max(1e-12, self.theta_float)

    def bounds_95(self) -> tuple[float, float]:
        est = self.estimate()
        if self.is_exact or len(self.entries) == 0:
            return est, est
        rse = 1.0 / math.sqrt(max(1, len(self.entries)))
        margin = 1.96 * rse * est
        return max(float(len(self.entries)), est - margin), est + margin

    def summary(self) -> dict[str, Any]:
        est = self.estimate()
        lo, hi = self.bounds_95()
        return {
            "k": self.k,
            "mode": "exact" if self.is_exact else "sampling",
            "retained_hashes": len(self.entries),
            "theta": round(self.theta_float, 8),
            "estimate": round(est, 2),
            "ci95_lower": round(lo, 2),
            "ci95_upper": round(hi, 2),
            "memory_bytes": len(self.entries) * 8 + 16,
        }

    @classmethod
    def combine(cls, left: _ThetaSketch, right: _ThetaSketch, op: str) -> _ThetaSketch:
        if left.seed != right.seed:
            raise ValueError("sketches must share the same hash seed")
        new_theta = min(left.theta, right.theta)
        l_sub = {h for h in left.entries if h < new_theta}
        r_sub = {h for h in right.entries if h < new_theta}
        if op == "union":
            res_set = l_sub | r_sub
            # Cap union to k for bounded memory if sampling triggered.
            if len(res_set) > max(left.k, right.k):
                ordered = sorted(res_set)
                k_cap = max(left.k, right.k)
                new_theta = ordered[k_cap]
                res_set = set(ordered[:k_cap])
        elif op == "intersection":
            res_set = l_sub & r_sub
        elif op == "a_not_b":
            res_set = l_sub - r_sub
        else:
            raise ValueError("op must be 'union', 'intersection', or 'a_not_b'")
        return cls(k=max(left.k, right.k), seed=left.seed, theta=new_theta, hashes=res_set)


def _build_from_items(items: Any, k: int, seed: int) -> tuple[_ThetaSketch, set[str]]:
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    sk = _ThetaSketch(k=k, seed=seed)
    exact: set[str] = set()
    for it in items:
        s = str(it)
        exact.add(s)
        sk.update(s)
    return sk, exact


def _tool_build_sketch(args: dict[str, Any]) -> dict[str, Any]:
    sk, exact = _build_from_items(args.get("items"), int(args.get("k", 64)), int(args.get("seed", 42)))
    est = sk.estimate()
    rel_err = abs(est - len(exact)) / float(max(1, len(exact))) if exact else 0.0
    return {
        **sk.summary(),
        "exact_cardinality": len(exact),
        "relative_error": round(rel_err, 4),
    }


def _tool_set_operation(args: dict[str, Any]) -> dict[str, Any]:
    k = int(args.get("k", 64))
    seed = int(args.get("seed", 42))
    op = str(args.get("op", "union")).lower()
    sk_l, ex_l = _build_from_items(args.get("items_left"), k, seed)
    sk_r, ex_r = _build_from_items(args.get("items_right"), k, seed)
    combined = _ThetaSketch.combine(sk_l, sk_r, op)
    if op == "union":
        exact_n = len(ex_l | ex_r)
    elif op == "intersection":
        exact_n = len(ex_l & ex_r)
    else:
        exact_n = len(ex_l - ex_r)
    est = combined.estimate()
    rel_err = abs(est - exact_n) / float(max(1, exact_n)) if exact_n else 0.0
    return {
        "op": op,
        **combined.summary(),
        "exact_cardinality": exact_n,
        "relative_error": round(rel_err, 4),
    }


def _tool_estimate_jaccard(args: dict[str, Any]) -> dict[str, Any]:
    k = int(args.get("k", 128))
    seed = int(args.get("seed", 42))
    sk_l, ex_l = _build_from_items(args.get("items_left"), k, seed)
    sk_r, ex_r = _build_from_items(args.get("items_right"), k, seed)
    theta = min(sk_l.theta, sk_r.theta)
    l_sub = {h for h in sk_l.entries if h < theta}
    r_sub = {h for h in sk_r.entries if h < theta}
    union_sub = l_sub | r_sub
    inter_sub = l_sub & r_sub
    est_j = len(inter_sub) / float(len(union_sub)) if union_sub else 0.0
    exact_u = len(ex_l | ex_r)
    exact_j = len(ex_l & ex_r) / float(exact_u) if exact_u else 0.0
    return {
        "k": k,
        "estimated_jaccard": round(est_j, 4),
        "exact_jaccard": round(exact_j, 4),
        "abs_error": round(abs(est_j - exact_j), 4),
        "sample_union_size": len(union_sub),
    }


def _tool_error_curve(args: dict[str, Any]) -> dict[str, Any]:
    raw_items = args.get("items")
    k_vals = [int(k) for k in args.get("k_values", [16, 32, 64, 128, 256])]
    seed = int(args.get("seed", 42))
    rows = []
    for k in k_vals:
        sk, exact = _build_from_items(raw_items, k, seed)
        est = sk.estimate()
        emp_err = abs(est - len(exact)) / float(max(1, len(exact))) if exact else 0.0
        rows.append({
            "k": k,
            "mode": "exact" if sk.is_exact else "sampling",
            "estimate": round(est, 2),
            "empirical_rel_error": round(emp_err, 4),
            "theoretical_rse": round(1.0 / math.sqrt(k), 4),
        })
    return {"exact_cardinality": len({str(x) for x in raw_items}), "curve": rows}


def _tool_compare_vs_exact(args: dict[str, Any]) -> dict[str, Any]:
    sk, exact = _build_from_items(args.get("items"), int(args.get("k", 64)), int(args.get("seed", 42)))
    sk_bytes = sk.summary()["memory_bytes"]
    exact_bytes = max(64, len(exact) * 60 + sum(len(s.encode("utf-8")) for s in exact))
    est = sk.estimate()
    return {
        "exact_cardinality": len(exact),
        "sketch_estimate": round(est, 2),
        "relative_error": round(abs(est - len(exact)) / float(max(1, len(exact))), 4) if exact else 0.0,
        "sketch_bytes": sk_bytes,
        "exact_set_bytes_est": exact_bytes,
        "memory_savings_ratio": round(1.0 - sk_bytes / float(max(1, exact_bytes)), 4),
    }


_HANDLERS = {
    "build_sketch": _tool_build_sketch,
    "set_operation": _tool_set_operation,
    "estimate_jaccard": _tool_estimate_jaccard,
    "error_curve": _tool_error_curve,
    "compare_vs_exact": _tool_compare_vs_exact,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Theta Sketch Cardinality Engine CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
