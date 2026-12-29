"""Pre-Release Readiness & Version Sync Auditor (release-cut-audit).

Pure Python 3.12 stdlib implementation providing:
- Multi-manifest version extraction and sync checker (JSON, TOML, Python, Changelog, README)
- Stale TODO / FIXME / HACK / XXX / BLOCKER marker scanner
- Changelog release-section readiness validator
- Combined Go/No-Go pre-release gate report builder
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-release-cut-audit"

_SEMVER_CORE = r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?"
_MARKER_RE = r"\b(BLOCKER|FIXME|HACK|TODO|XXX)\b[:\s-]*(.*)$"
_MARKER_SEVERITY = {
    "BLOCKER": "error",
    "FIXME": "warning",
    "HACK": "warning",
    "XXX": "warning",
    "TODO": "info",
}


def _extract_version_from_file(path: str, content: str) -> str | None:
    lower = path.replace("\\", "/").lower()
    base = lower.rsplit("/", 1)[-1]

    if base in {"package.json", "superai-plugin.json"} or base.endswith(".json"):
        try:
            data = json.loads(content)
            if isinstance(data, dict) and isinstance(data.get("version"), str):
                return data["version"].strip().lstrip("v")
        except json.JSONDecodeError:
            m = re.search(rf'"version"\s*:\s*"v?({_SEMVER_CORE})"', content)
            return m.group(1) if m else None
        return None

    if base == "pyproject.toml" or base.endswith(".toml"):
        m = re.search(rf'^\s*version\s*=\s*["\']v?({_SEMVER_CORE})["\']', content, flags=re.MULTILINE)
        return m.group(1) if m else None

    if base.endswith(".py"):
        m = re.search(rf'^\s*__version__\s*=\s*["\']v?({_SEMVER_CORE})["\']', content, flags=re.MULTILINE)
        return m.group(1) if m else None

    if "changelog" in base:
        m = re.search(rf"^##\s+\[?v?({_SEMVER_CORE})\]?", content, flags=re.MULTILINE)
        return m.group(1) if m else None

    if base.startswith("readme"):
        m = re.search(rf"\bv?({_SEMVER_CORE})\b", content)
        return m.group(1) if m else None

    m = re.search(rf'version["\']?\s*[:=]\s*["\']?v?({_SEMVER_CORE})', content, flags=re.IGNORECASE)
    return m.group(1) if m else None


def check_version_sync(
    files: dict[str, str],
    expected_version: str | None = None,
) -> dict[str, Any]:
    """Check version parity across repository manifest and doc files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("'files' must be a non-empty mapping of path -> content.")

    target = expected_version.strip().lstrip("v") if expected_version else None
    extracted: list[dict[str, Any]] = []
    seen_versions: dict[str, list[str]] = {}

    for path in sorted(files):
        ver = _extract_version_from_file(path, str(files[path]))
        extracted.append({"path": path, "version": ver})
        if ver:
            seen_versions.setdefault(ver, []).append(path)

    if target is None and seen_versions:
        target = max(seen_versions.items(), key=lambda kv: (len(kv[1]), kv[0]))[0]

    mismatches: list[dict[str, Any]] = []
    missing: list[str] = []
    for item in extracted:
        if item["version"] is None:
            missing.append(item["path"])
        elif target and item["version"] != target:
            mismatches.append(
                {
                    "path": item["path"],
                    "found": item["version"],
                    "expected": target,
                }
            )

    in_sync = len(mismatches) == 0 and (len(seen_versions) <= 1) and bool(target)
    return {
        "expected_version": target,
        "in_sync": in_sync,
        "versions_found": seen_versions,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "missing_version_files": missing,
        "files": extracted,
    }


def scan_stale_markers(
    files: dict[str, str],
    fail_on_markers: list[str] | None = None,
) -> dict[str, Any]:
    """Scan file contents for TODO, FIXME, HACK, XXX, and BLOCKER markers."""
    if not isinstance(files, dict):
        raise ValueError("'files' must be a mapping of path -> content.")

    fail_set = {m.upper() for m in (fail_on_markers or ["BLOCKER"])}
    findings: list[dict[str, Any]] = []
    counts = {"BLOCKER": 0, "FIXME": 0, "HACK": 0, "XXX": 0, "TODO": 0}

    for path in sorted(files):
        lines = str(files[path]).replace("\r\n", "\n").split("\n")
        for line_no, line in enumerate(lines, start=1):
            m = re.search(_MARKER_RE, line)
            if not m:
                continue
            tag = m.group(1)
            counts[tag] = counts.get(tag, 0) + 1
            severity = "error" if tag in fail_set else _MARKER_SEVERITY.get(tag, "info")
            findings.append(
                {
                    "path": path,
                    "line": line_no,
                    "tag": tag,
                    "severity": severity,
                    "note": m.group(2).strip()[:120],
                }
            )

    blocking_count = sum(1 for f in findings if f["severity"] == "error")
    return {
        "total_markers": len(findings),
        "blocking_markers": blocking_count,
        "tag_counts": counts,
        "findings": findings,
    }


