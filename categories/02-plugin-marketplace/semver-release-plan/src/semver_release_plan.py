"""Pure-stdlib SemVer 2.0.0 release planner and conventional-commit version bumper."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-semver-release-plan"

KNOWN_TYPES: tuple[str, ...] = (
    "feat", "fix", "perf", "refactor", "docs", "test", "build", "ci", "chore", "revert", "style",
)

_SEMVER_RE = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
_COMMIT_HEADER_RE = re.compile(r"^([a-zA-Z]+)(?:\(([^)\r\n]+)\))?(!)?:\s*(.+)$")
_BREAKING_FOOTER_RE = re.compile(r"^BREAKING[ -]CHANGE:\s*(.+)$", re.MULTILINE)
_ISSUE_REF_RE = re.compile(r"#(\d+)")
_RANGE_TOKEN_RE = re.compile(r"^(>=|<=|!=|>|<|=|\^|~)?\s*(.+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_conventional_commits",
        "description": "Parse conventional commit messages into structured entries and detect breaking changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "compute_next_version",
        "description": "Compute next SemVer 2.0.0 version from current version, commits, and optional prerelease tag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_version": {"type": "string"},
                "commits": {"type": "array", "items": {"type": "string"}},
                "prerelease": {"type": "string", "description": "Optional prerelease tag such as alpha, beta, or rc."},
                "build": {"type": "string", "description": "Optional build metadata suffix."},
                "bump_zero_major": {"type": "boolean", "description": "Allow breaking changes on 0.x.y to bump major."},
            },
            "required": ["current_version", "commits"],
        },
    },
    {
        "name": "evaluate_version_range",
        "description": "Check whether a version or candidate versions satisfy a SemVer range expression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "range_expr": {"type": "string"},
                "version": {"type": "string"},
                "candidates": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["range_expr"],
        },
    },
    {
        "name": "generate_release_notes",
        "description": "Generate structured JSON and Markdown release notes with upgrade warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string"},
                "commits": {"type": "array", "items": {"type": "string"}},
                "previous_version": {"type": "string"},
                "release_date": {"type": "string"},
            },
            "required": ["version", "commits"],
        },
    },
    {
        "name": "plan_release",
        "description": "Run end-to-end release planning: parse commits, compute next version, check range, and emit notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_version": {"type": "string"},
                "commits": {"type": "array", "items": {"type": "string"}},
                "prerelease": {"type": "string"},
                "compat_range": {"type": "string"},
                "release_date": {"type": "string"},
            },
            "required": ["current_version", "commits"],
        },
    },
]


def parse_semver(version: str) -> dict[str, Any]:
    """Parse a strict SemVer 2.0.0 version string."""
    if not isinstance(version, str):
        raise ValueError("version must be a string")
    raw = version.strip()
    match = _SEMVER_RE.match(raw)
    if not match:
        raise ValueError(f"Invalid SemVer 2.0.0 version: {version!r}")
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    pre_raw = match.group(4)
    build_raw = match.group(5)
    pre_parts: list[int | str] = []
    if pre_raw:
        for token in pre_raw.split("."):
            pre_parts.append(int(token) if token.isdigit() else token)
    return {
        "major": major,
        "minor": minor,
        "patch": patch,
        "prerelease": pre_parts,
        "prerelease_str": pre_raw or "",
        "build": build_raw or "",
    }


def format_semver(parsed: dict[str, Any]) -> str:
    """Format a parsed SemVer dict back into a canonical version string."""
    base = f"{parsed['major']}.{parsed['minor']}.{parsed['patch']}"
    if parsed.get("prerelease"):
        base += "-" + ".".join(str(p) for p in parsed["prerelease"])
    elif parsed.get("prerelease_str"):
        base += f"-{parsed['prerelease_str']}"
    if parsed.get("build"):
        base += f"+{parsed['build']}"
    return base


def compare_semver(a: str | dict[str, Any], b: str | dict[str, Any]) -> int:
    """Compare two SemVer versions per SemVer 2.0.0 precedence rules (-1, 0, 1)."""
    va = parse_semver(a) if isinstance(a, str) else a
    vb = parse_semver(b) if isinstance(b, str) else b
    core_a = (va["major"], va["minor"], va["patch"])
    core_b = (vb["major"], vb["minor"], vb["patch"])
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    pre_a: list[int | str] = va["prerelease"]
    pre_b: list[int | str] = vb["prerelease"]
    if not pre_a and not pre_b:
        return 0
    if not pre_a:
        return 1
    if not pre_b:
        return -1
    for pa, pb in zip(pre_a, pre_b):
        if pa == pb:
            continue
        a_num, b_num = isinstance(pa, int), isinstance(pb, int)
        if a_num and b_num:
            return -1 if pa < pb else 1
        if a_num and not b_num:
            return -1
        if not a_num and b_num:
            return 1
        return -1 if str(pa) < str(pb) else 1
    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


def parse_conventional_commits(commits: list[str]) -> dict[str, Any]:
    """Parse a list of conventional commit messages."""
    if not isinstance(commits, list):
        raise ValueError("commits must be a list of strings")
    parsed_items: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    breaking_count = 0
    for idx, raw in enumerate(commits):
        text = str(raw).strip()
        if not text:
            continue
        lines = text.splitlines()
        header = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        match = _COMMIT_HEADER_RE.match(header)
        if not match:
            invalid.append({"index": idx, "header": header, "reason": "not_conventional_format"})
            continue
        ctype = match.group(1).lower()
        scope = (match.group(2) or "").strip() or None
        bang = bool(match.group(3))
        description = match.group(4).strip()
        footer_notes = [m.group(1).strip() for m in _BREAKING_FOOTER_RE.finditer(body)]
        is_breaking = bang or bool(footer_notes)
        if is_breaking:
            breaking_count += 1
        issues = sorted({f"#{m.group(1)}" for m in _ISSUE_REF_RE.finditer(text)})
        parsed_items.append({
            "index": idx,
            "type": ctype,
            "known_type": ctype in KNOWN_TYPES,
            "scope": scope,
            "description": description,
            "breaking": is_breaking,
            "breaking_notes": footer_notes or ([description] if bang else []),
            "issues": issues,
            "header": header,
        })
    return {
        "total": len(parsed_items) + len(invalid),
        "parsed_count": len(parsed_items),
        "invalid_count": len(invalid),
        "breaking_count": breaking_count,
        "commits": parsed_items,
        "invalid": invalid,
    }


def _determine_bump(parsed_commits: list[dict[str, Any]]) -> str:
    if any(c["breaking"] for c in parsed_commits):
        return "major"
    if any(c["type"] == "feat" for c in parsed_commits):
        return "minor"
    if any(c["type"] in ("fix", "perf", "refactor", "revert") for c in parsed_commits):
        return "patch"
    return "none"


def compute_next_version(
    current_version: str,
    commits: list[str],
    prerelease: str | None = None,
    build: str | None = None,
    bump_zero_major: bool = False,
) -> dict[str, Any]:
    """Compute the next SemVer 2.0.0 version given commits and prerelease options."""
    cur = parse_semver(current_version)
    analysis = parse_conventional_commits(commits)
    raw_bump = _determine_bump(analysis["commits"])
    applied_bump = raw_bump

    major, minor, patch = cur["major"], cur["minor"], cur["patch"]
    pre_list: list[int | str] = []

    if prerelease:
        channel = prerelease.strip().lstrip("-")
        if not re.match(r"^[0-9A-Za-z-]+$", channel):
            raise ValueError(f"Invalid prerelease channel: {prerelease!r}")
        if cur["prerelease"] and cur["prerelease"][0] == channel:
            last_num = cur["prerelease"][1] if len(cur["prerelease"]) >= 2 and isinstance(cur["prerelease"][1], int) else -1
            pre_list = [channel, last_num + 1]
            applied_bump = "prerelease"
        elif cur["prerelease"]:
            pre_list = [channel, 0]
            applied_bump = "prerelease"
        else:
            if raw_bump == "major":
                if major == 0 and not bump_zero_major:
                    minor += 1
                    patch = 0
                    applied_bump = "minor"
                else:
                    major += 1
                    minor = 0
                    patch = 0
            elif raw_bump == "minor":
                if major == 0:
                    patch += 1
                    applied_bump = "patch"
                else:
                    minor += 1
                    patch = 0
            elif raw_bump == "patch":
                patch += 1
            else:
                patch += 1
                applied_bump = "prerelease_patch"
            pre_list = [channel, 0]
    else:
        if cur["prerelease"] and raw_bump == "none":
            applied_bump = "graduate"
        elif raw_bump == "major":
            if major == 0 and not bump_zero_major:
                minor += 1
                patch = 0
                applied_bump = "minor"
            else:
                major += 1
                minor = 0
                patch = 0
        elif raw_bump == "minor":
            if major == 0 and not bump_zero_major:
                patch += 1
                applied_bump = "patch"
            else:
                minor += 1
                patch = 0
        elif raw_bump == "patch":
            patch += 1

    build_clean = (build or "").strip().lstrip("+")
    if build_clean and not re.match(r"^[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*$", build_clean):
        raise ValueError(f"Invalid build metadata: {build!r}")

    nxt = {"major": major, "minor": minor, "patch": patch, "prerelease": pre_list, "build": build_clean}
    return {
        "current_version": format_semver(cur),
        "next_version": format_semver(nxt),
        "detected_bump": raw_bump,
        "applied_bump": applied_bump,
        "breaking_count": analysis["breaking_count"],
        "parsed_commits": analysis["parsed_count"],
        "invalid_commits": analysis["invalid_count"],
    }


def _parse_partial(token: str) -> tuple[int | None, int | None, int | None]:
    clean = token.strip().lstrip("v")
    if clean in ("*", "x", "X", ""):
        return (None, None, None)
    base = clean.split("-", 1)[0].split("+", 1)[0]
    parts = base.split(".")
    nums: list[int | None] = []
    for p in parts[:3]:
        if p in ("*", "x", "X"):
            nums.append(None)
        elif p.isdigit():
            nums.append(int(p))
        else:
            raise ValueError(f"Invalid version token in range: {token!r}")
    while len(nums) < 3:
        nums.append(None)
    return (nums[0], nums[1], nums[2])


def _expand_comparator(token: str) -> list[tuple[str, dict[str, Any]]]:
    match = _RANGE_TOKEN_RE.match(token.strip())
    if not match:
        raise ValueError(f"Invalid range comparator: {token!r}")
    op = match.group(1) or "="
    ver_str = match.group(2).strip()
    if ver_str in ("*", "x", "X"):
        return [(">=", parse_semver("0.0.0"))]

    if op in ("^", "~"):
        maj, mn, pt = _parse_partial(ver_str)
        base_ver = parse_semver(ver_str) if (maj is not None and mn is not None and pt is not None) else {
            "major": maj or 0, "minor": mn or 0, "patch": pt or 0, "prerelease": [], "build": "",
        }
        if op == "^":
            if base_ver["major"] > 0:
                upper = {"major": base_ver["major"] + 1, "minor": 0, "patch": 0, "prerelease": [0], "build": ""}
            elif base_ver["minor"] > 0:
                upper = {"major": 0, "minor": base_ver["minor"] + 1, "patch": 0, "prerelease": [0], "build": ""}
            else:
                upper = {"major": 0, "minor": 0, "patch": base_ver["patch"] + 1, "prerelease": [0], "build": ""}
            return [(">=", base_ver), ("<", upper)]
        if mn is None:
            upper = {"major": base_ver["major"] + 1, "minor": 0, "patch": 0, "prerelease": [0], "build": ""}
        else:
            upper = {"major": base_ver["major"], "minor": base_ver["minor"] + 1, "patch": 0, "prerelease": [0], "build": ""}
        return [(">=", base_ver), ("<", upper)]

    if op == "=" and any(ch in ver_str for ch in ("*", "x", "X")):
        maj, mn, pt = _parse_partial(ver_str)
        if maj is None:
            return [(">=", parse_semver("0.0.0"))]
        if mn is None:
            lo = {"major": maj, "minor": 0, "patch": 0, "prerelease": [], "build": ""}
            hi = {"major": maj + 1, "minor": 0, "patch": 0, "prerelease": [0], "build": ""}
            return [(">=", lo), ("<", hi)]
        if pt is None:
            lo = {"major": maj, "minor": mn, "patch": 0, "prerelease": [], "build": ""}
            hi = {"major": maj, "minor": mn + 1, "patch": 0, "prerelease": [0], "build": ""}
            return [(">=", lo), ("<", hi)]

    target = parse_semver(ver_str)
    return [(op, target)]


def _matches_clause(ver: dict[str, Any], clause: str) -> bool:
    text = clause.strip()
    if not text or text == "*":
        return True
    constraints: list[tuple[str, dict[str, Any]]] = []
    if " - " in text:
        left, right = text.split(" - ", 1)
        constraints.append((">=", parse_semver(left.strip())))
        maj, mn, pt = _parse_partial(right.strip())
        if mn is None and maj is not None:
            constraints.append(("<", {"major": maj + 1, "minor": 0, "patch": 0, "prerelease": [0], "build": ""}))
        elif pt is None and maj is not None and mn is not None:
            constraints.append(("<", {"major": maj, "minor": mn + 1, "patch": 0, "prerelease": [0], "build": ""}))
        else:
            constraints.append(("<=", parse_semver(right.strip())))
    else:
        for tok in text.split():
            constraints.extend(_expand_comparator(tok))

    for op, target in constraints:
        cmp_val = compare_semver(ver, target)
        if op == "=" and cmp_val != 0:
            return False
        if op == "!=" and cmp_val == 0:
            return False
        if op == ">" and cmp_val <= 0:
            return False
        if op == ">=" and cmp_val < 0:
            return False
        if op == "<" and cmp_val >= 0:
            return False
        if op == "<=" and cmp_val > 0:
            return False
    return True


def _satisfies_range(version: str, range_expr: str) -> bool:
    ver = parse_semver(version)
    clauses = [c.strip() for c in range_expr.split("||")]
    if not clauses or all(not c for c in clauses):
        raise ValueError("range_expr cannot be empty")
    return any(_matches_clause(ver, clause) for clause in clauses)


def evaluate_version_range(
    range_expr: str,
    version: str | None = None,
    candidates: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate a SemVer range expression against a single version or candidate list."""
    if not isinstance(range_expr, str) or not range_expr.strip():
        raise ValueError("range_expr must be a non-empty string")
    if version is None and candidates is None:
        raise ValueError("Provide 'version' or 'candidates'")
    result: dict[str, Any] = {"range_expr": range_expr.strip()}
    if version is not None:
        result["version"] = version
        result["satisfied"] = _satisfies_range(version, range_expr)
    if candidates is not None:
        if not isinstance(candidates, list):
            raise ValueError("candidates must be a list of version strings")
        matched = [v for v in candidates if _satisfies_range(str(v), range_expr)]
        rejected = [v for v in candidates if v not in matched]
        result["matched"] = matched
        result["rejected"] = rejected
    return result


