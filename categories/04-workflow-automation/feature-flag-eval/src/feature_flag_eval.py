"""Pure-stdlib deterministic feature-flag and progressive-rollout evaluator."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-feature-flag-eval"

_VALID_OPS = ("eq", "neq", "in", "gt", "gte", "lt", "lte", "regex", "exists")
_MISSING = object()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_flag",
        "description": "Deterministically evaluate one feature flag for a user context.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flags": {"type": "object"},
                "flag_key": {"type": "string"},
                "context": {"type": "object"},
            },
            "required": ["flags", "flag_key", "context"],
        },
    },
    {
        "name": "evaluate_batch",
        "description": "Evaluate flags across multiple user contexts and summarize hit rates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flags": {"type": "object"},
                "contexts": {"type": "array", "items": {"type": "object"}},
                "flag_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["flags", "contexts"],
        },
    },
    {
        "name": "check_bucketing_distribution",
        "description": "Sample synthetic users to verify SHA-256 rollout uniformity vs target percentage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flag_key": {"type": "string"},
                "rollout_pct": {"type": "number", "minimum": 0, "maximum": 100},
                "sample_size": {"type": "integer", "minimum": 10, "maximum": 50000},
                "salt": {"type": "string"},
            },
            "required": ["flag_key", "rollout_pct"],
        },
    },
    {
        "name": "audit_rollout_safety",
        "description": "Audit a flag catalog for cycles, mutex over-allocation, and blast-radius risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flags": {"type": "object"},
            },
            "required": ["flags"],
        },
    },
    {
        "name": "diff_flag_configs",
        "description": "Compare baseline vs candidate flag catalogs for rollout deltas and risk shifts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _bucket_score(seed_text: str) -> float:
    """Return a deterministic percentage bucket in [0.0, 100.0)."""
    digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
    val = int.from_bytes(digest[:8], "big")
    return (val % 10000) / 100.0


def _match_rule(conditions: dict[str, Any], context: dict[str, Any]) -> bool:
    for field, cond in conditions.items():
        actual = context.get(field, _MISSING)
        if isinstance(cond, dict):
            if len(cond) != 1:
                raise ValueError(f"condition for '{field}' must specify one operator")
            op, expected = next(iter(cond.items()))
            op = str(op).strip().lower()
        else:
            op, expected = "eq", cond
        if op not in _VALID_OPS:
            raise ValueError(f"unsupported targeting operator: {op}")
        if op == "exists":
            present = actual is not _MISSING and actual is not None
            if present != bool(expected):
                return False
            continue
        if actual is _MISSING:
            return False
        if op == "eq" and actual != expected:
            return False
        elif op == "neq" and actual == expected:
            return False
        elif op == "in" and (not isinstance(expected, list) or actual not in expected):
            return False
        elif op in ("gt", "gte", "lt", "lte"):
            if isinstance(actual, bool) or isinstance(expected, bool):
                return False
            lhs, rhs = float(actual), float(expected)
            if (op == "gt" and not lhs > rhs) or (op == "gte" and not lhs >= rhs) or (op == "lt" and not lhs < rhs) or (op == "lte" and not lhs <= rhs):
                return False
        elif op == "regex":
            if actual is None or re.search(str(expected), str(actual)) is None:
                return False
    return True


def _pick_variant(variants: list[dict[str, Any]] | None, seed_text: str) -> Any:
    if not variants:
        return True
    total_w = sum(max(0.0, float(v.get("weight", 0.0))) for v in variants)
    if total_w <= 0:
        return variants[0].get("name", True)
    bucket = _bucket_score(f"{seed_text}:variant") / 100.0 * total_w
    acc = 0.0
    for v in variants:
        acc += max(0.0, float(v.get("weight", 0.0)))
        if bucket <= acc:
            return v.get("name", True)
    return variants[-1].get("name", True)


def _resolve_flag(
    flags: dict[str, Any],
    flag_key: str,
    context: dict[str, Any],
    stack: set[str],
) -> dict[str, Any]:
    if flag_key not in flags:
        raise ValueError(f"unknown flag: '{flag_key}'")
    if flag_key in stack:
        raise ValueError(f"cyclic prerequisite dependency detected at flag '{flag_key}'")
    flag = flags[flag_key]
    if not isinstance(flag, dict):
        raise ValueError(f"flag '{flag_key}' must be an object")

    default_val = flag.get("default", False)
    user_id = str(context.get("user_id", "anonymous"))
    salt = str(flag.get("salt", flag_key))

    if flag.get("kill_switch", False) or not flag.get("enabled", True):
        return {
            "flag_key": flag_key,
            "enabled": False,
            "served": default_val,
            "bucket": None,
            "reason": "kill_switch_or_disabled",
        }

    requires = flag.get("requires", [])
    if isinstance(requires, list):
        next_stack = stack | {flag_key}
        for req_key in requires:
            parent_res = _resolve_flag(flags, str(req_key), context, next_stack)
            if not parent_res["enabled"]:
                return {
                    "flag_key": flag_key,
                    "enabled": False,
                    "served": default_val,
                    "bucket": None,
                    "reason": f"prerequisite_off:{req_key}",
                }

    # Check mutually exclusive experiment group window if configured.
    mutex = flag.get("mutex_group")
    if isinstance(mutex, dict) and "name" in mutex:
        group_name = str(mutex["name"])
        lo = float(mutex.get("start_pct", 0.0))
        hi = float(mutex.get("end_pct", 100.0))
        g_bucket = _bucket_score(f"mutex:{group_name}:{user_id}")
        if not (lo <= g_bucket < hi):
            return {
                "flag_key": flag_key,
                "enabled": False,
                "served": default_val,
                "bucket": round(g_bucket, 2),
                "reason": f"outside_mutex_group:{group_name}",
            }

    # Targeting rules take priority in declared order.
    for idx, rule in enumerate(flag.get("rules", [])):
        if not isinstance(rule, dict):
            continue
        conds = rule.get("when", {})
        if isinstance(conds, dict) and _match_rule(conds, context):
            r_pct = float(rule.get("rollout_pct", 100.0))
            r_bucket = _bucket_score(f"{salt}:rule:{idx}:{user_id}")
            if r_bucket < r_pct:
                served = rule.get("serve", _pick_variant(flag.get("variants"), f"{salt}:{user_id}"))
                return {
                    "flag_key": flag_key,
                    "enabled": True,
                    "served": served,
                    "bucket": round(r_bucket, 2),
                    "reason": f"matched_rule:{rule.get('id', idx)}",
                }
            return {
                "flag_key": flag_key,
                "enabled": False,
                "served": default_val,
                "bucket": round(r_bucket, 2),
                "reason": f"rule_rollout_holdout:{rule.get('id', idx)}",
            }

    rollout_pct = float(flag.get("rollout_pct", 100.0))
    bucket = _bucket_score(f"{salt}:{user_id}")
    if bucket < rollout_pct:
        served = _pick_variant(flag.get("variants"), f"{salt}:{user_id}")
        return {
            "flag_key": flag_key,
            "enabled": True,
            "served": served,
            "bucket": round(bucket, 2),
            "reason": "rollout_included",
        }
    return {
        "flag_key": flag_key,
        "enabled": False,
        "served": default_val,
        "bucket": round(bucket, 2),
        "reason": "rollout_excluded",
    }


def evaluate_flag(flags: dict[str, Any], flag_key: str, context: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a single feature flag for a user context."""
    if not isinstance(flags, dict) or not isinstance(context, dict):
        raise ValueError("flags and context must be objects")
    return _resolve_flag(flags, flag_key, context, set())


