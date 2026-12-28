"""Pure-Python combinatorial DP solver for knapsack, subset-sum, and coin-change."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from typing import Any, Sequence

PLUGIN_ID = "superai-knapsack-dp-solver"
MAX_CAPACITY = 200_000

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_knapsack_01",
        "description": "Solve exact 0/1 knapsack DP with chosen-item reconstruction.",
        "input_schema": {
            "type": "object",
            "properties": {
                "capacity": {"type": "integer", "minimum": 0},
                "items": {
                    "type": "array",
                    "description": "Objects with name (optional), weight (int>=0), value (number).",
                },
            },
            "required": ["capacity", "items"],
        },
    },
    {
        "name": "solve_knapsack_bounded",
        "description": "Solve bounded (per-item count) or unbounded knapsack DP.",
        "input_schema": {
            "type": "object",
            "properties": {
                "capacity": {"type": "integer", "minimum": 0},
                "items": {
                    "type": "array",
                    "description": "Objects with name, weight (int>0), value, count (for bounded).",
                },
                "mode": {"type": "string", "enum": ["bounded", "unbounded"], "default": "bounded"},
            },
            "required": ["capacity", "items"],
        },
    },
    {
        "name": "solve_subset_sum",
        "description": "Solve exact subset-sum or return closest reachable sum <= target.",
        "input_schema": {
            "type": "object",
            "properties": {
                "numbers": {"type": "array", "description": "Non-negative integers."},
                "target": {"type": "integer", "minimum": 0},
            },
            "required": ["numbers", "target"],
        },
    },
    {
        "name": "solve_coin_change",
        "description": "Find minimum coins, reconstruction, and optional combination count.",
        "input_schema": {
            "type": "object",
            "properties": {
                "coins": {"type": "array", "description": "Positive integer coin denominations."},
                "amount": {"type": "integer", "minimum": 0},
                "count_ways": {"type": "boolean", "default": True},
            },
            "required": ["coins", "amount"],
        },
    },
    {
        "name": "solve_fractional_knapsack",
        "description": "Solve greedy fractional knapsack with optional 0/1 integrality gap.",
        "input_schema": {
            "type": "object",
            "properties": {
                "capacity": {"type": "number", "minimum": 0},
                "items": {"type": "array"},
                "compare_01": {"type": "boolean", "default": False},
            },
            "required": ["capacity", "items"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _require_nonneg_int(val: Any, label: str, max_val: int = MAX_CAPACITY) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        raise ValueError(f"{label} must be a non-negative integer")
    if val > max_val:
        raise ValueError(f"{label} exceeds max supported limit ({max_val})")
    return val


def _require_pos_num(val: Any, label: str, allow_zero: bool = True) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} must be numeric")
    fv = float(val)
    if not math.isfinite(fv) or (fv < 0 if allow_zero else fv <= 0):
        op = ">=" if allow_zero else ">"
        raise ValueError(f"{label} must be finite and {op} 0")
    return fv


def _parse_int_items(
    raw_items: Any, *, require_pos_weight: bool = False, require_count: bool = False
) -> list[dict[str, Any]]:
    if not isinstance(raw_items, list):
        raise ValueError("items must be a list of objects")
    parsed: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise ValueError(f"items[{idx}] must be an object")
        w = item.get("weight")
        if isinstance(w, bool) or not isinstance(w, int) or (w <= 0 if require_pos_weight else w < 0):
            raise ValueError(f"items[{idx}].weight must be a {'positive' if require_pos_weight else 'non-negative'} integer")
        v = _require_pos_num(item.get("value"), f"items[{idx}].value", allow_zero=True)
        name = str(item.get("name", f"item_{idx}"))
        entry: dict[str, Any] = {"index": idx, "name": name, "weight": w, "value": v}
        if require_count:
            cnt = item.get("count", 1)
            if isinstance(cnt, bool) or not isinstance(cnt, int) or cnt < 0:
                raise ValueError(f"items[{idx}].count must be a non-negative integer")
            entry["count"] = cnt
        parsed.append(entry)
    return parsed


def _dp_01(capacity: int, items: Sequence[dict[str, Any]]) -> tuple[float, list[dict[str, Any]]]:
    n = len(items)
    dp = [0.0] * (capacity + 1)
    # Track chosen decisions in compact bitmask rows? Use list of bytearray for clarity & exactness.
    take: list[bytearray] = [bytearray(capacity + 1) for _ in range(n)]
    for i, item in enumerate(items):
        w = item["weight"]
        v = item["value"]
        row = take[i]
        if w > capacity:
            continue
        for cap in range(capacity, w - 1, -1):
            cand = dp[cap - w] + v
            if cand > dp[cap] + 1e-12:
                dp[cap] = cand
                row[cap] = 1
    chosen: list[dict[str, Any]] = []
    rem = capacity
    for i in range(n - 1, -1, -1):
        if take[i][rem]:
            chosen.append(items[i])
            rem -= items[i]["weight"]
    chosen.reverse()
    return (dp[capacity], chosen)


def _tool_knapsack_01(args: dict[str, Any]) -> dict[str, Any]:
    capacity = _require_nonneg_int(args.get("capacity"), "capacity")
    items = _parse_int_items(args.get("items"))
    best_value, chosen = _dp_01(capacity, items)
    total_weight = sum(it["weight"] for it in chosen)
    utilization = (total_weight / capacity) if capacity > 0 else 0.0
    return {
        "capacity": capacity,
        "item_count": len(items),
        "max_value": round(best_value, 9),
        "total_weight": total_weight,
        "unused_capacity": capacity - total_weight,
        "utilization": round(utilization, 6),
        "chosen_count": len(chosen),
        "chosen_items": [
            {"index": it["index"], "name": it["name"], "weight": it["weight"], "value": it["value"]}
            for it in chosen
        ],
    }


def _tool_knapsack_bounded(args: dict[str, Any]) -> dict[str, Any]:
    capacity = _require_nonneg_int(args.get("capacity"), "capacity")
    mode = str(args.get("mode", "bounded"))
    if mode not in {"bounded", "unbounded"}:
        raise ValueError("mode must be 'bounded' or 'unbounded'")
    items = _parse_int_items(args.get("items"), require_pos_weight=True, require_count=(mode == "bounded"))

    if mode == "unbounded":
        dp = [0.0] * (capacity + 1)
        choice = [-1] * (capacity + 1)
        for cap in range(1, capacity + 1):
            for idx, item in enumerate(items):
                w = item["weight"]
                if w <= cap:
                    cand = dp[cap - w] + item["value"]
                    if cand > dp[cap] + 1e-12:
                        dp[cap] = cand
                        choice[cap] = idx
        counts: Counter[int] = Counter()
        rem = capacity
        while rem > 0 and choice[rem] != -1:
            idx = choice[rem]
            counts[idx] += 1
            rem -= items[idx]["weight"]
        chosen_summary = [
            {
                "index": items[idx]["index"],
                "name": items[idx]["name"],
                "weight": items[idx]["weight"],
                "value": items[idx]["value"],
                "quantity": qty,
            }
            for idx, qty in sorted(counts.items())
        ]
        total_weight = sum(x["weight"] * x["quantity"] for x in chosen_summary)
        return {
            "mode": mode,
            "capacity": capacity,
            "max_value": round(dp[capacity], 9),
            "total_weight": total_weight,
            "unused_capacity": capacity - total_weight,
            "chosen_items": chosen_summary,
        }

    # Bounded via binary splitting into bundled 0/1 items
    bundles: list[dict[str, Any]] = []
    for item in items:
        rem_cnt = item["count"]
        k = 1
        while rem_cnt > 0:
            take = min(k, rem_cnt)
            bundles.append(
                {
                    "index": item["index"],
                    "name": item["name"],
                    "weight": item["weight"] * take,
                    "value": item["value"] * take,
                    "qty": take,
                    "unit_weight": item["weight"],
                    "unit_value": item["value"],
                }
            )
            rem_cnt -= take
            k *= 2

    best_value, chosen_bundles = _dp_01(capacity, bundles)
    qty_by_idx: Counter[int] = Counter()
    for b in chosen_bundles:
        qty_by_idx[b["index"]] += b["qty"]
    chosen_summary = [
        {
            "index": items[idx]["index"],
            "name": items[idx]["name"],
            "weight": items[idx]["weight"],
            "value": items[idx]["value"],
            "quantity": qty,
        }
        for idx, qty in sorted(qty_by_idx.items())
    ]
    total_weight = sum(x["weight"] * x["quantity"] for x in chosen_summary)
    return {
        "mode": mode,
        "capacity": capacity,
        "bundle_count": len(bundles),
        "max_value": round(best_value, 9),
        "total_weight": total_weight,
        "unused_capacity": capacity - total_weight,
        "chosen_items": chosen_summary,
    }


def _tool_subset_sum(args: dict[str, Any]) -> dict[str, Any]:
    raw_nums = args.get("numbers")
    target = _require_nonneg_int(args.get("target"), "target")
    if not isinstance(raw_nums, list):
        raise ValueError("numbers must be a list of non-negative integers")
    nums = [_require_nonneg_int(x, f"numbers[{i}]", max_val=MAX_CAPACITY * 10) for i, x in enumerate(raw_nums)]

    # parent[s] stores index of number used to first reach sum s (-1 unreachable, -2 base 0)
    parent = [-1] * (target + 1)
    parent[0] = -2
    for idx, val in enumerate(nums):
        if val > target:
            continue
        for s in range(target, val - 1, -1):
            if parent[s] == -1 and parent[s - val] != -1:
                parent[s] = idx

    best_sum = target
    while best_sum >= 0 and parent[best_sum] == -1:
        best_sum -= 1

    subset_indices: list[int] = []
    cur = best_sum
    while cur > 0:
        idx = parent[cur]
        subset_indices.append(idx)
        cur -= nums[idx]
    subset_indices.reverse()
    subset_values = [nums[i] for i in subset_indices]
    return {
        "target": target,
        "exact_match": best_sum == target,
        "closest_sum": best_sum,
        "gap": target - best_sum,
        "subset_indices": subset_indices,
        "subset_values": subset_values,
    }


def _tool_coin_change(args: dict[str, Any]) -> dict[str, Any]:
    raw_coins = args.get("coins")
    amount = _require_nonneg_int(args.get("amount"), "amount")
    count_ways = bool(args.get("count_ways", True))
    if not isinstance(raw_coins, list) or not raw_coins:
        raise ValueError("coins must be a non-empty list of positive integers")
    coins_set: set[int] = set()
    for idx, c in enumerate(raw_coins):
        if isinstance(c, bool) or not isinstance(c, int) or c <= 0:
            raise ValueError(f"coins[{idx}] must be a positive integer")
        coins_set.add(c)
    coins = sorted(coins_set)

    inf = amount + 1
    dp = [inf] * (amount + 1)
    dp[0] = 0
    prev_coin = [-1] * (amount + 1)
    for coin in coins:
        for s in range(coin, amount + 1):
            if dp[s - coin] + 1 < dp[s]:
                dp[s] = dp[s - coin] + 1
                prev_coin[s] = coin

    reachable = dp[amount] < inf
    breakdown: dict[str, int] = {}
    if reachable:
        counts: Counter[int] = Counter()
        cur = amount
        while cur > 0:
            c = prev_coin[cur]
            counts[c] += 1
            cur -= c
        breakdown = {str(c): q for c, q in sorted(counts.items())}

    ways: int | None = None
    if count_ways:
        ways_dp = [0] * (amount + 1)
        ways_dp[0] = 1
        for coin in coins:
            for s in range(coin, amount + 1):
                ways_dp[s] += ways_dp[s - coin]
        ways = ways_dp[amount]

    return {
        "amount": amount,
        "coins": coins,
        "reachable": reachable,
        "min_coins": dp[amount] if reachable else None,
        "coin_counts": breakdown,
        "total_combinations": ways,
    }


def _tool_fractional_knapsack(args: dict[str, Any]) -> dict[str, Any]:
    capacity = _require_pos_num(args.get("capacity"), "capacity", allow_zero=True)
    compare_01 = bool(args.get("compare_01", False))
    raw_items = args.get("items")
    if not isinstance(raw_items, list):
        raise ValueError("items must be a list of objects")
    items: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise ValueError(f"items[{idx}] must be an object")
        w = _require_pos_num(item.get("weight"), f"items[{idx}].weight", allow_zero=False)
        v = _require_pos_num(item.get("value"), f"items[{idx}].value", allow_zero=True)
        name = str(item.get("name", f"item_{idx}"))
        items.append({"index": idx, "name": name, "weight": w, "value": v, "ratio": v / w})

    ranked = sorted(items, key=lambda x: (-x["ratio"], x["index"]))
    remaining = capacity
    total_value = 0.0
    total_weight = 0.0
    allocations: list[dict[str, Any]] = []
    for item in ranked:
        if remaining <= 1e-12:
            break
        take_w = min(item["weight"], remaining)
        frac = take_w / item["weight"]
        val_gain = item["value"] * frac
        total_value += val_gain
        total_weight += take_w
        remaining -= take_w
        allocations.append(
            {
                "index": item["index"],
                "name": item["name"],
                "fraction": round(frac, 9),
                "taken_weight": round(take_w, 9),
                "value_contribution": round(val_gain, 9),
                "ratio": round(item["ratio"], 9),
            }
        )

    result: dict[str, Any] = {
        "capacity": round(capacity, 9),
        "max_value": round(total_value, 9),
        "total_weight": round(total_weight, 9),
        "allocations": allocations,
    }
    if compare_01 and all(float(it["weight"]).is_integer() for it in items) and float(capacity).is_integer():
        int_cap = int(capacity)
        int_items = [
            {"index": it["index"], "name": it["name"], "weight": int(it["weight"]), "value": it["value"]}
            for it in items
        ]
        val_01, _ = _dp_01(int_cap, int_items)
        result["knapsack_01_value"] = round(val_01, 9)
        result["integrality_gap"] = round(total_value - val_01, 9)
    return result


_DISPATCH = {
    "solve_knapsack_01": _tool_knapsack_01,
    "solve_knapsack_bounded": _tool_knapsack_bounded,
    "solve_subset_sum": _tool_subset_sum,
    "solve_coin_change": _tool_coin_change,
    "solve_fractional_knapsack": _tool_fractional_knapsack,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="knapsack_dp_solver")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
