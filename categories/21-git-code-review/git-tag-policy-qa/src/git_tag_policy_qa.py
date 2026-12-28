"""Release Tag, Signing & SemVer Hygiene QA (git-tag-policy-qa).

Pure Python 3.12 stdlib implementation providing:
- SemVer tag naming and prefix compliance auditing
- Monotonic ordering and duplicate-version detection
- Annotated/signed tag and release-notes gate checks
- Version gap / stale prerelease detector and branch parity auditor
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-git-tag-policy-qa"

_SEMVER_BODY = r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"


def _parse_tag_version(name: str, required_prefix: str = "v") -> tuple[bool, tuple[int, int, int, int, str] | None, str]:
    clean = name.strip()
    if required_prefix and not clean.startswith(required_prefix):
        return False, None, f"Tag '{clean}' missing required prefix '{required_prefix}'."
    body = clean[len(required_prefix) :] if required_prefix else clean
    m = re.fullmatch(_SEMVER_BODY, body)
    if not m:
        return False, None, f"Tag '{clean}' does not conform to SemVer."
    maj = int(m.group(1))
    min_v = int(m.group(2))
    pat = int(m.group(3))
    pre = m.group(4) or ""
    stable = 0 if pre else 1
    return True, (maj, min_v, pat, stable, pre), ""


def _normalize_tags(tags: list[str | dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(tags, list) or not tags:
        raise ValueError("'tags' must be a non-empty list of tag strings or objects.")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(tags):
        if isinstance(raw, str):
            norm.append(
                {
                    "name": raw.strip(),
                    "annotated": True,
                    "signed": False,
                    "has_notes": True,
                    "branch": "main",
                    "order": idx,
                }
            )
        elif isinstance(raw, dict):
            name = str(raw.get("name", "")).strip()
            if not name:
                raise ValueError(f"Tag entry at index {idx} is missing 'name'.")
            norm.append(
                {
                    "name": name,
                    "annotated": bool(raw.get("annotated", True)),
                    "signed": bool(raw.get("signed", False)),
                    "has_notes": bool(raw.get("has_notes", True)),
                    "branch": str(raw.get("branch") or "main").strip(),
                    "order": idx,
                }
            )
        else:
            raise ValueError(f"Tag entry at index {idx} must be a string or object.")
    return norm


def audit_tag_history(
    tags: list[str | dict[str, Any]],
    required_prefix: str = "v",
    require_annotated: bool = True,
    require_signed: bool = False,
    require_notes: bool = True,
) -> dict[str, Any]:
    """Audit chronological release tags for SemVer, signing, annotation, and monotonic order."""
    norm = _normalize_tags(tags)
    findings: list[dict[str, str]] = []
    parsed_entries: list[tuple[dict[str, Any], tuple[int, int, int, int, str]]] = []
    seen_names: set[str] = set()

    for entry in norm:
        name = entry["name"]
        if name in seen_names:
            findings.append({"tag": name, "rule": "duplicate_tag", "severity": "error", "detail": f"Duplicate tag '{name}'."})
            continue
        seen_names.add(name)

        ok, ver, err = _parse_tag_version(name, required_prefix=required_prefix)
        if not ok or ver is None:
            findings.append({"tag": name, "rule": "invalid_semver", "severity": "error", "detail": err})
            continue
        parsed_entries.append((entry, ver))

        if require_annotated and not entry["annotated"]:
            findings.append({"tag": name, "rule": "lightweight_tag", "severity": "warning", "detail": "Release tag should be annotated (-a)."})
        if require_signed and not entry["signed"]:
            findings.append({"tag": name, "rule": "unsigned_tag", "severity": "error", "detail": "Release tag is missing cryptographic signature."})
        if require_notes and not entry["has_notes"]:
            findings.append({"tag": name, "rule": "missing_release_notes", "severity": "warning", "detail": "Release tag has no associated release notes."})

    prev_ver: tuple[int, int, int, int, str] | None = None
    prev_name = ""
    for entry, ver in parsed_entries:
        if prev_ver is not None and ver <= prev_ver:
            findings.append(
                {
                    "tag": entry["name"],
                    "rule": "non_monotonic_order",
                    "severity": "error",
                    "detail": f"Tag '{entry['name']}' is not strictly newer than '{prev_name}'.",
                }
            )
        prev_ver = ver
        prev_name = entry["name"]

    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "tag_count": len(norm),
        "valid_semver_count": len(parsed_entries),
        "passed": err_count == 0,
        "error_count": err_count,
        "warning_count": warn_count,
        "findings": findings,
    }


def detect_version_gaps(
    tags: list[str | dict[str, Any]],
    required_prefix: str = "v",
) -> dict[str, Any]:
    """Detect skipped major/minor jumps and stale prereleases never graduated to stable."""
    norm = _normalize_tags(tags)
    stables: list[tuple[str, tuple[int, int, int]]] = []
    pre_cores: dict[tuple[int, int, int], list[str]] = {}
    stable_cores: set[tuple[int, int, int]] = set()

    for entry in norm:
        ok, ver, _ = _parse_tag_version(entry["name"], required_prefix=required_prefix)
        if not ok or ver is None:
            continue
        core = (ver[0], ver[1], ver[2])
        if ver[3] == 1:
            stables.append((entry["name"], core))
            stable_cores.add(core)
        else:
            pre_cores.setdefault(core, []).append(entry["name"])

    stables.sort(key=lambda item: item[1])
    gaps: list[dict[str, str]] = []
    for i in range(1, len(stables)):
        prev_name, (pm, pn, pp) = stables[i - 1]
        cur_name, (cm, cn, cp) = stables[i]
        if cm - pm > 1:
            gaps.append({"from": prev_name, "to": cur_name, "kind": "major_gap", "detail": f"Skipped major version between {prev_name} and {cur_name}."})
        elif cm == pm and cn - pn > 1:
            gaps.append({"from": prev_name, "to": cur_name, "kind": "minor_gap", "detail": f"Skipped minor version between {prev_name} and {cur_name}."})

    stray_prereleases: list[dict[str, Any]] = []
    for core, names in sorted(pre_cores.items()):
        if core not in stable_cores:
            stray_prereleases.append(
                {
                    "core_version": f"{core[0]}.{core[1]}.{core[2]}",
                    "tags": names,
                }
            )

    return {
        "stable_count": len(stables),
        "gap_count": len(gaps),
        "stray_prerelease_count": len(stray_prereleases),
        "gaps": gaps,
        "stray_prereleases": stray_prereleases,
    }


def check_release_branch_parity(
    tags: list[str | dict[str, Any]],
    allowed_branches: list[str] | None = None,
) -> dict[str, Any]:
    """Verify release tags originate from allowed release branches."""
    norm = _normalize_tags(tags)
    allowed = allowed_branches or ["main", "master", "release/*"]
    violations: list[dict[str, str]] = []

    def branch_ok(branch: str) -> bool:
        for pat in allowed:
            if pat.endswith("*"):
                if branch.startswith(pat[:-1]):
                    return True
            elif branch == pat:
                return True
        return False

    for entry in norm:
        if not branch_ok(entry["branch"]):
            violations.append(
                {
                    "tag": entry["name"],
                    "branch": entry["branch"],
                    "detail": f"Tag '{entry['name']}' points to disallowed branch '{entry['branch']}'.",
                }
            )

    return {
        "allowed_branches": allowed,
        "checked_count": len(norm),
        "violation_count": len(violations),
        "passed": len(violations) == 0,
        "violations": violations,
    }


def render_tag_qa_report(
    tags: list[str | dict[str, Any]],
    required_prefix: str = "v",
    require_signed: bool = False,
    allowed_branches: list[str] | None = None,
) -> dict[str, Any]:
    """Render a combined Markdown tag-hygiene, gap, and branch-parity QA report."""
    audit = audit_tag_history(tags, required_prefix=required_prefix, require_signed=require_signed)
    gaps = detect_version_gaps(tags, required_prefix=required_prefix)
    branch = check_release_branch_parity(tags, allowed_branches=allowed_branches)
    passed = audit["passed"] and branch["passed"]

    lines = [
        f"## Release Tag Policy QA — `{'PASS' if passed else 'FAIL'}`",
        "",
        f"- **Tags Checked**: {audit['tag_count']} (valid SemVer: {audit['valid_semver_count']})",
        f"- **Errors**: {audit['error_count']} | **Warnings**: {audit['warning_count']} | **Branch Violations**: {branch['violation_count']}",
        f"- **Version Gaps**: {gaps['gap_count']} | **Stray Prereleases**: {gaps['stray_prerelease_count']}",
    ]
    if audit["findings"]:
        lines.extend(["", "### Findings"])
        for f in audit["findings"]:
            lines.append(f"- [{f['severity'].upper()}] `{f['tag']}` (`{f['rule']}`): {f['detail']}")
    if branch["violations"]:
        lines.extend(["", "### Branch Parity Violations"])
        for v in branch["violations"]:
            lines.append(f"- `{v['tag']}` on `{v['branch']}`: {v['detail']}")

    return {
        "passed": passed,
        "audit": audit,
        "gaps": gaps,
        "branch_parity": branch,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tag_history",
        "description": "Audit release tags for SemVer naming, monotonic order, annotations, signing, and notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tags": {"type": "array"},
                "required_prefix": {"type": "string", "default": "v"},
                "require_annotated": {"type": "boolean", "default": True},
                "require_signed": {"type": "boolean", "default": False},
                "require_notes": {"type": "boolean", "default": True},
            },
            "required": ["tags"],
        },
    },
    {
        "name": "detect_version_gaps",
        "description": "Detect skipped major/minor jumps and ungraduated prerelease tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tags": {"type": "array"},
                "required_prefix": {"type": "string", "default": "v"},
            },
            "required": ["tags"],
        },
    },
    {
        "name": "check_release_branch_parity",
        "description": "Verify release tags originate from allowed release branches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tags": {"type": "array"},
                "allowed_branches": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["tags"],
        },
    },
    {
        "name": "render_tag_qa_report",
        "description": "Render a combined Markdown tag policy QA report with pass/fail gate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tags": {"type": "array"},
                "required_prefix": {"type": "string", "default": "v"},
                "require_signed": {"type": "boolean", "default": False},
                "allowed_branches": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["tags"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "audit_tag_history":
        return audit_tag_history(
            tags=args["tags"],
            required_prefix=str(args.get("required_prefix", "v")),
            require_annotated=bool(args.get("require_annotated", True)),
            require_signed=bool(args.get("require_signed", False)),
            require_notes=bool(args.get("require_notes", True)),
        )
    if name == "detect_version_gaps":
        return detect_version_gaps(tags=args["tags"], required_prefix=str(args.get("required_prefix", "v")))
    if name == "check_release_branch_parity":
        return check_release_branch_parity(tags=args["tags"], allowed_branches=args.get("allowed_branches"))
    if name == "render_tag_qa_report":
        return render_tag_qa_report(
            tags=args["tags"],
            required_prefix=str(args.get("required_prefix", "v")),
            require_signed=bool(args.get("require_signed", False)),
            allowed_branches=args.get("allowed_branches"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Release Tag, Signing & SemVer Hygiene QA MCP plugin")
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