def evaluate_batch(
    flags: dict[str, Any],
    contexts: list[dict[str, Any]],
    flag_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate multiple flags across a batch of user contexts."""
    if not isinstance(flags, dict) or not isinstance(contexts, list):
        raise ValueError("flags must be an object and contexts must be a list")
    keys = list(flag_keys) if flag_keys is not None else sorted(flags.keys())
    summary: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []

    for fk in keys:
        enabled_n = 0
        variants: dict[str, int] = {}
        for ctx in contexts:
            res = _resolve_flag(flags, fk, ctx, set())
            rows.append({"user_id": ctx.get("user_id", "anonymous"), **res})
            if res["enabled"]:
                enabled_n += 1
            v_key = json.dumps(res["served"], ensure_ascii=False)
            variants[v_key] = variants.get(v_key, 0) + 1
        total = len(contexts)
        summary[fk] = {
            "total": total,
            "enabled_count": enabled_n,
            "enabled_rate": round(enabled_n / total, 4) if total else 0.0,
            "variant_counts": variants,
        }
    return {"flag_count": len(keys), "context_count": len(contexts), "summary": summary, "results": rows}


def check_bucketing_distribution(
    flag_key: str,
    rollout_pct: float,
    sample_size: int = 1000,
    salt: str | None = None,
) -> dict[str, Any]:
    """Measure SHA-256 rollout uniformity against a target percentage."""
    if not (0.0 <= rollout_pct <= 100.0):
        raise ValueError("rollout_pct must be between 0 and 100")
    if not isinstance(sample_size, int) or isinstance(sample_size, bool) or not (10 <= sample_size <= 50000):
        raise ValueError("sample_size must be an integer between 10 and 50000")
    eff_salt = salt if salt is not None else flag_key
    hits = 0
    for i in range(sample_size):
        if _bucket_score(f"{eff_salt}:user_{i}") < rollout_pct:
            hits += 1
    actual_pct = (hits / sample_size) * 100.0
    delta_pct = actual_pct - rollout_pct
    balanced = abs(delta_pct) <= max(3.0, 200.0 / (sample_size ** 0.5))
    return {
        "flag_key": flag_key,
        "target_pct": round(float(rollout_pct), 2),
        "actual_pct": round(actual_pct, 2),
        "delta_pct": round(delta_pct, 2),
        "sample_size": sample_size,
        "hits": hits,
        "balanced": balanced,
    }


def _detect_flag_cycle(flags: dict[str, Any]) -> list[str]:
    visiting: set[str] = set()
    visited: set[str] = set()
    cycled: list[str] = []

    def dfs(node: str) -> None:
        if node in visited:
            return
        if node in visiting:
            cycled.append(node)
            return
        visiting.add(node)
        cfg = flags.get(node, {})
        for dep in cfg.get("requires", []) if isinstance(cfg, dict) else []:
            if dep in flags:
                dfs(str(dep))
        visiting.remove(node)
        visited.add(node)

    for k in sorted(flags.keys()):
        dfs(k)
    return sorted(set(cycled))


def audit_rollout_safety(flags: dict[str, Any]) -> dict[str, Any]:
    """Audit a flag catalog for dependency cycles, mutex overlaps, and rollout risks."""
    if not isinstance(flags, dict):
        raise ValueError("flags must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, flag_key: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "flag": flag_key, "code": code, "message": message})

    cycled = _detect_flag_cycle(flags)
    for fk in cycled:
        add("high", fk, "cyclic_prerequisite", f"Flag '{fk}' participates in a prerequisite cycle.")

    mutex_ranges: dict[str, list[tuple[float, float, str]]] = {}
    for fk, cfg in sorted(flags.items()):
        if not isinstance(cfg, dict):
            add("high", fk, "invalid_flag_config", "Flag definition must be an object.")
            continue
        for req in cfg.get("requires", []):
            if req not in flags:
                add("high", fk, "missing_prerequisite", f"Prerequisite flag '{req}' does not exist.")
        pct = float(cfg.get("rollout_pct", 100.0))
        if not (0.0 <= pct <= 100.0):
            add("high", fk, "invalid_rollout_pct", f"rollout_pct ({pct}) must be within [0, 100].")
        if cfg.get("enabled", True) and pct == 100.0 and not cfg.get("expires_at"):
            add("low", fk, "stale_full_rollout", "100% enabled flag has no expires_at cleanup date.")
        if cfg.get("enabled", True) and pct > 50.0 and "owner" not in cfg:
            add("medium", fk, "missing_owner", "Broad rollout (>50%) lacks an explicit owner.")
        mutex = cfg.get("mutex_group")
        if isinstance(mutex, dict) and "name" in mutex:
            lo, hi = float(mutex.get("start_pct", 0.0)), float(mutex.get("end_pct", 100.0))
            if not (0.0 <= lo < hi <= 100.0):
                add("high", fk, "invalid_mutex_range", f"Invalid mutex range [{lo}, {hi}].")
            else:
                mutex_ranges.setdefault(str(mutex["name"]), []).append((lo, hi, fk))

    for gname, intervals in mutex_ranges.items():
        intervals.sort()
        for i in range(1, len(intervals)):
            prev_lo, prev_hi, prev_f = intervals[i - 1]
            cur_lo, cur_hi, cur_f = intervals[i]
            if cur_lo < prev_hi:
                add("high", cur_f, "mutex_overlap", f"Mutex group '{gname}' overlaps between '{prev_f}' and '{cur_f}'.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "flag_count": len(flags),
        "score": score,
        "verdict": verdict,
        "finding_count": len(findings),
        "findings": findings,
    }


def diff_flag_configs(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Compare baseline vs candidate flag catalogs for rollout deltas and state changes."""
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise ValueError("baseline and candidate must be objects")
    base_keys, cand_keys = set(baseline.keys()), set(candidate.keys())
    added = sorted(cand_keys - base_keys)
    removed = sorted(base_keys - cand_keys)
    changed: list[dict[str, Any]] = []

    for k in sorted(base_keys & cand_keys):
        b, c = baseline[k], candidate[k]
        if b == c:
            continue
        b_pct = float(b.get("rollout_pct", 100.0))
        c_pct = float(c.get("rollout_pct", 100.0))
        changed.append({
            "flag_key": k,
            "enabled_changed": bool(b.get("enabled", True)) != bool(c.get("enabled", True)),
            "kill_switch_changed": bool(b.get("kill_switch", False)) != bool(c.get("kill_switch", False)),
            "rollout_pct_before": b_pct,
            "rollout_pct_after": c_pct,
            "rollout_pct_delta": round(c_pct - b_pct, 2),
            "rules_changed": b.get("rules", []) != c.get("rules", []),
        })

    return {
        "added": added,
        "removed": removed,
        "changed_count": len(changed),
        "changed": changed,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_flag":
            result = evaluate_flag(args["flags"], str(args["flag_key"]), args["context"])
        elif tool_name == "evaluate_batch":
            result = evaluate_batch(args["flags"], args["contexts"], args.get("flag_keys"))
        elif tool_name == "check_bucketing_distribution":
            result = check_bucketing_distribution(
                str(args["flag_key"]),
                float(args["rollout_pct"]),
                int(args.get("sample_size", 1000)),
                args.get("salt"),
            )
        elif tool_name == "audit_rollout_safety":
            result = audit_rollout_safety(args["flags"])
        elif tool_name == "diff_flag_configs":
            result = diff_flag_configs(args["baseline"], args["candidate"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Deterministic feature flag rollout engine")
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