def generate_release_notes(
    version: str,
    commits: list[str],
    previous_version: str | None = None,
    release_date: str | None = None,
) -> dict[str, Any]:
    """Generate structured JSON and Markdown release notes."""
    parsed_ver = format_semver(parse_semver(version))
    analysis = parse_conventional_commits(commits)
    sections: dict[str, list[dict[str, Any]]] = {
        "breaking": [], "feat": [], "fix": [], "perf": [], "refactor": [], "other": [],
    }
    upgrade_warnings: list[str] = []
    for item in analysis["commits"]:
        if item["breaking"]:
            sections["breaking"].append(item)
            for note in item["breaking_notes"]:
                scope_prefix = f"({item['scope']}) " if item["scope"] else ""
                upgrade_warnings.append(f"{scope_prefix}{note}")
        if item["type"] in ("feat", "fix", "perf", "refactor"):
            sections[item["type"]].append(item)
        elif not item["breaking"]:
            sections["other"].append(item)

    heading = f"## {parsed_ver}"
    if release_date:
        heading += f" ({release_date})"
    md_lines = [heading]
    if previous_version:
        md_lines.append(f"_Previous version: {previous_version}_")
    md_lines.append("")

    labels = (
        ("breaking", "Breaking Changes"),
        ("feat", "Features"),
        ("fix", "Bug Fixes"),
        ("perf", "Performance"),
        ("refactor", "Refactors"),
        ("other", "Other Changes"),
    )
    for key, title in labels:
        entries = sections[key]
        if not entries:
            continue
        md_lines.append(f"### {title}")
        for entry in entries:
            scope_txt = f"**{entry['scope']}**: " if entry["scope"] else ""
            issue_txt = f" ({', '.join(entry['issues'])})" if entry["issues"] else ""
            md_lines.append(f"- {scope_txt}{entry['description']}{issue_txt}")
        md_lines.append("")

    return {
        "version": parsed_ver,
        "previous_version": previous_version,
        "release_date": release_date,
        "upgrade_warnings": upgrade_warnings,
        "sections": {k: [e["header"] for e in v] for k, v in sections.items()},
        "markdown": "\n".join(md_lines).strip(),
    }


