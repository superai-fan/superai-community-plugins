"""Offline Sigstore/Cosign DSSE attestation bundle metadata auditor."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cosign-attest-lint"

HEX_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
IN_TOTO_MEDIA_TYPES = {
    "application/vnd.in-toto+json",
    "application/vnd.in-toto.bundle",
}

TOOL_SPEC = [
    {
        "name": "lint_dsse_envelope",
        "description": "Validate DSSE envelope structure, payloadType, and signature slots.",
        "input_schema": {
            "type": "object",
            "properties": {
                "envelope": {"type": "object"},
                "allowed_payload_types": {"type": "array", "items": {"type": "string"}},
                "min_signatures": {"type": "integer"},
            },
            "required": ["envelope"],
        },
    },
    {
        "name": "verify_signer_identity",
        "description": "Check keyless signer OIDC issuer and SAN identity constraints against policy.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signer": {"type": "object"},
                "allowed_issuers": {"type": "array", "items": {"type": "string"}},
                "identity_patterns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["signer"],
        },
    },
    {
        "name": "check_rekor_entry",
        "description": "Validate Rekor transparency-log metadata and integratedTime against certificate validity.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entry": {"type": "object"},
                "cert_not_before": {"type": "string"},
                "cert_not_after": {"type": "string"},
                "require_set": {"type": "boolean"},
            },
            "required": ["entry"],
        },
    },
    {
        "name": "audit_bundle_policy",
        "description": "Evaluate an attestation bundle metadata object end-to-end against verification policy.",
        "input_schema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "object"},
                "policy": {"type": "object"},
            },
            "required": ["bundle"],
        },
    },
    {
        "name": "audit_release_coverage",
        "description": "Verify attestation coverage and digest binding across a list of release artifacts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "artifacts": {"type": "array", "items": {"type": "object"}},
                "bundles": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["artifacts", "bundles"],
        },
    },
]


def _parse_iso(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _parse_epoch_or_iso(raw: Any) -> datetime | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        try:
            return datetime.fromtimestamp(float(raw), tz=timezone.utc)
        except (OSError, OverflowError, ValueError):
            return None
    return _parse_iso(raw)


def lint_dsse_envelope(args: dict[str, Any]) -> dict[str, Any]:
    env = args.get("envelope")
    if not isinstance(env, dict):
        raise ValueError("'envelope' must be a JSON object.")
    allowed_types = {str(t).strip() for t in (args.get("allowed_payload_types") or IN_TOTO_MEDIA_TYPES)}
    min_sigs = max(1, int(args.get("min_signatures", 1)))

    issues: list[dict[str, str]] = []
    ptype = str(env.get("payloadType") or "").strip()
    if not ptype:
        issues.append({"code": "MISSING_PAYLOAD_TYPE", "severity": "error", "message": "Missing payloadType."})
    elif allowed_types and ptype not in allowed_types:
        issues.append({"code": "UNEXPECTED_PAYLOAD_TYPE", "severity": "error", "message": f"payloadType '{ptype}' not in allowed list."})

    payload = env.get("payload")
    if not isinstance(payload, str) or not payload.strip():
        issues.append({"code": "MISSING_PAYLOAD", "severity": "error", "message": "Missing encoded payload string."})

    sigs = env.get("signatures")
    sig_count = 0
    if not isinstance(sigs, list) or not sigs:
        issues.append({"code": "MISSING_SIGNATURES", "severity": "error", "message": "Envelope has no signatures."})
    else:
        for idx, s in enumerate(sigs):
            if isinstance(s, dict) and isinstance(s.get("sig"), str) and s["sig"].strip():
                sig_count += 1
            else:
                issues.append({"code": "INVALID_SIGNATURE_SLOT", "severity": "error", "message": f"Signature[{idx}] missing non-empty 'sig'."})
        if sig_count < min_sigs:
            issues.append({"code": "INSUFFICIENT_SIGNATURES", "severity": "error", "message": f"Found {sig_count} valid signatures; need >= {min_sigs}."})

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": error_count == 0,
        "payload_type": ptype or None,
        "signature_count": sig_count,
        "error_count": error_count,
        "issues": issues,
    }


def verify_signer_identity(args: dict[str, Any]) -> dict[str, Any]:
    signer = args.get("signer")
    if not isinstance(signer, dict):
        raise ValueError("'signer' must be a JSON object.")
    issuer = str(signer.get("issuer") or "").strip()
    identity = str(signer.get("identity") or signer.get("san") or "").strip()

    allowed_issuers = [str(i).strip() for i in (args.get("allowed_issuers") or []) if str(i).strip()]
    patterns = [str(p).strip() for p in (args.get("identity_patterns") or []) if str(p).strip()]

    issues: list[str] = []
    if not issuer:
        issues.append("Missing OIDC issuer.")
    elif allowed_issuers and issuer not in allowed_issuers:
        issues.append(f"Issuer '{issuer}' is not in allowed_issuers.")

    if not identity:
        issues.append("Missing signer SAN/identity.")
    elif patterns and not any(re.search(pat, identity) for pat in patterns):
        issues.append(f"Identity '{identity}' did not match any required pattern.")

    return {
        "trusted": len(issues) == 0,
        "issuer": issuer or None,
        "identity": identity or None,
        "issues": issues,
    }


def check_rekor_entry(args: dict[str, Any]) -> dict[str, Any]:
    entry = args.get("entry")
    if not isinstance(entry, dict):
        raise ValueError("'entry' must be a JSON object.")
    require_set = bool(args.get("require_set", False))

    issues: list[dict[str, str]] = []
    log_idx = entry.get("logIndex")
    if isinstance(log_idx, bool) or not isinstance(log_idx, int) or log_idx < 0:
        issues.append({"code": "INVALID_LOG_INDEX", "severity": "error", "message": "logIndex must be a non-negative integer."})

    int_time = _parse_epoch_or_iso(entry.get("integratedTime"))
    if int_time is None:
        issues.append({"code": "MISSING_INTEGRATED_TIME", "severity": "error", "message": "Missing or invalid integratedTime."})

    nb = _parse_iso(args.get("cert_not_before"))
    na = _parse_iso(args.get("cert_not_after"))
    within_cert_window = None
    if int_time is not None and nb is not None and na is not None:
        within_cert_window = nb <= int_time <= na
        if not within_cert_window:
            issues.append({"code": "OUTSIDE_CERT_WINDOW", "severity": "error", "message": "integratedTime falls outside signing certificate validity window."})

    has_set = bool(entry.get("signedEntryTimestamp"))
    if require_set and not has_set:
        issues.append({"code": "MISSING_SET", "severity": "error", "message": "Missing signedEntryTimestamp."})
    elif not has_set:
        issues.append({"code": "NO_SET_PROVIDED", "severity": "warning", "message": "signedEntryTimestamp not present in metadata."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "log_index": log_idx if isinstance(log_idx, int) and not isinstance(log_idx, bool) else None,
        "integrated_time_iso": int_time.isoformat() if int_time else None,
        "within_cert_window": within_cert_window,
        "has_signed_entry_timestamp": has_set,
        "error_count": errors,
        "issues": issues,
    }


def audit_bundle_policy(args: dict[str, Any]) -> dict[str, Any]:
    bundle = args.get("bundle")
    if not isinstance(bundle, dict):
        raise ValueError("'bundle' must be a JSON object.")
    policy = args.get("policy") or {}
    if not isinstance(policy, dict):
        raise ValueError("'policy' must be a JSON object.")

    issues: list[dict[str, str]] = []
    media_type = str(bundle.get("mediaType") or "").strip()
    if media_type and "bundle" not in media_type.lower():
        issues.append({"code": "UNEXPECTED_MEDIA_TYPE", "severity": "warning", "message": f"Unexpected mediaType '{media_type}'."})

    # Envelope check
    env = bundle.get("dsseEnvelope")
    if isinstance(env, dict):
        env_res = lint_dsse_envelope({
            "envelope": env,
            "allowed_payload_types": policy.get("allowed_payload_types") or list(IN_TOTO_MEDIA_TYPES),
            "min_signatures": int(policy.get("min_signatures", 1)),
        })
        issues.extend(env_res["issues"])
    else:
        issues.append({"code": "MISSING_DSSE_ENVELOPE", "severity": "error", "message": "Bundle missing dsseEnvelope."})

    # Predicate & subject digest check
    pred_type = str(bundle.get("predicateType") or "").strip()
    allowed_preds = [str(p).strip() for p in (policy.get("allowed_predicate_types") or []) if str(p).strip()]
    if allowed_preds and pred_type not in allowed_preds:
        issues.append({"code": "PREDICATE_TYPE_DISALLOWED", "severity": "error", "message": f"predicateType '{pred_type}' not allowed."})

    expected_digest = str(policy.get("expected_digest") or "").strip().lower()
    bound_digests = [str(d).strip().lower() for d in (bundle.get("subject_digests") or []) if HEX_SHA256_RE.match(str(d).strip())]
    if not bound_digests:
        issues.append({"code": "MISSING_SUBJECT_DIGEST", "severity": "error", "message": "No valid sha256 subject_digests found."})
    elif expected_digest and expected_digest not in bound_digests:
        issues.append({"code": "DIGEST_MISMATCH", "severity": "error", "message": f"Expected digest '{expected_digest}' not bound in bundle."})

    # Signer identity check
    signer = bundle.get("signer")
    if isinstance(signer, dict):
        id_res = verify_signer_identity({
            "signer": signer,
            "allowed_issuers": policy.get("allowed_issuers") or [],
            "identity_patterns": policy.get("identity_patterns") or [],
        })
        for msg in id_res["issues"]:
            issues.append({"code": "SIGNER_POLICY_FAIL", "severity": "error", "message": msg})
    else:
        issues.append({"code": "MISSING_SIGNER", "severity": "error", "message": "Bundle missing signer metadata."})

    # Rekor check
    tlog = bundle.get("tlog_entry")
    if policy.get("require_rekor", True):
        if isinstance(tlog, dict):
            rk_res = check_rekor_entry({
                "entry": tlog,
                "cert_not_before": bundle.get("cert_not_before"),
                "cert_not_after": bundle.get("cert_not_after"),
                "require_set": bool(policy.get("require_set", False)),
            })
            issues.extend(rk_res["issues"])
        else:
            issues.append({"code": "MISSING_TLOG_ENTRY", "severity": "error", "message": "Policy requires Rekor tlog_entry."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "verified": errors == 0,
        "error_count": errors,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "subject_digests": bound_digests,
        "predicate_type": pred_type or None,
        "issues": issues,
    }


def audit_release_coverage(args: dict[str, Any]) -> dict[str, Any]:
    artifacts = args.get("artifacts")
    bundles = args.get("bundles")
    if not isinstance(artifacts, list) or not isinstance(bundles, list):
        raise ValueError("'artifacts' and 'bundles' must be lists.")
    policy = args.get("policy") or {}

    by_digest: dict[str, list[dict[str, Any]]] = {}
    for b in bundles:
        if not isinstance(b, dict):
            continue
        for d in (b.get("subject_digests") or []):
            key = str(d).strip().lower()
            if HEX_SHA256_RE.match(key):
                by_digest.setdefault(key, []).append(b)

    covered = 0
    results: list[dict[str, Any]] = []
    for art in artifacts:
        if not isinstance(art, dict):
            continue
        name = str(art.get("name") or "artifact")
        digest = str(art.get("sha256") or "").strip().lower()
        matches = by_digest.get(digest, [])
        if not matches:
            results.append({"name": name, "sha256": digest, "status": "missing_attestation", "verified": False})
            continue
        verdicts = [audit_bundle_policy({"bundle": m, "policy": dict(policy, expected_digest=digest)}) for m in matches]
        any_ok = any(v["verified"] for v in verdicts)
        if any_ok:
            covered += 1
        results.append({
            "name": name,
            "sha256": digest,
            "status": "verified" if any_ok else "policy_failed",
            "verified": any_ok,
            "bundle_count": len(matches),
        })

    total = len(results)
    return {
        "total_artifacts": total,
        "covered_count": covered,
        "uncovered_count": total - covered,
        "coverage_pct": round((covered / total) * 100.0, 2) if total else 0.0,
        "release_ready": total > 0 and covered == total,
        "artifacts": results,
    }


_HANDLERS = {
    "lint_dsse_envelope": lint_dsse_envelope,
    "verify_signer_identity": verify_signer_identity,
    "check_rekor_entry": check_rekor_entry,
    "audit_bundle_policy": audit_bundle_policy,
    "audit_release_coverage": audit_release_coverage,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, re.error) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cosign/DSSE attestation bundle linter CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
