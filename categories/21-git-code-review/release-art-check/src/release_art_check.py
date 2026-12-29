"""Release artifact checksum, manifest, and SBOM license gate checker (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-release-art-check"

COMMON_SPDX_ALLOWLIST = {
    "MIT",
    "Apache-2.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "ISC",
    "MPL-2.0",
    "CC0-1.0",
    "Unlicense",
    "PSF-2.0",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_release_manifest",
        "description": "Validate release artifacts for SHA-256 format, version parity, duplicates, size, and required platforms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_version": {"type": "string"},
                "artifacts": {"type": "array", "items": {"type": "object"}},
                "required_platforms": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["expected_version", "artifacts"],
        },
    },
    {
        "name": "parse_checksums_text",
        "description": "Parse SHA256SUMS-style text lines and detect malformed digests or duplicate filenames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "checksums_text": {"type": "string"},
            },
            "required": ["checksums_text"],
        },
    },
    {
        "name": "audit_sbom_licenses",
        "description": "Audit SBOM component records for missing, unknown, or disallowed SPDX license identifiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "allowed_licenses": {"type": "array", "items": {"type": "string"}},
                "denied_licenses": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["components"],
        },
    },
    {
        "name": "render_release_gate_md",
        "description": "Render a Markdown release artifact & SBOM gate report with GO/NO_GO verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_version": {"type": "string"},
                "artifacts": {"type": "array", "items": {"type": "object"}},
                "required_platforms": {"type": "array", "items": {"type": "string"}},
                "components": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["expected_version", "artifacts"],
        },
    },
]


def _is_valid_sha256(digest: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F]{64}", str(digest).strip()))


def _norm_ver(ver: str) -> str:
    cleaned = str(ver).strip()
    return cleaned[1:] if cleaned.startswith("v") else cleaned


def verify_release_manifest(
    expected_version: str,
    artifacts: list[dict[str, Any]],
    required_platforms: list[str] | None = None,
) -> dict[str, Any]:
    """Validate release artifact metadata against integrity and platform coverage gates."""
    exp_ver = _norm_ver(expected_version)
    if not exp_ver:
        raise ValueError("'expected_version' must be non-empty.")
    if not isinstance(artifacts, list):
        raise ValueError("'artifacts' must be a list of artifact objects.")

    findings: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    seen_platforms: set[str] = set()

    if not artifacts:
        findings.append(
            {
                "rule": "empty_release",
                "severity": "high",
                "target": "<release>",
                "message": "Release manifest contains zero artifacts.",
            }
        )

    for idx, raw in enumerate(artifacts):
        if not isinstance(raw, dict):
            raise ValueError("Each artifact entry must be a JSON object.")
        name = str(raw.get("name", "")).strip()
        if not name:
            findings.append(
                {
                    "rule": "missing_filename",
                    "severity": "high",
                    "target": f"index:{idx}",
                    "message": "Artifact entry is missing a filename.",
                }
            )
            continue

        if name in seen_names:
            findings.append(
                {
                    "rule": "duplicate_filename",
                    "severity": "high",
                    "target": name,
                    "message": f"Duplicate artifact filename '{name}'.",
                }
            )
        seen_names.add(name)

        digest = str(raw.get("sha256", "")).strip()
        if not digest:
            findings.append(
                {
                    "rule": "missing_checksum",
                    "severity": "high",
                    "target": name,
                    "message": f"Artifact '{name}' is missing a sha256 digest.",
                }
            )
        elif not _is_valid_sha256(digest):
            findings.append(
                {
                    "rule": "invalid_sha256",
                    "severity": "high",
                    "target": name,
                    "message": f"Artifact '{name}' has a malformed SHA-256 digest.",
                }
            )

        art_ver = _norm_ver(str(raw.get("version", "")))
        if art_ver and art_ver != exp_ver:
            findings.append(
                {
                    "rule": "version_mismatch",
                    "severity": "high",
                    "target": name,
                    "message": f"Artifact '{name}' version '{art_ver}' does not match expected '{exp_ver}'.",
                }
            )
        elif not art_ver:
            findings.append(
                {
                    "rule": "missing_version",
                    "severity": "medium",
                    "target": name,
                    "message": f"Artifact '{name}' omits an explicit version field.",
                }
            )

        if "size_bytes" in raw:
            size = int(raw["size_bytes"])
            if size <= 0:
                findings.append(
                    {
                        "rule": "empty_artifact",
                        "severity": "high",
                        "target": name,
                        "message": f"Artifact '{name}' has non-positive size ({size} bytes).",
                    }
                )

        platform = str(raw.get("platform", "")).strip().lower()
        if platform:
            seen_platforms.add(platform)

    missing_platforms: list[str] = []
    if required_platforms:
        for req in required_platforms:
            clean_req = str(req).strip().lower()
            if clean_req and clean_req not in seen_platforms:
                missing_platforms.append(clean_req)
                findings.append(
                    {
                        "rule": "missing_platform",
                        "severity": "high",
                        "target": clean_req,
                        "message": f"Required target platform '{clean_req}' is missing from release artifacts.",
                    }
                )

    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "expected_version": expected_version,
        "artifact_count": len(artifacts),
        "platforms_present": sorted(seen_platforms),
        "missing_platforms": missing_platforms,
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def parse_checksums_text(checksums_text: str) -> dict[str, Any]:
    """Parse SHA256SUMS lines into structured digest entries."""
    if not isinstance(checksums_text, str):
        raise ValueError("'checksums_text' must be a string.")
    entries: list[dict[str, str]] = []
    errors: list[dict[str, Any]] = []
    seen_files: set[str] = set()

    for line_no, raw_line in enumerate(checksums_text.splitlines(), 1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^([0-9A-Za-z]+)\s+\*?(.+)$", stripped)
        if not match:
            errors.append({"line": line_no, "rule": "malformed_line", "message": f"Cannot parse line {line_no}."})
            continue
        digest, fname = match.group(1), match.group(2).strip()
        if not _is_valid_sha256(digest):
            errors.append({"line": line_no, "rule": "invalid_sha256", "message": f"Invalid SHA-256 digest for '{fname}'."})
            continue
        if fname in seen_files:
            errors.append({"line": line_no, "rule": "duplicate_filename", "message": f"Duplicate entry for '{fname}'."})
            continue
        seen_files.add(fname)
        entries.append({"filename": fname, "sha256": digest.lower()})

    return {
        "entry_count": len(entries),
        "error_count": len(errors),
        "valid": len(errors) == 0,
        "entries": entries,
        "errors": errors,
    }


def audit_sbom_licenses(
    components: list[dict[str, Any]],
    allowed_licenses: list[str] | None = None,
    denied_licenses: list[str] | None = None,
) -> dict[str, Any]:
    """Check SBOM component licenses against allow/deny SPDX sets."""
    if not isinstance(components, list):
        raise ValueError("'components' must be a list of component objects.")
    allowed = {str(x).strip() for x in (allowed_licenses if allowed_licenses is not None else COMMON_SPDX_ALLOWLIST) if str(x).strip()}
    denied = {str(x).strip() for x in (denied_licenses or ["GPL-3.0-only", "AGPL-3.0-only"]) if str(x).strip()}

    findings: list[dict[str, Any]] = []
    license_counts: Counter[str] = Counter()

    for raw in components:
        if not isinstance(raw, dict):
            raise ValueError("Each component entry must be a JSON object.")
        cname = str(raw.get("name", "unknown")).strip() or "unknown"
        lic = str(raw.get("license", raw.get("spdx", ""))).strip()
        if not lic:
            license_counts["<missing>"] += 1
            findings.append(
                {
                    "component": cname,
                    "license": "",
                    "rule": "missing_license",
                    "severity": "high",
                    "message": f"Component '{cname}' omits an SPDX license identifier.",
                }
            )
            continue
        license_counts[lic] += 1
        if lic in denied:
            findings.append(
                {
                    "component": cname,
                    "license": lic,
                    "rule": "denied_license",
                    "severity": "high",
                    "message": f"Component '{cname}' uses denied license '{lic}'.",
                }
            )
        elif lic not in allowed:
            findings.append(
                {
                    "component": cname,
                    "license": lic,
                    "rule": "unlisted_license",
                    "severity": "medium",
                    "message": f"Component '{cname}' uses license '{lic}' outside allowlist.",
                }
            )

    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "component_count": len(components),
        "finding_count": len(findings),
        "license_distribution": dict(license_counts),
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def render_release_gate_md(
    expected_version: str,
    artifacts: list[dict[str, Any]],
    required_platforms: list[str] | None = None,
    components: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a Markdown GO/NO_GO release gate report."""
    manifest = verify_release_manifest(expected_version, artifacts, required_platforms=required_platforms)
    sbom = audit_sbom_licenses(components) if components is not None else None
    overall_pass = manifest["passed"] and (sbom["passed"] if sbom else True)
    verdict = "GO" if overall_pass else "NO_GO"

    lines = [
        f"# Release Gate Report: {expected_version}",
        "",
        f"- Verdict: **{verdict}**",
        f"- Artifacts verified: **{manifest['artifact_count']}** (high={manifest['severity_counts']['high']}, medium={manifest['severity_counts']['medium']})",
        f"- Platforms present: {', '.join(f'`{p}`' for p in manifest['platforms_present']) or 'None'}",
        "",
    ]
    if manifest["findings"]:
        lines.append("## Artifact Findings / 产物检查问题")
        lines.append("")
        lines.append("| Severity | Rule | Target | Message |")
        lines.append("| --- | --- | --- | --- |")
        for item in manifest["findings"]:
            lines.append(f"| {item['severity']} | {item['rule']} | `{item['target']}` | {item['message']} |")
        lines.append("")

    if sbom is not None:
        lines.append("## SBOM License Audit / 许可证合规")
        lines.append("")
        lines.append(f"- Components scanned: **{sbom['component_count']}** | Passed: **{sbom['passed']}**")
        if sbom["findings"]:
            for item in sbom["findings"]:
                lines.append(f"- **{item['severity']}** `{item['component']}` ({item['rule']}): {item['message']}")

    return {
        "expected_version": expected_version,
        "verdict": verdict,
        "passed": overall_pass,
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for release-art-check."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "verify_release_manifest":
        return verify_release_manifest(
            expected_version=str(args.get("expected_version", "")),
            artifacts=args.get("artifacts", []),
            required_platforms=args.get("required_platforms"),
        )
    if name == "parse_checksums_text":
        return parse_checksums_text(checksums_text=args.get("checksums_text", ""))
    if name == "audit_sbom_licenses":
        return audit_sbom_licenses(
            components=args.get("components", []),
            allowed_licenses=args.get("allowed_licenses"),
            denied_licenses=args.get("denied_licenses"),
        )
    if name == "render_release_gate_md":
        return render_release_gate_md(
            expected_version=str(args.get("expected_version", "")),
            artifacts=args.get("artifacts", []),
            required_platforms=args.get("required_platforms"),
            components=args.get("components"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="release_art_check", description="Release artifact & SBOM gate CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
