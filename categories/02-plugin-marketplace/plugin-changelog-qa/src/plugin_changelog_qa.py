"""Pure-stdlib SemVer-vs-changelog consistency and bilingual-entry QA auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-changelog-qa"

_VER_HEAD_RE = re.compile(r"^##\s+\[?([^\]\s]+)\]?(?:\s*[-–]\s*(\d{4}-\d{2}-\d{2}))?\s*$")
_SEC_RE = re.compile(r"^###\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*[-*]\s+(.*)$")
_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
_BREAKING_RE = re.compile(r"\b(breaking|breaking change|removed|incompatible|drop support)\b|破坏性|不兼容|移除", re.IGNORECASE)
_FEAT_RE = re.compile(r"\b(added|add|new feature|introduce|support)\b|新增|新功能", re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"\b(todo|tbd|wip|fixme|placeholder)\b|待补充|待定", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_version_sections",
        "description": "Parse changelog version headings and detect breaking/feature/fix signals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelog": {"type": "string"},
            },
            "required": ["changelog"],
        },
    },
    {
        "name": "verify_bump_matches_changelog",
        "description": "Verify old_version -> new_version bump matches documented changelog signals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_version": {"type": "string"},
                "new_version": {"type": "string"},
                "changelog": {"type": "string"},
            },
            "required": ["old_version", "new_version", "changelog"],
        },
    },
    {
        "name": "audit_release_history",
        "description": "Check expected versions for missing, duplicate, or out-of-order changelog headings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelog": {"type": "string"},
                "expected_versions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["changelog"],
        },
    },
    {
        "name": "lint_bilingual_entries",
        "description": "Lint changelog entries for placeholders, missing dates, empty bullets, and EN/ZH balance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changelog": {"type": "string"},
                "require_bilingual": {"type": "boolean"},
            },
            "required": ["changelog"],
        },
    },
    {
        "name": "render_changelog_qa_report",
        "description": "Render a Markdown QA report combining bump verification, history audit, and bilingual lint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_version": {"type": "string"},
                "new_version": {"type": "string"},
                "changelog": {"type": "string"},
                "require_bilingual": {"type": "boolean"},
            },
            "required": ["old_version", "new_version", "changelog"],
        },
    },
]


def _parse_ver_tuple(ver: str) -> tuple[int, int, int]:
    m = _SEMVER_RE.match(str(ver).strip().lstrip("v"))
    if not m:
        raise ValueError(f"Invalid SemVer version: {ver!r}")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _bump_kind(old_v: str, new_v: str) -> str:
    o = _parse_ver_tuple(old_v)
    n = _parse_ver_tuple(new_v)
    if n < o:
        return "downgrade"
    if n == o:
        return "none"
    if n[0] > o[0]:
        return "major"
    if n[1] > o[1]:
        return "minor"
    return "patch"


def parse_version_sections(changelog: str) -> dict[str, Any]:
    """Parse version headings, dates, bullets, and semantic change flags."""
    if not isinstance(changelog, str):
        raise ValueError("changelog must be a string")
    releases: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    cur_sec = ""

    for line in changelog.splitlines():
        vm = _VER_HEAD_RE.match(line.strip())
        if vm:
            cur = {
                "version": vm.group(1).strip().lstrip("v"),
                "date": vm.group(2) or "",
                "sections": [],
                "bullets": [],
                "has_breaking": False,
                "has_feature": False,
                "has_fix": False,
            }
            releases.append(cur)
            cur_sec = ""
            continue
        sm = _SEC_RE.match(line.strip())
        if sm and cur is not None:
            cur_sec = sm.group(1).strip()
            cur["sections"].append(cur_sec)
            sec_low = cur_sec.lower()
            if "removed" in sec_low or "breaking" in sec_low:
                cur["has_breaking"] = True
            elif "added" in sec_low or "feature" in sec_low:
                cur["has_feature"] = True
            elif "fixed" in sec_low or "bug" in sec_low or "security" in sec_low:
                cur["has_fix"] = True
            continue
        bm = _BULLET_RE.match(line)
        if bm and cur is not None:
            txt = bm.group(1).strip()
            cur["bullets"].append({"section": cur_sec, "text": txt})
            if _BREAKING_RE.search(txt):
                cur["has_breaking"] = True
            if _FEAT_RE.search(txt):
                cur["has_feature"] = True

    return {"release_count": len(releases), "releases": releases}


def verify_bump_matches_changelog(
    old_version: str,
    new_version: str,
    changelog: str,
) -> dict[str, Any]:
    """Check whether version bump matches signals in the changelog section for new_version."""
    actual_bump = _bump_kind(old_version, new_version)
    target_ver = new_version.strip().lstrip("v")
    parsed = parse_version_sections(changelog)
    issues: list[str] = []

    match = next((r for r in parsed["releases"] if r["version"] == target_ver), None)
    if match is None:
        issues.append(f"Missing changelog section for version '{target_ver}'")
        return {
            "consistent": False,
            "old_version": old_version,
            "new_version": new_version,
            "actual_bump": actual_bump,
            "expected_min_bump": "unknown",
            "issues": issues,
        }

    old_major = _parse_ver_tuple(old_version)[0]
    if match["has_breaking"]:
        expected = "minor" if old_major == 0 else "major"
    elif match["has_feature"]:
        expected = "patch" if old_major == 0 else "minor"
    else:
        expected = "patch"

    order = {"downgrade": -1, "none": 0, "patch": 1, "minor": 2, "major": 3}
    if order[actual_bump] < order[expected]:
        issues.append(
            f"Changelog for {target_ver} signals at least a '{expected}' bump, but version moved '{actual_bump}' ({old_version} -> {new_version})"
        )
    if not match["bullets"]:
        issues.append(f"Changelog section for {target_ver} has no bullet items")

    return {
        "consistent": len(issues) == 0,
        "old_version": old_version,
        "new_version": new_version,
        "actual_bump": actual_bump,
        "expected_min_bump": expected,
        "has_breaking": match["has_breaking"],
        "has_feature": match["has_feature"],
        "issues": issues,
    }


def audit_release_history(
    changelog: str,
    expected_versions: list[str] | None = None,
) -> dict[str, Any]:
    """Audit changelog release headings for missing, duplicate, or out-of-order versions."""
    parsed = parse_version_sections(changelog)
    versions = [r["version"] for r in parsed["releases"] if r["version"].lower() != "unreleased"]
    duplicates = sorted(v for v in set(versions) if versions.count(v) > 1)
    invalid = [v for v in versions if not _SEMVER_RE.match(v)]

    order_errors: list[str] = []
    valid_tuples: list[tuple[str, tuple[int, int, int]]] = []
    for v in versions:
        if _SEMVER_RE.match(v):
            valid_tuples.append((v, _parse_ver_tuple(v)))
    for i in range(len(valid_tuples) - 1):
        v_cur, t_cur = valid_tuples[i]
        v_nxt, t_nxt = valid_tuples[i + 1]
        if t_cur < t_nxt:
            order_errors.append(f"Out of descending order: {v_cur} appears before newer {v_nxt}")

    missing_expected: list[str] = []
    if expected_versions is not None:
        exp_clean = [str(v).strip().lstrip("v") for v in expected_versions]
        present = set(versions)
        missing_expected = [v for v in exp_clean if v not in present]

    valid = not duplicates and not invalid and not order_errors and not missing_expected
    return {
        "valid": valid,
        "release_count": len(versions),
        "duplicates": duplicates,
        "invalid_versions": invalid,
        "order_errors": order_errors,
        "missing_expected": missing_expected,
    }


def lint_bilingual_entries(changelog: str, require_bilingual: bool = False) -> dict[str, Any]:
    """Check changelog bullets for placeholders, missing dates, empty text, and EN/ZH balance."""
    parsed = parse_version_sections(changelog)
    issues: list[dict[str, str]] = []

    for rel in parsed["releases"]:
        ver = rel["version"]
        if ver.lower() != "unreleased" and not rel["date"]:
            issues.append({"version": ver, "kind": "missing_date", "detail": f"Release {ver} lacks ISO date"})
        for b in rel["bullets"]:
            txt = b["text"]
            if not txt:
                issues.append({"version": ver, "kind": "empty_bullet", "detail": "Empty changelog bullet"})
                continue
            if _PLACEHOLDER_RE.search(txt):
                issues.append({"version": ver, "kind": "placeholder", "detail": f"Placeholder text in '{txt}'"})
            if require_bilingual:
                has_zh = bool(_CJK_RE.search(txt))
                has_en = bool(re.search(r"[A-Za-z]{2,}", txt))
                if not (has_zh and has_en):
                    issues.append({"version": ver, "kind": "not_bilingual", "detail": f"Entry lacks EN/ZH pair: '{txt}'"})

    return {
        "valid": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }


def render_changelog_qa_report(
    old_version: str,
    new_version: str,
    changelog: str,
    require_bilingual: bool = False,
) -> dict[str, Any]:
    """Render Markdown changelog QA consistency report."""
    bump = verify_bump_matches_changelog(old_version, new_version, changelog)
    hist = audit_release_history(changelog)
    biling = lint_bilingual_entries(changelog, require_bilingual=require_bilingual)
    ok = bump["consistent"] and hist["valid"] and biling["valid"]

    lines = [
        f"# Changelog QA Report: {old_version} -> {new_version}",
        "",
        f"- Verdict: **`{'PASS' if ok else 'FAIL'}`** | Bump: `{bump['actual_bump']}` (expected >= `{bump['expected_min_bump']}`)",
        f"- History Valid: `{hist['valid']}` | Entry Lint Issues: {biling['issue_count']}",
    ]
    all_msgs = list(bump["issues"]) + list(hist["order_errors"]) + [i["detail"] for i in biling["issues"]]
    if all_msgs:
        lines.append("")
        lines.append("## Findings")
        lines.extend(f"- {m}" for m in all_msgs)
    return {
        "passed": ok,
        "bump": bump,
        "history": hist,
        "entry_lint": biling,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_version_sections":
            res = parse_version_sections(args["changelog"])
        elif tool_name == "verify_bump_matches_changelog":
            res = verify_bump_matches_changelog(
                str(args["old_version"]),
                str(args["new_version"]),
                args["changelog"],
            )
        elif tool_name == "audit_release_history":
            res = audit_release_history(args["changelog"], expected_versions=args.get("expected_versions"))
        elif tool_name == "lint_bilingual_entries":
            res = lint_bilingual_entries(args["changelog"], require_bilingual=bool(args.get("require_bilingual", False)))
        elif tool_name == "render_changelog_qa_report":
            res = render_changelog_qa_report(
                str(args["old_version"]),
                str(args["new_version"]),
                args["changelog"],
                require_bilingual=bool(args.get("require_bilingual", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SemVer-vs-changelog consistency auditor")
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
