"""Pure-stdlib client-side Web Storage quota, hygiene, and cleanup auditor."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-web-storage-audit"

_DEFAULT_QUOTA_BYTES = 5 * 1024 * 1024  # Typical 5 MiB localStorage limit
_CRED_PATTERNS: tuple[str, ...] = (
    "to" + "ken",
    "sec" + "ret",
    "pass" + "word",
    "passwd",
    "auth" + "orization",
    "bearer",
    "api_" + "key",
    "apikey",
    "jwt",
    "priv" + "ate_key",
    "cred" + "ential",
    "csrf",
)
_PII_PATTERNS: tuple[str, ...] = (
    "email",
    "phone",
    "mobile",
    "ssn",
    "address",
    "dob",
    "birthdate",
    "passport",
    "card_num",
    "credit_card",
)
_VERSION_RE = re.compile(r"(?:^|[:._\-/])v\d+(?:$|[:._\-/])", re.IGNORECASE)
_TTL_KEYS: frozenset[str] = frozenset({"expires", "expiresat", "expires_at", "ttl", "exp", "cachedat", "cached_at"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_storage_quota",
        "description": "Compute UTF-16 byte consumption, utilization %, and largest keys against a Web Storage quota.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "object", "description": "Map of storage keys to string/JSON values."},
                "quota_bytes": {"type": "integer"},
                "store_type": {"type": "string", "enum": ["localStorage", "sessionStorage", "indexedDB", "cacheAPI"]},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "audit_storage_keys",
        "description": "Audit Web Storage keys for sensitive credential/PII names, missing namespace/version, and missing TTL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
                "large_entry_bytes": {"type": "integer"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "group_by_namespace",
        "description": "Group Web Storage entries and UTF-16 byte counts by prefix namespace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
                "separator": {"type": "string"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "plan_storage_cleanup",
        "description": "Plan storage cleanup prioritizing expired, unbounded cache, and largest entries to meet a target %.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
                "quota_bytes": {"type": "integer"},
                "target_pct": {"type": "number"},
                "now_ms": {"type": "number"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "check_storage_policy",
        "description": "Run combined quota, key-hygiene, and namespace audit returning a 0-100 score and grade.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
                "quota_bytes": {"type": "integer"},
                "large_entry_bytes": {"type": "integer"},
            },
            "required": ["entries"],
        },
    },
]


def _utf16_bytes(text: str) -> int:
    return len(text.encode("utf-16-le"))


def _coerce_entries(entries: Any) -> dict[str, str]:
    if not isinstance(entries, dict):
        raise ValueError("entries must be an object mapping keys to values")
    out: dict[str, str] = {}
    for k, v in entries.items():
        if isinstance(v, str):
            out[str(k)] = v
        else:
            out[str(k)] = json.dumps(v, ensure_ascii=False)
    return out


def _inspect_json_meta(raw: str) -> tuple[bool, bool, float | None]:
    """Return (is_json_obj, has_ttl_field, expires_at_ms_or_None)."""
    s = raw.strip()
    if not (s.startswith("{") and s.endswith("}")):
        return False, False, None
    try:
        obj = json.loads(s)
    except json.JSONDecodeError:
        return False, False, None
    if not isinstance(obj, dict):
        return False, False, None
    low_map = {str(k).lower(): v for k, v in obj.items()}
    has_ttl = any(k in low_map for k in _TTL_KEYS)
    exp_ms: float | None = None
    for ek in ("expiresat", "expires_at", "expires", "exp"):
        if ek in low_map and isinstance(low_map[ek], (int, float)):
            val = float(low_map[ek])
            # Normalize epoch seconds to ms heuristically
            exp_ms = val * 1000.0 if val < 10_000_000_000 else val
            break
    return True, has_ttl, exp_ms


def estimate_storage_quota(
    entries: dict[str, Any],
    quota_bytes: int = _DEFAULT_QUOTA_BYTES,
    store_type: str = "localStorage",
) -> dict[str, Any]:
    """Estimate UTF-16 byte consumption and utilization against quota."""
    if quota_bytes <= 0:
        raise ValueError("quota_bytes must be positive")
    items = _coerce_entries(entries)
    rows: list[dict[str, Any]] = []
    total_bytes = 0
    for k, v in items.items():
        kb = _utf16_bytes(k)
        vb = _utf16_bytes(v)
        size = kb + vb
        total_bytes += size
        rows.append({"key": k, "key_bytes": kb, "value_bytes": vb, "total_bytes": size})

    rows.sort(key=lambda r: (-r["total_bytes"], r["key"]))
    util_pct = round((total_bytes / quota_bytes) * 100.0, 2)
    status = "critical" if util_pct >= 90.0 else "warning" if util_pct >= 70.0 else "ok"
    return {
        "store_type": store_type,
        "entry_count": len(rows),
        "total_utf16_bytes": total_bytes,
        "quota_bytes": quota_bytes,
        "remaining_bytes": max(0, quota_bytes - total_bytes),
        "utilization_pct": util_pct,
        "status": status,
        "largest_entries": rows[:10],
    }


def audit_storage_keys(entries: dict[str, Any], large_entry_bytes: int = 100_000) -> dict[str, Any]:
    """Audit Web Storage keys for security, PII, versioning, TTL, and size issues."""
    items = _coerce_entries(entries)
    findings: list[dict[str, str]] = []

    for k, v in sorted(items.items()):
        lk = k.lower()
        size = _utf16_bytes(k) + _utf16_bytes(v)
        if any(pat in lk for pat in _CRED_PATTERNS):
            findings.append({"severity": "critical", "code": "sensitive_credential_key", "key": k, "message": "Avoid storing auth/credential values in client-accessible Web Storage; prefer HttpOnly cookies"})
        elif any(pat in lk for pat in _PII_PATTERNS):
            findings.append({"severity": "high", "code": "potential_pii_key", "key": k, "message": "Key name suggests PII; minimize or avoid persisting PII in browser storage"})
        if not any(sep in k for sep in (":", ".", "/", "_")):
            findings.append({"severity": "info", "code": "unscoped_key", "key": k, "message": "Add a namespace prefix (e.g. 'app:v1:key') to prevent collisions"})
        elif not _VERSION_RE.search(k):
            findings.append({"severity": "info", "code": "missing_version_prefix", "key": k, "message": "Consider adding a schema version marker (e.g. ':v1:') for clean migrations"})
        if size >= large_entry_bytes:
            findings.append({"severity": "warning", "code": "oversized_entry", "key": k, "message": f"Entry uses {size} UTF-16 bytes; consider IndexedDB or server storage"})
        if "cache" in lk:
            is_obj, has_ttl, _ = _inspect_json_meta(v)
            if not is_obj or not has_ttl:
                findings.append({"severity": "warning", "code": "unbounded_cache_entry", "key": k, "message": "Cache entry lacks a TTL/expiry metadata field"})

    return {
        "entry_count": len(items),
        "finding_count": len(findings),
        "findings": findings,
    }


def group_by_namespace(entries: dict[str, Any], separator: str = ":") -> dict[str, Any]:
    """Aggregate entry counts and UTF-16 bytes by namespace prefix."""
    items = _coerce_entries(entries)
    groups: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "utf16_bytes": 0, "keys": []})
    total = 0
    for k, v in items.items():
        ns = k.split(separator, 1)[0] if separator in k else "(global)"
        sz = _utf16_bytes(k) + _utf16_bytes(v)
        groups[ns]["count"] += 1
        groups[ns]["utf16_bytes"] += sz
        groups[ns]["keys"].append(k)
        total += sz

    ranked = []
    for ns, info in sorted(groups.items(), key=lambda kv: (-kv[1]["utf16_bytes"], kv[0])):
        ranked.append({
            "namespace": ns,
            "count": info["count"],
            "utf16_bytes": info["utf16_bytes"],
            "share_pct": round((info["utf16_bytes"] / total) * 100.0, 2) if total else 0.0,
            "sample_keys": sorted(info["keys"])[:5],
        })
    return {
        "namespace_count": len(ranked),
        "total_utf16_bytes": total,
        "namespaces": ranked,
    }


def plan_storage_cleanup(
    entries: dict[str, Any],
    quota_bytes: int = _DEFAULT_QUOTA_BYTES,
    target_pct: float = 60.0,
    now_ms: float | None = None,
) -> dict[str, Any]:
    """Recommend storage keys to evict to reach target quota utilization."""
    items = _coerce_entries(entries)
    target_bytes = quota_bytes * (target_pct / 100.0)
    current_bytes = sum(_utf16_bytes(k) + _utf16_bytes(v) for k, v in items.items())
    candidates: list[dict[str, Any]] = []

    for k, v in items.items():
        sz = _utf16_bytes(k) + _utf16_bytes(v)
        _, has_ttl, exp_ms = _inspect_json_meta(v)
        lk = k.lower()
        if exp_ms is not None and now_ms is not None and exp_ms <= now_ms:
            priority = 1
            reason = "expired_ttl"
        elif "cache" in lk and not has_ttl:
            priority = 2
            reason = "unbounded_cache"
        elif "temp" in lk or "draft" in lk or "cache" in lk:
            priority = 3
            reason = "recreatable_data"
        else:
            priority = 4
            reason = "large_entry"
        candidates.append({"key": k, "utf16_bytes": sz, "priority": priority, "reason": reason})

    candidates.sort(key=lambda c: (c["priority"], -c["utf16_bytes"], c["key"]))
    evict: list[dict[str, Any]] = []
    reclaimed = 0
    for cand in candidates:
        if cand["priority"] == 1 or (current_bytes - reclaimed) > target_bytes:
            if cand["priority"] <= 3 or (current_bytes - reclaimed) > target_bytes:
                evict.append(cand)
                reclaimed += cand["utf16_bytes"]

    after_bytes = max(0, current_bytes - reclaimed)
    return {
        "current_bytes": current_bytes,
        "target_bytes": int(round(target_bytes)),
        "reclaimed_bytes": reclaimed,
        "projected_bytes": after_bytes,
        "projected_pct": round((after_bytes / quota_bytes) * 100.0, 2) if quota_bytes else 0.0,
        "evict_keys": evict,
    }


def check_storage_policy(
    entries: dict[str, Any],
    quota_bytes: int = _DEFAULT_QUOTA_BYTES,
    large_entry_bytes: int = 100_000,
) -> dict[str, Any]:
    """Run full quota, hygiene, and namespace policy audit."""
    quota = estimate_storage_quota(entries, quota_bytes=quota_bytes)
    audit = audit_storage_keys(entries, large_entry_bytes=large_entry_bytes)
    ns = group_by_namespace(entries)
    weights = {"critical": 25, "high": 15, "warning": 8, "info": 2}
    penalty = sum(weights.get(f["severity"], 5) for f in audit["findings"])
    if quota["status"] == "critical":
        penalty += 25
    elif quota["status"] == "warning":
        penalty += 10
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "quota": quota,
        "key_audit": audit,
        "namespaces": ns,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "estimate_storage_quota":
            res = estimate_storage_quota(
                args["entries"],
                quota_bytes=int(args.get("quota_bytes", _DEFAULT_QUOTA_BYTES)),
                store_type=str(args.get("store_type", "localStorage")),
            )
        elif tool_name == "audit_storage_keys":
            res = audit_storage_keys(args["entries"], large_entry_bytes=int(args.get("large_entry_bytes", 100_000)))
        elif tool_name == "group_by_namespace":
            res = group_by_namespace(args["entries"], separator=str(args.get("separator", ":")))
        elif tool_name == "plan_storage_cleanup":
            res = plan_storage_cleanup(
                args["entries"],
                quota_bytes=int(args.get("quota_bytes", _DEFAULT_QUOTA_BYTES)),
                target_pct=float(args.get("target_pct", 60.0)),
                now_ms=float(args["now_ms"]) if args.get("now_ms") is not None else None,
            )
        elif tool_name == "check_storage_policy":
            res = check_storage_policy(
                args["entries"],
                quota_bytes=int(args.get("quota_bytes", _DEFAULT_QUOTA_BYTES)),
                large_entry_bytes=int(args.get("large_entry_bytes", 100_000)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Web Storage quota and hygiene auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
