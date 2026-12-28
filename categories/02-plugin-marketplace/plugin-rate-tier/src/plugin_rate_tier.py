"""Pure-stdlib marketplace tier/plan entitlement matrix and seat-overage evaluator."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

PLUGIN_ID = "superai-plugin-rate-tier"

TIER_ORDER: tuple[str, ...] = ("free", "pro", "enterprise")

DEFAULT_MATRIX: dict[str, dict[str, Any]] = {
    "free": {
        "monthly_price": "0.00",
        "seat_price": "0.00",
        "included_seats": 3,
        "quotas": {"plugins": 10, "rpm": 60, "retention_days": 7},
        "features": ["local_bridge", "basic_search"],
    },
    "pro": {
        "monthly_price": "39.00",
        "seat_price": "12.00",
        "included_seats": 10,
        "quotas": {"plugins": 100, "rpm": 600, "retention_days": 90},
        "features": ["local_bridge", "basic_search", "cloud_mcp", "audit_logs", "priority_support"],
    },
    "enterprise": {
        "monthly_price": "249.00",
        "seat_price": "20.00",
        "included_seats": 50,
        "quotas": {"plugins": 1000, "rpm": 5000, "retention_days": 365},
        "features": [
            "local_bridge", "basic_search", "cloud_mcp", "audit_logs",
            "priority_support", "sso_saml", "private_mirror", "custom_sla",
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_entitlement",
        "description": "Evaluate whether a tenant is entitled to a feature flag and optional quota value.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": list(TIER_ORDER)},
                "feature": {"type": "string"},
                "grandfathered_features": {"type": "array", "items": {"type": "string"}},
                "addons": {"type": "array", "items": {"type": "string"}},
                "quota_name": {"type": "string"},
                "requested_quota": {"type": "number"},
            },
            "required": ["tier", "feature"],
        },
    },
    {
        "name": "validate_tier_matrix",
        "description": "Verify monotonic feature and quota hierarchy across ordered tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "tier_order": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "compute_seat_overage",
        "description": "Compute exact Decimal base, seat-overage, and prorated monthly charges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": list(TIER_ORDER)},
                "active_seats": {"type": "integer"},
                "proration_factor": {"type": "number"},
            },
            "required": ["tier", "active_seats"],
        },
    },
    {
        "name": "plan_tier_upgrade",
        "description": "Compare current vs target tier showing unlocked features, quota deltas, and price diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_tier": {"type": "string", "enum": list(TIER_ORDER)},
                "target_tier": {"type": "string", "enum": list(TIER_ORDER)},
            },
            "required": ["current_tier", "target_tier"],
        },
    },
    {
        "name": "audit_grandfathered_tenants",
        "description": "Flag expired or expiring grandfathered feature exemptions relative to as_of_date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenants": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "warn_days": {"type": "integer"},
            },
            "required": ["tenants", "as_of_date"],
        },
    },
]


def _money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def evaluate_entitlement(
    tier: str,
    feature: str,
    grandfathered_features: list[str] | None = None,
    addons: list[str] | None = None,
    quota_name: str | None = None,
    requested_quota: float | None = None,
) -> dict[str, Any]:
    """Evaluate tenant feature and quota entitlement."""
    if tier not in DEFAULT_MATRIX:
        raise ValueError(f"Unknown tier: {tier!r}")
    spec = DEFAULT_MATRIX[tier]
    feat = str(feature).strip()
    base_feats = set(spec["features"])
    gf_feats = {str(x).strip() for x in (grandfathered_features or [])}
    addon_feats = {str(x).strip() for x in (addons or [])}

    if feat in base_feats:
        source = "tier_plan"
        allowed = True
    elif feat in gf_feats:
        source = "grandfathered"
        allowed = True
    elif feat in addon_feats:
        source = "addon"
        allowed = True
    else:
        source = "none"
        allowed = False

    quota_ok = True
    quota_limit = None
    if quota_name is not None:
        if quota_name not in spec["quotas"]:
            raise ValueError(f"Unknown quota_name: {quota_name!r}")
        quota_limit = spec["quotas"][quota_name]
        if requested_quota is not None:
            quota_ok = float(requested_quota) <= float(quota_limit)

    suggested_tier = None
    if not allowed:
        for cand in TIER_ORDER:
            if feat in DEFAULT_MATRIX[cand]["features"]:
                suggested_tier = cand
                break

    return {
        "tier": tier,
        "feature": feat,
        "allowed": allowed and quota_ok,
        "feature_allowed": allowed,
        "source": source,
        "quota_name": quota_name,
        "quota_limit": quota_limit,
        "quota_ok": quota_ok,
        "suggested_tier": suggested_tier,
    }


def validate_tier_matrix(
    matrix: dict[str, Any],
    tier_order: list[str] | None = None,
) -> dict[str, Any]:
    """Check monotonic preservation of features and numeric quotas across tiers."""
    if not isinstance(matrix, dict) or not matrix:
        raise ValueError("matrix must be a non-empty object")
    order = list(tier_order) if tier_order else [t for t in TIER_ORDER if t in matrix]
    if len(order) < 2:
        raise ValueError("Need at least 2 ordered tiers to validate hierarchy")

    violations: list[dict[str, str]] = []
    for i in range(len(order) - 1):
        lo_name, hi_name = order[i], order[i + 1]
        if lo_name not in matrix or hi_name not in matrix:
            violations.append({"kind": "missing_tier", "detail": f"Missing '{lo_name}' or '{hi_name}'"})
            continue
        lo, hi = matrix[lo_name], matrix[hi_name]
        lo_feats = set(str(f) for f in (lo.get("features") or []))
        hi_feats = set(str(f) for f in (hi.get("features") or []))
        for dropped in sorted(lo_feats - hi_feats):
            violations.append({
                "kind": "feature_regression",
                "detail": f"Tier '{hi_name}' drops feature '{dropped}' included in '{lo_name}'",
            })
        lo_q = lo.get("quotas") or {}
        hi_q = hi.get("quotas") or {}
        for qk, lv in sorted(lo_q.items()):
            if qk in hi_q and float(hi_q[qk]) < float(lv):
                violations.append({
                    "kind": "quota_regression",
                    "detail": f"Tier '{hi_name}' lowers quota '{qk}' ({hi_q[qk]} < {lv}) vs '{lo_name}'",
                })

    return {
        "valid": len(violations) == 0,
        "tier_order": order,
        "violation_count": len(violations),
        "violations": violations,
    }


def compute_seat_overage(
    tier: str,
    active_seats: int,
    proration_factor: float = 1.0,
) -> dict[str, Any]:
    """Compute exact Decimal seat overage charges."""
    if tier not in DEFAULT_MATRIX:
        raise ValueError(f"Unknown tier: {tier!r}")
    seats = int(active_seats)
    if seats < 0:
        raise ValueError("active_seats must be non-negative")
    pror = float(proration_factor)
    if not (0.0 < pror <= 1.0):
        raise ValueError("proration_factor must be in (0.0, 1.0]")

    spec = DEFAULT_MATRIX[tier]
    included = int(spec["included_seats"])
    over_seats = max(0, seats - included)
    base_fee = Decimal(spec["monthly_price"])
    seat_rate = Decimal(spec["seat_price"])
    overage_raw = seat_rate * Decimal(over_seats)
    pror_dec = Decimal(str(pror))
    prorated_base = _money(base_fee * pror_dec)
    prorated_over = _money(overage_raw * pror_dec)
    total = _money(prorated_base + prorated_over)

    return {
        "tier": tier,
        "active_seats": seats,
        "included_seats": included,
        "overage_seats": over_seats,
        "proration_factor": pror,
        "base_charge": str(prorated_base),
        "overage_charge": str(prorated_over),
        "total_charge": str(total),
    }


def plan_tier_upgrade(current_tier: str, target_tier: str) -> dict[str, Any]:
    """Compare current and target tiers."""
    if current_tier not in DEFAULT_MATRIX or target_tier not in DEFAULT_MATRIX:
        raise ValueError("Unknown current_tier or target_tier")
    cur, tgt = DEFAULT_MATRIX[current_tier], DEFAULT_MATRIX[target_tier]
    cur_feats, tgt_feats = set(cur["features"]), set(tgt["features"])
    quota_deltas = {
        k: tgt["quotas"][k] - cur["quotas"][k]
        for k in sorted(cur["quotas"])
    }
    price_delta = _money(Decimal(tgt["monthly_price"]) - Decimal(cur["monthly_price"]))
    return {
        "current_tier": current_tier,
        "target_tier": target_tier,
        "is_upgrade": TIER_ORDER.index(target_tier) > TIER_ORDER.index(current_tier),
        "unlocked_features": sorted(tgt_feats - cur_feats),
        "lost_features": sorted(cur_feats - tgt_feats),
        "quota_deltas": quota_deltas,
        "monthly_price_delta": str(price_delta),
    }


def audit_grandfathered_tenants(
    tenants: list[dict[str, Any]],
    as_of_date: str,
    warn_days: int = 30,
) -> dict[str, Any]:
    """Audit grandfathered tenant exemptions for expiry."""
    if not isinstance(tenants, list):
        raise ValueError("tenants must be a list of objects")
    today = dt.date.fromisoformat(str(as_of_date).strip())
    warn = max(0, int(warn_days))
    findings: list[dict[str, Any]] = []
    counts = {"expired": 0, "expiring_soon": 0, "active": 0}

    for t in tenants:
        tid = str(t.get("tenant", "unknown"))
        exp = dt.date.fromisoformat(str(t["expires_at"]).strip())
        days_left = (exp - today).days
        if days_left < 0:
            status = "expired"
        elif days_left <= warn:
            status = "expiring_soon"
        else:
            status = "active"
        counts[status] += 1
        findings.append({
            "tenant": tid,
            "feature": str(t.get("feature", "")),
            "expires_at": exp.isoformat(),
            "days_remaining": days_left,
            "status": status,
        })

    findings.sort(key=lambda f: (f["days_remaining"], f["tenant"]))
    return {"as_of_date": today.isoformat(), "summary": counts, "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_entitlement":
            res = evaluate_entitlement(
                str(args["tier"]),
                str(args["feature"]),
                grandfathered_features=args.get("grandfathered_features"),
                addons=args.get("addons"),
                quota_name=args.get("quota_name"),
                requested_quota=args.get("requested_quota"),
            )
        elif tool_name == "validate_tier_matrix":
            res = validate_tier_matrix(args["matrix"], tier_order=args.get("tier_order"))
        elif tool_name == "compute_seat_overage":
            res = compute_seat_overage(
                str(args["tier"]),
                int(args["active_seats"]),
                proration_factor=float(args.get("proration_factor", 1.0)),
            )
        elif tool_name == "plan_tier_upgrade":
            res = plan_tier_upgrade(str(args["current_tier"]), str(args["target_tier"]))
        elif tool_name == "audit_grandfathered_tenants":
            res = audit_grandfathered_tenants(
                args["tenants"],
                str(args["as_of_date"]),
                warn_days=int(args.get("warn_days", 30)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marketplace tier entitlement validator")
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
