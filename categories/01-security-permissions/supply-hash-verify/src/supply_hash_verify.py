"""Pure-stdlib offline release artifact checksum and SLSA-lite provenance verifier."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-supply-hash-verify"

_ALG_MAP = {"sha256": hashlib.sha256, "sha512": hashlib.sha512}
_DIGEST_LEN = {"sha256": 64, "sha512": 128}
_SUM_LINE_RE = re.compile(r"^([0-9a-fA-F]{64}|[0-9a-fA-F]{128})\s+\*?(.+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "hash_artifacts",
        "description": "Compute SHA-256 and SHA-512 digests and byte lengths for artifact contents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "artifacts": {"type": "object", "description": "Mapping of artifact path to UTF-8 text content."},
            },
            "required": ["artifacts"],
        },
    },
    {
        "name": "generate_checksum_manifest",
        "description": "Generate a deterministic sorted SHA256SUMS or SHA512SUMS manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "artifacts": {"type": "object"},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
            },
            "required": ["artifacts"],
        },
    },
    {
        "name": "verify_checksum_manifest",
        "description": "Verify artifact text or precomputed digests against a checksum manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "string"},
                "artifacts": {"type": "object"},
                "digests": {"type": "object"},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
                "allow_extra": {"type": "boolean"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "verify_slsa_provenance",
        "description": "Validate SLSA v1/v0.2 provenance JSON against expected builder, source, and digest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "provenance": {"description": "SLSA provenance dict or JSON string."},
                "expected_digests": {"type": "object", "description": "Mapping of artifact name to sha256 digest."},
                "trusted_builders": {"type": "array", "items": {"type": "string"}},
                "expected_source_repo": {"type": "string"},
            },
            "required": ["provenance"],
        },
    },
    {
        "name": "diff_manifests",
        "description": "Compare two checksum manifests for added, removed, and modified artifacts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
]


def _normalize_path(name: str) -> str:
    cleaned = str(name).replace("\\", "/").strip()
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _compute_digest(content: str, algorithm: str) -> str:
    alg = algorithm.strip().lower()
    if alg not in _ALG_MAP:
        raise ValueError(f"Unsupported algorithm '{algorithm}'. Expected 'sha256' or 'sha512'.")
    return _ALG_MAP[alg](content.encode("utf-8")).hexdigest()


def hash_artifacts(artifacts: dict[str, str]) -> dict[str, Any]:
    """Compute SHA-256 and SHA-512 digests for each artifact string."""
    if not isinstance(artifacts, dict) or not artifacts:
        raise ValueError("artifacts must be a non-empty object mapping names to strings")
    entries: list[dict[str, Any]] = []
    for name in sorted(artifacts.keys()):
        content = artifacts[name]
        if not isinstance(content, str):
            raise ValueError(f"Artifact content for '{name}' must be a string")
        raw = content.encode("utf-8")
        entries.append({
            "name": _normalize_path(name),
            "size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "sha512": hashlib.sha512(raw).hexdigest(),
        })
    return {"count": len(entries), "artifacts": entries}


def generate_checksum_manifest(artifacts: dict[str, str], algorithm: str = "sha256") -> dict[str, Any]:
    """Generate a reproducible sorted SHA256SUMS/SHA512SUMS manifest."""
    if not isinstance(artifacts, dict) or not artifacts:
        raise ValueError("artifacts must be a non-empty object")
    alg = algorithm.strip().lower()
    if alg not in _ALG_MAP:
        raise ValueError("algorithm must be 'sha256' or 'sha512'")

    entries: dict[str, str] = {}
    for name in sorted(artifacts.keys()):
        content = artifacts[name]
        if not isinstance(content, str):
            raise ValueError(f"Artifact content for '{name}' must be a string")
        norm_name = _normalize_path(name)
        entries[norm_name] = _compute_digest(content, alg)

    lines = [f"{digest}  {name}" for name, digest in sorted(entries.items())]
    manifest_text = "\n".join(lines) + "\n"
    manifest_digest = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()
    return {
        "algorithm": alg,
        "count": len(entries),
        "entries": entries,
        "manifest_text": manifest_text,
        "manifest_sha256": manifest_digest,
    }


def _parse_manifest(manifest: str) -> tuple[dict[str, str], list[dict[str, Any]], str]:
    if not isinstance(manifest, str):
        raise ValueError("manifest must be a string")
    entries: dict[str, str] = {}
    parse_errors: list[dict[str, Any]] = []
    detected_alg = ""
    for line_no, raw in enumerate(manifest.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _SUM_LINE_RE.match(line)
        if not match:
            parse_errors.append({"line": line_no, "content": line, "reason": "invalid_checksum_line"})
            continue
        digest = match.group(1).lower()
        name = _normalize_path(match.group(2))
        line_alg = "sha256" if len(digest) == 64 else "sha512"
        if not detected_alg:
            detected_alg = line_alg
        elif detected_alg != line_alg:
            parse_errors.append({"line": line_no, "content": line, "reason": "mixed_hash_algorithms"})
            continue
        if name in entries:
            parse_errors.append({"line": line_no, "name": name, "reason": "duplicate_entry"})
            continue
        entries[name] = digest
    return entries, parse_errors, detected_alg or "sha256"


def verify_checksum_manifest(
    manifest: str,
    artifacts: dict[str, str] | None = None,
    digests: dict[str, str] | None = None,
    algorithm: str | None = None,
    allow_extra: bool = False,
) -> dict[str, Any]:
    """Verify artifacts or precomputed digests against a checksum manifest."""
    expected, parse_errors, detected_alg = _parse_manifest(manifest)
    alg = (algorithm or detected_alg).strip().lower()
    if alg not in _ALG_MAP:
        raise ValueError("algorithm must be 'sha256' or 'sha512'")

    actual: dict[str, str] = {}
    if artifacts is not None:
        if not isinstance(artifacts, dict):
            raise ValueError("artifacts must be an object")
        for name, content in artifacts.items():
            if not isinstance(content, str):
                raise ValueError(f"Artifact content for '{name}' must be a string")
            actual[_normalize_path(name)] = _compute_digest(content, alg)
    elif digests is not None:
        if not isinstance(digests, dict):
            raise ValueError("digests must be an object")
        for name, digest in digests.items():
            actual[_normalize_path(name)] = str(digest).strip().lower()
    else:
        raise ValueError("Provide either 'artifacts' or 'digests'")

    matched: list[str] = []
    missing: list[str] = []
    tampered: list[dict[str, str]] = []
    extra = sorted(set(actual.keys()) - set(expected.keys()))

    for name in sorted(expected.keys()):
        if name not in actual:
            missing.append(name)
        elif hmac.compare_digest(expected[name], actual[name]):
            matched.append(name)
        else:
            tampered.append({"name": name, "expected": expected[name], "actual": actual[name]})

    ok = (
        not parse_errors
        and not missing
        and not tampered
        and (allow_extra or not extra)
        and len(expected) > 0
    )
    return {
        "algorithm": alg,
        "verdict": "pass" if ok else "fail",
        "expected_count": len(expected),
        "matched": matched,
        "missing": missing,
        "tampered": tampered,
        "extra": extra,
        "parse_errors": parse_errors,
    }


def _extract_slsa_fields(doc: dict[str, Any]) -> dict[str, Any]:
    predicate_type = str(doc.get("predicateType", ""))
    pred = doc.get("predicate", {}) if isinstance(doc.get("predicate"), dict) else {}
    subjects = doc.get("subject", []) if isinstance(doc.get("subject"), list) else []

    # Support SLSA v1 (buildDefinition / runDetails) and v0.2 (builder / buildType / invocation).
    if "buildDefinition" in pred or "runDetails" in pred:
        bd = pred.get("buildDefinition", {}) if isinstance(pred.get("buildDefinition"), dict) else {}
        rd = pred.get("runDetails", {}) if isinstance(pred.get("runDetails"), dict) else {}
        builder = rd.get("builder", {}) if isinstance(rd.get("builder"), dict) else {}
        ext_params = bd.get("externalParameters", {}) if isinstance(bd.get("externalParameters"), dict) else {}
        source_info = ext_params.get("source") or ext_params.get("repository") or ""
        if isinstance(source_info, dict):
            source_repo = str(source_info.get("uri") or source_info.get("repo") or "")
        else:
            source_repo = str(source_info)
        build_type = str(bd.get("buildType", ""))
        builder_id = str(builder.get("id", ""))
        schema_version = "v1"
    else:
        builder = pred.get("builder", {}) if isinstance(pred.get("builder"), dict) else {}
        invocation = pred.get("invocation", {}) if isinstance(pred.get("invocation"), dict) else {}
        cfg = invocation.get("configSource", {}) if isinstance(invocation.get("configSource"), dict) else {}
        source_repo = str(cfg.get("uri", ""))
        build_type = str(pred.get("buildType", ""))
        builder_id = str(builder.get("id", ""))
        schema_version = "v0.2"

    subject_digests: dict[str, str] = {}
    for subj in subjects:
        if not isinstance(subj, dict):
            continue
        name = _normalize_path(str(subj.get("name", "")))
        digest_obj = subj.get("digest", {})
        if name and isinstance(digest_obj, dict) and digest_obj.get("sha256"):
            subject_digests[name] = str(digest_obj["sha256"]).strip().lower()

    return {
        "statement_type": str(doc.get("_type", "")),
        "predicate_type": predicate_type,
        "schema_version": schema_version,
        "builder_id": builder_id,
        "build_type": build_type,
        "source_repo": source_repo,
        "subject_digests": subject_digests,
    }


def verify_slsa_provenance(
    provenance: dict[str, Any] | str,
    expected_digests: dict[str, str] | None = None,
    trusted_builders: list[str] | None = None,
    expected_source_repo: str | None = None,
) -> dict[str, Any]:
    """Verify SLSA v1/v0.2 provenance fields, builder trust, source, and digests."""
    if isinstance(provenance, str):
        try:
            doc = json.loads(provenance)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid provenance JSON: {exc}") from exc
    elif isinstance(provenance, dict):
        doc = provenance
    else:
        raise ValueError("provenance must be a JSON object or string")

    info = _extract_slsa_fields(doc)
    errors: list[str] = []
    warnings: list[str] = []

    if not info["statement_type"].startswith("https://in-toto.io/Statement"):
        warnings.append("Statement _type is not a standard in-toto Statement URI.")
    if "slsa" not in info["predicate_type"].lower() and "provenance" not in info["predicate_type"].lower():
        errors.append("predicateType does not indicate SLSA provenance.")
    if not info["builder_id"]:
        errors.append("Provenance is missing builder.id.")
    if not info["build_type"]:
        warnings.append("Provenance is missing buildType.")
    if not info["subject_digests"]:
        errors.append("Provenance contains no subjects with sha256 digests.")

    if trusted_builders is not None:
        allowed = {str(b).strip() for b in trusted_builders if str(b).strip()}
        if info["builder_id"] not in allowed:
            errors.append(f"Builder '{info['builder_id']}' is not in trusted_builders.")

    if expected_source_repo is not None:
        exp_repo = expected_source_repo.strip().rstrip("/").lower()
        got_repo = info["source_repo"].strip().rstrip("/").lower()
        if not got_repo or not got_repo.startswith(exp_repo):
            errors.append(f"Source repo '{info['source_repo']}' does not match expected '{expected_source_repo}'.")

    digest_mismatches: list[dict[str, str]] = []
    if expected_digests is not None:
        if not isinstance(expected_digests, dict):
            raise ValueError("expected_digests must be an object")
        for raw_name, exp_hash in expected_digests.items():
            name = _normalize_path(raw_name)
            exp_low = str(exp_hash).strip().lower()
            got_low = info["subject_digests"].get(name)
            if got_low is None:
                digest_mismatches.append({"name": name, "reason": "missing_subject", "expected": exp_low, "actual": ""})
            elif not hmac.compare_digest(exp_low, got_low):
                digest_mismatches.append({"name": name, "reason": "digest_mismatch", "expected": exp_low, "actual": got_low})
        if digest_mismatches:
            errors.append(f"{len(digest_mismatches)} subject digest check(s) failed.")

    return {
        "verdict": "pass" if not errors else "fail",
        "schema_version": info["schema_version"],
        "builder_id": info["builder_id"],
        "source_repo": info["source_repo"],
        "subject_count": len(info["subject_digests"]),
        "digest_mismatches": digest_mismatches,
        "errors": errors,
        "warnings": warnings,
    }


def diff_manifests(before: str, after: str) -> dict[str, Any]:
    """Compare two checksum manifests and report added, removed, modified, and unchanged."""
    old_map, old_errs, _ = _parse_manifest(before)
    new_map, new_errs, _ = _parse_manifest(after)
    if old_errs or new_errs:
        raise ValueError("Invalid manifest syntax detected during diff")

    added: list[dict[str, str]] = []
    removed: list[dict[str, str]] = []
    modified: list[dict[str, str]] = []
    unchanged: list[str] = []

    for name in sorted(set(old_map) | set(new_map)):
        if name not in old_map:
            added.append({"name": name, "sha": new_map[name]})
        elif name not in new_map:
            removed.append({"name": name, "sha": old_map[name]})
        elif not hmac.compare_digest(old_map[name], new_map[name]):
            modified.append({"name": name, "before": old_map[name], "after": new_map[name]})
        else:
            unchanged.append(name)

    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "unchanged_count": len(unchanged),
        "summary": {
            "before_total": len(old_map),
            "after_total": len(new_map),
            "added": len(added),
            "removed": len(removed),
            "modified": len(modified),
        },
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "hash_artifacts":
            result = hash_artifacts(args["artifacts"])
        elif tool_name == "generate_checksum_manifest":
            result = generate_checksum_manifest(args["artifacts"], algorithm=str(args.get("algorithm", "sha256")))
        elif tool_name == "verify_checksum_manifest":
            result = verify_checksum_manifest(
                args["manifest"],
                artifacts=args.get("artifacts"),
                digests=args.get("digests"),
                algorithm=args.get("algorithm"),
                allow_extra=bool(args.get("allow_extra", False)),
            )
        elif tool_name == "verify_slsa_provenance":
            result = verify_slsa_provenance(
                args["provenance"],
                expected_digests=args.get("expected_digests"),
                trusted_builders=args.get("trusted_builders"),
                expected_source_repo=args.get("expected_source_repo"),
            )
        elif tool_name == "diff_manifests":
            result = diff_manifests(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline supply-chain hash and SLSA verifier")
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
