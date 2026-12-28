"""Declarative iOS/Android mobile release gate and checklist auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-release-qa"

_SEMVER_PATTERN = r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$"
_PLACEHOLDER_MARKERS = ("tbd", "todo", "fixme", "lorem ipsum", "placeholder")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_release_gate",
        "description": "Evaluate a mobile release manifest against go/no-go quality and store gates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object", "description": "Candidate release manifest."},
                "previous": {"type": "object", "description": "Previous shipped release manifest."},
                "policy": {"type": "object", "description": "Optional gate thresholds."},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "compare_changelog_parity",
        "description": "Check localized release notes for missing locales, placeholders, and parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelogs": {"type": "object"},
                "required_locales": {"type": "array", "items": {"type": "string"}},
                "max_chars": {"type": "integer"},
            },
            "required": ["changelogs"],
        },
    },
    {
        "name": "validate_version_bump",
        "description": "Verify SemVer version progression and build-code monotonicity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prev_version": {"type": "string"},
                "next_version": {"type": "string"},
                "prev_build": {"type": "integer"},
                "next_build": {"type": "integer"},
                "expected_bump": {"type": "string", "enum": ["any", "major", "minor", "patch"]},
            },
            "required": ["prev_version", "next_version", "prev_build", "next_build"],
        },
    },
    {
        "name": "render_release_checklist",
        "description": "Render a Markdown go/no-go release sign-off checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "previous": {"type": "object"},
                "policy": {"type": "object"},
            },
            "required": ["manifest"],
        },
    },
]


def _parse_semver(version: str) -> tuple[int, int, int, str]:
    if not isinstance(version, str):
        raise ValueError("version must be a string")
    match = re.match(_SEMVER_PATTERN, version.strip())
    if not match:
        raise ValueError(f"Invalid SemVer string: {version}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), match.group(4) or ""


def validate_version_bump(
    prev_version: str,
    next_version: str,
    prev_build: int,
    next_build: int,
    expected_bump: str = "any",
) -> dict[str, Any]:
    """Validate SemVer advancement and strict build-code monotonicity."""
    if expected_bump not in {"any", "major", "minor", "patch"}:
        raise ValueError("expected_bump must be any, major, minor, or patch")
    if isinstance(prev_build, bool) or not isinstance(prev_build, int) or prev_build < 0:
        raise ValueError("prev_build must be a non-negative integer")
    if isinstance(next_build, bool) or not isinstance(next_build, int) or next_build <= 0:
        raise ValueError("next_build must be a positive integer")

    pmaj, pmin, ppat, ppre = _parse_semver(prev_version)
    nmaj, nmin, npat, npre = _parse_semver(next_version)

    issues: list[str] = []
    if next_build <= prev_build:
        issues.append(f"Build code {next_build} must exceed previous build code {prev_build}.")

    prev_tuple = (pmaj, pmin, ppat)
    next_tuple = (nmaj, nmin, npat)
    detected_bump = "none"
    if next_tuple < prev_tuple:
        issues.append(f"Version {next_version} regresses below {prev_version}.")
        detected_bump = "regression"
    elif nmaj > pmaj:
        detected_bump = "major"
        if nmin != 0 or npat != 0:
            issues.append("Major bump should reset minor and patch numbers to 0.")
    elif nmin > pmin:
        detected_bump = "minor"
        if npat != 0:
            issues.append("Minor bump should reset patch number to 0.")
    elif npat > ppat:
        detected_bump = "patch"
    elif ppre and not npre:
        detected_bump = "finalize_prerelease"
    else:
        issues.append("Version string did not advance beyond previous release.")

    if expected_bump != "any" and detected_bump != expected_bump:
        issues.append(f"Expected {expected_bump} bump, detected {detected_bump}.")

    if npre:
        issues.append("Candidate version includes a prerelease tag; confirm store channel.")

    return {
        "plugin_id": PLUGIN_ID,
        "valid": len(issues) == 0,
        "detected_bump": detected_bump,
        "build_delta": next_build - prev_build,
        "is_prerelease": bool(npre),
        "issues": issues,
    }


def _bullet_count(text: str) -> int:
    count = 0
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("-", "*", "•")) or re.match(r"^\d+\.", stripped):
            count += 1
    return count


def compare_changelog_parity(
    changelogs: dict[str, str],
    required_locales: list[str] | None = None,
    max_chars: int = 500,
) -> dict[str, Any]:
    """Check multi-locale release notes for completeness, placeholders, and alignment."""
    if not isinstance(changelogs, dict):
        raise ValueError("changelogs must be a mapping of locale -> text")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or max_chars < 20:
        raise ValueError("max_chars must be an integer >= 20")

    req = [str(x).strip() for x in (required_locales or ["en", "zh"]) if str(x).strip()]
    findings: list[dict[str, str]] = []
    stats: dict[str, dict[str, Any]] = {}
    bullet_counts: dict[str, int] = {}

    for loc in req:
        raw = changelogs.get(loc)
        if not isinstance(raw, str) or not raw.strip():
            findings.append({"code": "CLG-001", "severity": "blocker", "locale": loc, "message": "Missing release notes."})

    for loc, raw in sorted(changelogs.items()):
        text = str(raw).strip() if raw is not None else ""
        low = text.lower()
        length = len(text)
        bullets = _bullet_count(text)
        bullet_counts[loc] = bullets
        hit_markers = [m for m in _PLACEHOLDER_MARKERS if m in low]
        stats[loc] = {"chars": length, "bullets": bullets, "placeholders": hit_markers}

        if not text:
            findings.append({"code": "CLG-002", "severity": "blocker", "locale": loc, "message": "Empty changelog text."})
            continue
        if length > max_chars:
            findings.append({
                "code": "CLG-003",
                "severity": "blocker",
                "locale": loc,
                "message": f"Length {length} exceeds max_chars {max_chars}.",
            })
        if hit_markers:
            findings.append({
                "code": "CLG-004",
                "severity": "blocker",
                "locale": loc,
                "message": f"Draft marker(s) found: {', '.join(hit_markers)}.",
            })

    non_zero_bullets = {k: v for k, v in bullet_counts.items() if v > 0}
    if len(set(non_zero_bullets.values())) > 1:
        findings.append({
            "code": "CLG-005",
            "severity": "warning",
            "locale": "all",
            "message": f"Bullet counts differ across locales: {non_zero_bullets}.",
        })

    blockers = sum(1 for f in findings if f["severity"] == "blocker")
    return {
        "plugin_id": PLUGIN_ID,
        "parity_ok": blockers == 0,
        "blocker_count": blockers,
        "warning_count": len(findings) - blockers,
        "locale_stats": stats,
        "findings": findings,
    }


def _record_check(checks: list[dict[str, Any]], code: str, title: str, status: str, detail: str) -> None:
    checks.append({"code": code, "title": title, "status": status, "detail": detail})


def evaluate_release_gate(
    manifest: dict[str, Any],
    previous: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all release readiness gates and emit go, conditional_go, or no_go."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    pol = policy or {}
    platform = str(manifest.get("platform") or "").strip().lower()
    if platform not in {"ios", "android"}:
        raise ValueError("manifest.platform must be 'ios' or 'android'")

    checks: list[dict[str, Any]] = []
    min_android_sdk = int(pol.get("min_android_sdk", 24))
    target_android_sdk = int(pol.get("target_android_sdk", 34))
    min_ios_major = float(pol.get("min_ios_version", 15.0))
    max_binary_mb = float(pol.get("max_binary_mb", 150.0))
    max_rollout_pct = float(pol.get("max_initial_rollout_pct", 25.0))
    required_locales = pol.get("required_locales", ["en", "zh"])
    required_privacy = pol.get("required_privacy_keys", ["camera", "tracking"] if platform == "ios" else ["data_safety"])

    version = str(manifest.get("version") or "")
    build = int(manifest.get("build_number", 0))
    try:
        _parse_semver(version)
        _record_check(checks, "REL-001", "SemVer format", "pass", f"Version {version} valid.")
    except ValueError as exc:
        _record_check(checks, "REL-001", "SemVer format", "blocker", str(exc))

    if previous and isinstance(previous, dict):
        try:
            vb = validate_version_bump(
                str(previous.get("version") or "0.0.0"),
                version,
                int(previous.get("build_number", 0)),
                build,
            )
            if vb["valid"]:
                _record_check(checks, "REL-002", "Monotonic version/build", "pass", f"Bump={vb['detected_bump']}, +{vb['build_delta']} build.")
            else:
                _record_check(checks, "REL-002", "Monotonic version/build", "blocker", "; ".join(vb["issues"]))
        except ValueError as exc:
            _record_check(checks, "REL-002", "Monotonic version/build", "blocker", str(exc))
    else:
        status = "pass" if build > 0 else "blocker"
        _record_check(checks, "REL-002", "Initial build number", status, f"build_number={build}.")

    if platform == "android":
        min_sdk = int(manifest.get("min_sdk", 0))
        tgt_sdk = int(manifest.get("target_sdk", 0))
        if min_sdk < min_android_sdk:
            _record_check(checks, "REL-003", "Android minSdk", "warning", f"min_sdk {min_sdk} < floor {min_android_sdk}.")
        else:
            _record_check(checks, "REL-003", "Android minSdk", "pass", f"min_sdk={min_sdk}.")
        if tgt_sdk < target_android_sdk:
            _record_check(checks, "REL-004", "Android targetSdk", "blocker", f"target_sdk {tgt_sdk} < required {target_android_sdk}.")
        else:
            _record_check(checks, "REL-004", "Android targetSdk", "pass", f"target_sdk={tgt_sdk}.")
    else:
        ios_min = float(manifest.get("min_os_version", 0.0))
        if ios_min < min_ios_major:
            _record_check(checks, "REL-003", "iOS deployment target", "warning", f"min_os_version {ios_min} < {min_ios_major}.")
        else:
            _record_check(checks, "REL-003", "iOS deployment target", "pass", f"min_os_version={ios_min}.")

    signed = bool(manifest.get("signed", False))
    _record_check(checks, "REL-005", "Artifact signing", "pass" if signed else "blocker", "Signed binary verified." if signed else "Binary is unsigned.")

    size_mb = float(manifest.get("binary_size_mb", 0.0))
    if size_mb <= 0:
        _record_check(checks, "REL-006", "Binary size budget", "warning", "binary_size_mb not provided.")
    elif size_mb > max_binary_mb:
        _record_check(checks, "REL-006", "Binary size budget", "warning", f"{size_mb:.1f} MB exceeds budget {max_binary_mb:.1f} MB.")
    else:
        _record_check(checks, "REL-006", "Binary size budget", "pass", f"{size_mb:.1f} MB <= {max_binary_mb:.1f} MB.")

    privacy_map = manifest.get("privacy_declarations") or {}
    if not isinstance(privacy_map, dict):
        privacy_map = {}
    missing_priv = [k for k in required_privacy if not str(privacy_map.get(k) or "").strip()]
    if missing_priv:
        _record_check(checks, "REL-007", "Privacy strings", "blocker", f"Missing declarations: {', '.join(missing_priv)}.")
    else:
        _record_check(checks, "REL-007", "Privacy strings", "pass", "All required privacy declarations populated.")

    rollout = float(manifest.get("rollout_pct", 0.0))
    if rollout <= 0 or rollout > 100:
        _record_check(checks, "REL-008", "Staged rollout", "blocker", f"Invalid rollout_pct={rollout}.")
    elif rollout > max_rollout_pct:
        _record_check(checks, "REL-008", "Staged rollout", "warning", f"Initial rollout {rollout:.1f}% exceeds cap {max_rollout_pct:.1f}%.")
    else:
        _record_check(checks, "REL-008", "Staged rollout", "pass", f"Initial rollout={rollout:.1f}%.")

    changelogs = manifest.get("changelogs") or {}
    clg = compare_changelog_parity(changelogs, required_locales=required_locales)
    if clg["parity_ok"] and clg["warning_count"] == 0:
        _record_check(checks, "REL-009", "Changelog parity", "pass", "All required locales aligned.")
    elif clg["parity_ok"]:
        _record_check(checks, "REL-009", "Changelog parity", "warning", f"{clg['warning_count']} parity warning(s).")
    else:
        _record_check(checks, "REL-009", "Changelog parity", "blocker", f"{clg['blocker_count']} changelog blocker(s).")

    blockers = [c for c in checks if c["status"] == "blocker"]
    warnings = [c for c in checks if c["status"] == "warning"]
    decision = "no_go" if blockers else ("conditional_go" if warnings else "go")
    score = max(0, 100 - len(blockers) * 25 - len(warnings) * 8)

    return {
        "plugin_id": PLUGIN_ID,
        "platform": platform,
        "version": version,
        "build_number": build,
        "decision": decision,
        "readiness_score": score,
        "blocker_count": len(blockers),
        "warning_count": len(warnings),
        "checks": checks,
    }


def render_release_checklist(
    manifest: dict[str, Any],
    previous: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce a Markdown sign-off checklist from a release gate evaluation."""
    report = evaluate_release_gate(manifest=manifest, previous=previous, policy=policy)
    lines = [
        f"# Release Gate Checklist: {report['platform'].upper()} {report['version']} ({report['build_number']})",
        f"- **Decision**: `{report['decision'].upper()}`",
        f"- **Score**: `{report['readiness_score']}/100` (blockers: {report['blocker_count']}, warnings: {report['warning_count']})",
        "",
        "| Done | Code | Gate | Status | Detail |",
        "| :---: | --- | --- | --- | --- |",
    ]
    for chk in report["checks"]:
        mark = "x" if chk["status"] == "pass" else " "
        lines.append(f"| [{mark}] | {chk['code']} | {chk['title']} | {chk['status']} | {chk['detail']} |")
    return {
        "plugin_id": PLUGIN_ID,
        "decision": report["decision"],
        "readiness_score": report["readiness_score"],
        "checklist_markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-release-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "evaluate_release_gate":
        return evaluate_release_gate(**args)
    if name == "compare_changelog_parity":
        return compare_changelog_parity(**args)
    if name == "validate_version_bump":
        return validate_version_bump(**args)
    if name == "render_release_checklist":
        return render_release_checklist(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile release gate and checklist validator.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
