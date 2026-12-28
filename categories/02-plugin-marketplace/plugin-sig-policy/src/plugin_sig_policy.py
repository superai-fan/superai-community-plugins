"""Registry M-of-N maintainer signing-threshold policy evaluator.

Pure metadata policy evaluation using Python 3.12 stdlib only. Zero real keys
and zero network calls.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-sig-policy"

_DEFAULT_AS_OF = "2026-12-26"
_APPROVED_ALGS = frozenset({"ed25519", "ecdsa-p256", "ecdsa-p384", "rsa-pss-3072", "rsa-pss-4096"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_signing_quorum",
        "description": "Evaluate M-of-N maintainer signature threshold ignoring revoked or duplicate signers.",
        "inputSchema": {
            "type": "object",
            "required": ["threshold", "authorized", "signatures"],
            "properties": {
                "threshold": {"type": "integer"},
                "authorized": {"type": "array"},
                "revoked": {"type": "array"},
                "signatures": {"type": "array"},
                "artifact_digest": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_key_rotation",
        "description": "Audit signer key metadata for expiry, rotation age, and approved algorithms.",
        "inputSchema": {
            "type": "object",
            "required": ["keys"],
            "properties": {
                "keys": {"type": "array"},
                "as_of_date": {"type": "string"},
                "max_age_days": {"type": "integer"},
                "warning_days": {"type": "integer"},
            },
        },
    },
    {
        "name": "verify_provenance_policy",
        "description": "Verify build provenance metadata against trusted builders, digest, and minimum level.",
        "inputSchema": {
            "type": "object",
            "required": ["provenance", "trusted_builders"],
            "properties": {
                "provenance": {"type": "object"},
                "trusted_builders": {"type": "array"},
                "expected_digest": {"type": "string"},
                "min_level": {"type": "integer"},
            },
        },
    },
    {
        "name": "batch_gate_releases",
        "description": "Evaluate multiple candidate plugin releases across quorum and provenance policies.",
        "inputSchema": {
            "type": "object",
            "required": ["releases", "policy"],
            "properties": {
                "releases": {"type": "array"},
                "policy": {"type": "object"},
            },
        },
    },
    {
        "name": "render_sig_policy_report",
        "description": "Render a Markdown signing-quorum and release-gate audit report.",
        "inputSchema": {
            "type": "object",
            "required": ["releases", "policy"],
            "properties": {
                "releases": {"type": "array"},
                "policy": {"type": "object"},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_iso_date(raw: Any, fallback: date | None = None) -> date:
    if raw is None or not str(raw).strip():
        if fallback is not None:
            return fallback
        raise ValueError("Missing required ISO date.")
    try:
        return date.fromisoformat(str(raw).strip())
    except ValueError:
        raise ValueError(f"Invalid ISO date: {raw!r}")


def _eval_quorum(
    threshold: int,
    authorized_raw: list[str],
    revoked_raw: list[str],
    signatures: list[dict[str, Any]],
    artifact_digest: str | None = None,
) -> dict[str, Any]:
    if threshold < 1:
        raise ValueError("threshold must be >= 1.")
    authorized = {str(x).strip().lower() for x in authorized_raw if str(x).strip()}
    revoked = {str(x).strip().lower() for x in revoked_raw if str(x).strip()}
    valid_signers: set[str] = set()
    rejected: list[dict[str, str]] = []

    for sig in signatures:
        if not isinstance(sig, dict):
            raise ValueError("Each signature entry must be an object.")
        signer = str(sig.get("signer") or "").strip().lower()
        key_id = str(sig.get("key_id") or "").strip()
        sig_digest = str(sig.get("digest") or "").strip().lower() if sig.get("digest") else None
        if not signer:
            rejected.append({"signer": "", "reason": "missing_signer"})
        elif signer in revoked or (key_id and key_id.lower() in revoked):
            rejected.append({"signer": signer, "reason": "revoked_signer_or_key"})
        elif signer not in authorized:
            rejected.append({"signer": signer, "reason": "unauthorized_signer"})
        elif artifact_digest and sig_digest and sig_digest != artifact_digest.lower():
            rejected.append({"signer": signer, "reason": "digest_mismatch"})
        elif signer in valid_signers:
            rejected.append({"signer": signer, "reason": "duplicate_signer"})
        else:
            valid_signers.add(signer)

    return {
        "threshold": threshold,
        "valid_signers": sorted(valid_signers),
        "valid_count": len(valid_signers),
        "quorum_met": len(valid_signers) >= threshold,
        "rejected": rejected,
        "missing_signatures": max(0, threshold - len(valid_signers)),
    }


def _eval_provenance(
    prov: dict[str, Any],
    trusted_builders: list[str],
    expected_digest: str | None,
    min_level: int,
) -> dict[str, Any]:
    if not isinstance(prov, dict):
        raise ValueError("'provenance' must be an object.")
    trusted = {str(b).strip().lower() for b in trusted_builders if str(b).strip()}
    builder = str(prov.get("builder_id") or "").strip().lower()
    digest = str(prov.get("artifact_digest") or "").strip().lower()
    level = int(prov.get("level", 0))
    issues: list[str] = []
    if not builder or builder not in trusted:
        issues.append(f"untrusted_builder:{builder or 'missing'}")
    if expected_digest and digest != expected_digest.lower():
        issues.append("provenance_digest_mismatch")
    if level < min_level:
        issues.append(f"level_below_min:{level}<{min_level}")
    return {"valid": len(issues) == 0, "builder_id": builder, "level": level, "issues": issues}


def _tool_evaluate_signing_quorum(args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args.get("authorized"), list) or not isinstance(args.get("signatures"), list):
        raise ValueError("'authorized' and 'signatures' must be lists.")
    return _eval_quorum(
        int(args.get("threshold", 1)),
        args["authorized"],
        list(args.get("revoked") or []),
        args["signatures"],
        str(args.get("artifact_digest")).strip() if args.get("artifact_digest") else None,
    )


def _tool_audit_key_rotation(args: dict[str, Any]) -> dict[str, Any]:
    keys = args.get("keys")
    if not isinstance(keys, list):
        raise ValueError("'keys' must be a list.")
    as_of = _parse_iso_date(args.get("as_of_date"), date.fromisoformat(_DEFAULT_AS_OF))
    max_age = max(1, int(args.get("max_age_days", 180)))
    warn_days = max(0, int(args.get("warning_days", 30)))

    findings: list[dict[str, Any]] = []
    counts = {"healthy": 0, "rotate_soon": 0, "non_compliant": 0}
    for idx, rec in enumerate(keys):
        if not isinstance(rec, dict):
            raise ValueError(f"Key record #{idx} must be an object.")
        kid = str(rec.get("key_id") or f"key-{idx + 1}").strip()
        alg = str(rec.get("algorithm") or "").strip().lower()
        created = _parse_iso_date(rec.get("created_date"))
        expires = _parse_iso_date(rec.get("expires_date"))
        age_days = max(0, (as_of - created).days)
        days_left = (expires - as_of).days
        issues: list[str] = []
        if alg not in _APPROVED_ALGS:
            issues.append(f"weak_or_unknown_alg:{alg or 'missing'}")
        if days_left <= 0:
            issues.append("expired")
        if age_days > max_age:
            issues.append(f"age_exceeded:{age_days}d>{max_age}d")

        if issues:
            status = "non_compliant"
        elif days_left <= warn_days or age_days >= max(0, max_age - warn_days):
            status = "rotate_soon"
        else:
            status = "healthy"
        counts[status] += 1
        findings.append(
            {
                "key_id": kid,
                "owner": str(rec.get("owner") or "").strip() or None,
                "algorithm": alg,
                "age_days": age_days,
                "days_to_expiry": days_left,
                "status": status,
                "issues": issues,
            }
        )

    return {
        "as_of_date": as_of.isoformat(),
        "keys": findings,
        "summary": {"total_keys": len(findings), "status_counts": counts},
    }


def _tool_verify_provenance_policy(args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args.get("trusted_builders"), list):
        raise ValueError("'trusted_builders' must be a list.")
    return _eval_provenance(
        args.get("provenance"),
        args["trusted_builders"],
        str(args.get("expected_digest")).strip() if args.get("expected_digest") else None,
        int(args.get("min_level", 2)),
    )


def _tool_batch_gate_releases(args: dict[str, Any]) -> dict[str, Any]:
    releases = args.get("releases")
    policy = args.get("policy")
    if not isinstance(releases, list) or not isinstance(policy, dict):
        raise ValueError("'releases' must be a list and 'policy' must be an object.")
    threshold = int(policy.get("threshold", 2))
    authorized = list(policy.get("authorized") or [])
    revoked = list(policy.get("revoked") or [])
    builders = list(policy.get("trusted_builders") or [])
    min_level = int(policy.get("min_provenance_level", 2))

    verdicts: list[dict[str, Any]] = []
    for idx, rel in enumerate(releases):
        if not isinstance(rel, dict):
            raise ValueError(f"Release #{idx} must be an object.")
        rid = str(rel.get("plugin_id") or rel.get("slug") or f"release-{idx + 1}").strip()
        digest = str(rel.get("artifact_digest") or "").strip() or None
        quorum = _eval_quorum(threshold, authorized, revoked, list(rel.get("signatures") or []), digest)
        reasons: list[str] = []
        if not quorum["quorum_met"]:
            reasons.append(f"quorum_short:{quorum['valid_count']}/{threshold}")
        if builders:
            prov = _eval_provenance(rel.get("provenance") or {}, builders, digest, min_level)
            if not prov["valid"]:
                reasons.extend(prov["issues"])
        verdicts.append(
            {
                "plugin_id": rid,
                "allowed": len(reasons) == 0,
                "valid_signers": quorum["valid_signers"],
                "reasons": reasons,
            }
        )

    allowed_count = sum(1 for v in verdicts if v["allowed"])
    return {
        "verdicts": verdicts,
        "summary": {
            "total": len(verdicts),
            "allowed_count": allowed_count,
            "blocked_count": len(verdicts) - allowed_count,
        },
    }


def _tool_render_sig_policy_report(args: dict[str, Any]) -> dict[str, Any]:
    gated = _tool_batch_gate_releases(args)
    title = str(args.get("title") or "Plugin Signing Policy Gate Report").strip()
    sm = gated["summary"]
    lines = [
        f"# {title}",
        "",
        f"- Releases gated: **{sm['total']}** | Allowed: **{sm['allowed_count']}** | Blocked: **{sm['blocked_count']}**",
        "",
        "## Release Verdicts",
        "",
    ]
    for item in gated["verdicts"]:
        status = "ALLOW" if item["allowed"] else "BLOCK"
        detail = f" ({', '.join(item['reasons'])})" if item["reasons"] else ""
        lines.append(f"- `{item['plugin_id']}`: **{status}**{detail}")
    return {"markdown": "\n".join(lines) + "\n", "summary": sm}


_DISPATCH = {
    "evaluate_signing_quorum": _tool_evaluate_signing_quorum,
    "audit_key_rotation": _tool_audit_key_rotation,
    "verify_provenance_policy": _tool_verify_provenance_policy,
    "batch_gate_releases": _tool_batch_gate_releases,
    "render_sig_policy_report": _tool_render_sig_policy_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-sig-policy")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