def audit_changelog_entry(changelog_text: str, target_version: str) -> dict[str, Any]:
    """Verify CHANGELOG.md contains a dated, non-empty entry for target_version."""
    if not isinstance(changelog_text, str):
        raise ValueError("'changelog_text' must be a string.")
    clean_ver = target_version.strip().lstrip("v")
    if not clean_ver:
        raise ValueError("'target_version' must be non-empty.")

    lines = changelog_text.replace("\r\n", "\n").split("\n")
    pattern = rf"^##\s+\[?v?{re.escape(clean_ver)}\]?(?:\s*[-–]\s*(\d{{4}}-\d{{2}}-\d{{2}}))?"
    start_idx: int | None = None
    release_date: str | None = None

    for idx, line in enumerate(lines):
        m = re.match(pattern, line.strip())
        if m:
            start_idx = idx
            release_date = m.group(1)
            break

    if start_idx is None:
        return {
            "version": clean_ver,
            "found": False,
            "has_date": False,
            "release_date": None,
            "entry_lines": 0,
            "ready": False,
            "issues": [f"No changelog heading found for version '{clean_ver}'."],
        }

    body_lines: list[str] = []
    for line in lines[start_idx + 1 :]:
        if line.strip().startswith("## "):
            break
        if line.strip():
            body_lines.append(line.strip())

    issues: list[str] = []
    if not release_date:
        issues.append("Release heading is missing an ISO date (YYYY-MM-DD).")
    if not body_lines:
        issues.append("Changelog section for this version is empty.")

    return {
        "version": clean_ver,
        "found": True,
        "has_date": release_date is not None,
        "release_date": release_date,
        "entry_lines": len(body_lines),
        "ready": not issues,
        "issues": issues,
    }


def evaluate_release_gate(
    files: dict[str, str],
    target_version: str,
    fail_on_markers: list[str] | None = None,
) -> dict[str, Any]:
    """Run version sync, changelog readiness, and marker scans to emit a go/no-go gate report."""
    sync = check_version_sync(files, expected_version=target_version)
    markers = scan_stale_markers(files, fail_on_markers=fail_on_markers)

    changelog_key = next((k for k in sorted(files) if "changelog" in k.lower()), None)
    changelog = (
        audit_changelog_entry(files[changelog_key], target_version)
        if changelog_key is not None
        else {
            "version": target_version.strip().lstrip("v"),
            "found": False,
            "has_date": False,
            "release_date": None,
            "entry_lines": 0,
            "ready": False,
            "issues": ["CHANGELOG file not provided."],
        }
    )

    blockers: list[str] = []
    if not sync["in_sync"]:
        blockers.append(f"Version mismatch in {sync['mismatch_count']} file(s).")
    if not changelog["ready"]:
        blockers.append(f"Changelog not ready: {'; '.join(changelog['issues'])}")
    if markers["blocking_markers"] > 0:
        blockers.append(f"{markers['blocking_markers']} blocking marker(s) found.")

    decision = "go" if not blockers else "no-go"
    md_lines = [
        f"## Release Cut Gate: `v{target_version.strip().lstrip('v')}` — `{decision.upper()}`",
        "",
        f"- **Version Sync**: `{'PASS' if sync['in_sync'] else 'FAIL'}` ({sync['mismatch_count']} mismatch(es))",
        f"- **Changelog**: `{'PASS' if changelog['ready'] else 'FAIL'}`",
        f"- **Markers**: {markers['total_markers']} total ({markers['blocking_markers']} blocking)",
    ]
    if blockers:
        md_lines.extend(["", "### Blockers"])
        for blk in blockers:
            md_lines.append(f"- {blk}")

    return {
        "target_version": target_version.strip().lstrip("v"),
        "decision": decision,
        "go": decision == "go",
        "blockers": blockers,
        "version_sync": sync,
        "changelog": changelog,
        "markers": markers,
        "markdown": "\n".join(md_lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_version_sync",
        "description": "Check version parity across pyproject.toml, package.json, plugin manifests, and docs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "expected_version": {"type": ["string", "null"]},
            },
            "required": ["files"],
        },
    },
    {
        "name": "scan_stale_markers",
        "description": "Scan files for stale TODO, FIXME, HACK, XXX, and BLOCKER markers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "fail_on_markers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "audit_changelog_entry",
        "description": "Verify CHANGELOG.md has a dated non-empty section for the target version.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelog_text": {"type": "string"},
                "target_version": {"type": "string"},
            },
            "required": ["changelog_text", "target_version"],
        },
    },
    {
        "name": "evaluate_release_gate",
        "description": "Run version sync, changelog, and marker audits to emit a go/no-go gate report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "target_version": {"type": "string"},
                "fail_on_markers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["files", "target_version"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "check_version_sync":
        return check_version_sync(
            files=args["files"],
            expected_version=args.get("expected_version"),
        )
    if name == "scan_stale_markers":
        return scan_stale_markers(
            files=args["files"],
            fail_on_markers=args.get("fail_on_markers"),
        )
    if name == "audit_changelog_entry":
        return audit_changelog_entry(
            changelog_text=args["changelog_text"],
            target_version=args["target_version"],
        )
    if name == "evaluate_release_gate":
        return evaluate_release_gate(
            files=args["files"],
            target_version=args["target_version"],
            fail_on_markers=args.get("fail_on_markers"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Pre-Release Readiness & Version Sync Auditor MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
