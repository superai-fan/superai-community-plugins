"""Pure-stdlib multi-plugin release-bundle pre-publish gate and certificate issuer."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-bundle-manifest-qa"

_DEFAULT_ALLOWED_LICENSES: frozenset[str] = frozenset({
    "MIT", "APACHE-2.0", "BSD-2-CLAUSE", "BSD-3-CLAUSE", "ISC",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_bundle_hashes",
        "description": "Verify SHA-256 digests for every entry in a release bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
                "actual_digests": {"type": "object"},
            },
            "required": ["plugins", "actual_digests"],
        },
    },
    {
        "name": "check_license_mix",
        "description": "Check bundle SPDX licenses against an allowed license policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
                "allowed_licenses": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["plugins"],
        },
    },
    {
        "name": "check_category_balance",
        "description": "Measure category counts, shares, and skew warnings across a bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
                "max_share": {"type": "number"},
            },
            "required": ["plugins"],
        },
    },
    {
        "name": "detect_capability_overlaps",
        "description": "Flag plugin pairs with high intent-tag Jaccard overlap inside a bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
                "min_jaccard": {"type": "number"},
            },
            "required": ["plugins"],
        },
    },
    {
        "name": "issue_release_certificate",
        "description": "Run all release-bundle checks and issue a deterministic PASS/FAIL certificate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "release_id": {"type": "string"},
                "plugins": {"type": "array", "items": {"type": "object"}},
                "actual_digests": {"type": "object"},
                "allowed_licenses": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["release_id", "plugins", "actual_digests"],
        },
    },
]


def _pid(entry: dict[str, Any]) -> str:
    return str(entry.get("id") or entry.get("slug") or "unknown")


def verify_bundle_hashes(
    plugins: list[dict[str, Any]],
    actual_digests: dict[str, str],
) -> dict[str, Any]:
    """Verify expected vs actual SHA-256 digests for all bundle plugins."""
    if not isinstance(plugins, list) or not isinstance(actual_digests, dict):
        raise ValueError("plugins must be a list and actual_digests must be an object")
    verified: list[str] = []
    missing: list[str] = []
    mismatched: list[dict[str, str]] = []

    for entry in plugins:
        pid = _pid(entry)
        expected = str(entry.get("sha256", "")).strip().lower().removeprefix("sha256-")
        actual_raw = actual_digests.get(pid)
        if not actual_raw or not expected:
            missing.append(pid)
            continue
        actual = str(actual_raw).strip().lower().removeprefix("sha256-")
        if actual == expected:
            verified.append(pid)
        else:
            mismatched.append({"plugin_id": pid, "expected": expected, "actual": actual})

    return {
        "valid": not missing and not mismatched,
        "verified_count": len(verified),
        "verified": sorted(verified),
        "missing": sorted(missing),
        "mismatched": mismatched,
    }


def check_license_mix(
    plugins: list[dict[str, Any]],
    allowed_licenses: list[str] | None = None,
) -> dict[str, Any]:
    """Validate bundle SPDX licenses against allowlist policy."""
    if not isinstance(plugins, list):
        raise ValueError("plugins must be a list of objects")
    allowed = {str(x).strip().upper() for x in allowed_licenses} if allowed_licenses else set(_DEFAULT_ALLOWED_LICENSES)
    counts: dict[str, int] = {}
    violations: list[dict[str, str]] = []

    for entry in plugins:
        pid = _pid(entry)
        lic = str(entry.get("license", "")).strip().upper()
        counts[lic or "MISSING"] = counts.get(lic or "MISSING", 0) + 1
        if not lic:
            violations.append({"plugin_id": pid, "license": "", "reason": "missing_license"})
        elif lic not in allowed:
            violations.append({"plugin_id": pid, "license": lic, "reason": "disallowed_license"})

    return {
        "compliant": len(violations) == 0,
        "total": len(plugins),
        "distribution": dict(sorted(counts.items())),
        "violations": violations,
    }


def check_category_balance(
    plugins: list[dict[str, Any]],
    max_share: float = 0.6,
) -> dict[str, Any]:
    """Evaluate category balance across a release bundle."""
    if not isinstance(plugins, list):
        raise ValueError("plugins must be a list of objects")
    counts: dict[str, int] = {}
    for entry in plugins:
        cat = str(entry.get("category") or "uncategorized")
        counts[cat] = counts.get(cat, 0) + 1
    total = len(plugins)
    shares = {c: round(n / total, 4) for c, n in sorted(counts.items())} if total else {}
    skewed = [c for c, sh in shares.items() if total >= 4 and len(counts) > 1 and sh > max_share]
    return {
        "balanced": len(skewed) == 0,
        "category_count": len(counts),
        "counts": dict(sorted(counts.items())),
        "shares": shares,
        "skewed_categories": skewed,
    }


def detect_capability_overlaps(
    plugins: list[dict[str, Any]],
    min_jaccard: float = 0.6,
) -> dict[str, Any]:
    """Detect high intent-tag Jaccard overlap pairs inside a bundle."""
    if not isinstance(plugins, list):
        raise ValueError("plugins must be a list of objects")
    thresh = max(0.1, min(1.0, float(min_jaccard)))
    overlaps: list[dict[str, Any]] = []
    for i in range(len(plugins)):
        pi = _pid(plugins[i])
        ti = {str(t).strip().lower() for t in (plugins[i].get("intent_tags") or []) if str(t).strip()}
        for j in range(i + 1, len(plugins)):
            pj = _pid(plugins[j])
            tj = {str(t).strip().lower() for t in (plugins[j].get("intent_tags") or []) if str(t).strip()}
            union = ti | tj
            shared = sorted(ti & tj)
            jacc = (len(shared) / len(union)) if union else 0.0
            if shared and jacc >= thresh:
                overlaps.append({
                    "plugin_a": pi,
                    "plugin_b": pj,
                    "jaccard": round(jacc, 4),
                    "shared_tags": shared,
                })

    overlaps.sort(key=lambda o: -o["jaccard"])
    return {
        "has_overlaps": len(overlaps) > 0,
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
    }


def issue_release_certificate(
    release_id: str,
    plugins: list[dict[str, Any]],
    actual_digests: dict[str, str],
    allowed_licenses: list[str] | None = None,
) -> dict[str, Any]:
    """Run all bundle checks and emit deterministic release certificate."""
    hashes = verify_bundle_hashes(plugins, actual_digests)
    lic = check_license_mix(plugins, allowed_licenses=allowed_licenses)
    bal = check_category_balance(plugins)
    ovl = detect_capability_overlaps(plugins)

    passed = hashes["valid"] and lic["compliant"]
    verdict = "PASS" if passed else "FAIL"
    cert_payload = {
        "release_id": release_id,
        "verdict": verdict,
        "plugin_count": len(plugins),
        "hashes_valid": hashes["valid"],
        "license_compliant": lic["compliant"],
        "balanced": bal["balanced"],
        "overlap_count": ovl["overlap_count"],
    }
    cert_sha = hashlib.sha256(
        json.dumps(cert_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    md = "\n".join([
        f"# Release Gate Certificate: {release_id}",
        "",
        f"- Verdict: **`{verdict}`** | Plugins: {len(plugins)} | Cert Digest: `sha256-{cert_sha[:16]}`",
        f"- Integrity Hashes: `{'PASS' if hashes['valid'] else 'FAIL'}` ({hashes['verified_count']} verified)",
        f"- License Policy: `{'PASS' if lic['compliant'] else 'FAIL'}` ({len(lic['violations'])} violations)",
        f"- Category Balance: `{'OK' if bal['balanced'] else 'SKEWED'}` | High Overlaps: {ovl['overlap_count']}",
    ])
    return {
        "release_id": release_id,
        "verdict": verdict,
        "certificate_sha256": f"sha256-{cert_sha}",
        "hashes": hashes,
        "licenses": lic,
        "balance": bal,
        "overlaps": ovl,
        "markdown": md,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "verify_bundle_hashes":
            res = verify_bundle_hashes(args["plugins"], args["actual_digests"])
        elif tool_name == "check_license_mix":
            res = check_license_mix(args["plugins"], allowed_licenses=args.get("allowed_licenses"))
        elif tool_name == "check_category_balance":
            res = check_category_balance(args["plugins"], max_share=float(args.get("max_share", 0.6)))
        elif tool_name == "detect_capability_overlaps":
            res = detect_capability_overlaps(args["plugins"], min_jaccard=float(args.get("min_jaccard", 0.6)))
        elif tool_name == "issue_release_certificate":
            res = issue_release_certificate(
                str(args["release_id"]),
                args["plugins"],
                args["actual_digests"],
                allowed_licenses=args.get("allowed_licenses"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-plugin release-bundle pre-publish gate")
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