def plan_release(
    current_version: str,
    commits: list[str],
    prerelease: str | None = None,
    compat_range: str | None = None,
    release_date: str | None = None,
) -> dict[str, Any]:
    """Generate a full release plan combining version calculation, range check, and notes."""
    bump = compute_next_version(current_version, commits, prerelease=prerelease)
    notes = generate_release_notes(
        bump["next_version"],
        commits,
        previous_version=bump["current_version"],
        release_date=release_date,
    )
    compat_check = None
    if compat_range:
        compat_check = evaluate_version_range(compat_range, version=bump["next_version"])
    return {
        "current_version": bump["current_version"],
        "next_version": bump["next_version"],
        "applied_bump": bump["applied_bump"],
        "breaking_count": bump["breaking_count"],
        "compat_check": compat_check,
        "upgrade_warnings": notes["upgrade_warnings"],
        "release_notes_markdown": notes["markdown"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_conventional_commits":
            res = parse_conventional_commits(args["commits"])
        elif tool_name == "compute_next_version":
            res = compute_next_version(
                str(args["current_version"]),
                args["commits"],
                prerelease=args.get("prerelease"),
                build=args.get("build"),
                bump_zero_major=bool(args.get("bump_zero_major", False)),
            )
        elif tool_name == "evaluate_version_range":
            res = evaluate_version_range(
                str(args["range_expr"]),
                version=args.get("version"),
                candidates=args.get("candidates"),
            )
        elif tool_name == "generate_release_notes":
            res = generate_release_notes(
                str(args["version"]),
                args["commits"],
                previous_version=args.get("previous_version"),
                release_date=args.get("release_date"),
            )
        elif tool_name == "plan_release":
            res = plan_release(
                str(args["current_version"]),
                args["commits"],
                prerelease=args.get("prerelease"),
                compat_range=args.get("compat_range"),
                release_date=args.get("release_date"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SemVer 2.0.0 release planner")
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
