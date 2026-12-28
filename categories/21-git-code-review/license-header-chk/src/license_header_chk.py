"""SPDX License Header & Notice Auditor (license-header-chk).

Pure Python 3.12 stdlib implementation providing:
- Multi-language SPDX-License-Identifier header auditing (Python, JS/TS, Go, Rust, Shell, CSS, SQL)
- Safe header insertion preserving shebangs and encoding declarations
- License category and copyleft compatibility matrix auditing
- THIRD_PARTY_NOTICES.md generator
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-license-header-chk"

COMMENT_STYLES: dict[str, tuple[str, str]] = {
    ".py": ("# ", ""),
    ".sh": ("# ", ""),
    ".bash": ("# ", ""),
    ".zsh": ("# ", ""),
    ".yml": ("# ", ""),
    ".yaml": ("# ", ""),
    ".toml": ("# ", ""),
    ".js": ("// ", ""),
    ".jsx": ("// ", ""),
    ".ts": ("// ", ""),
    ".tsx": ("// ", ""),
    ".mjs": ("// ", ""),
    ".cjs": ("// ", ""),
    ".go": ("// ", ""),
    ".rs": ("// ", ""),
    ".c": ("// ", ""),
    ".h": ("// ", ""),
    ".cpp": ("// ", ""),
    ".java": ("// ", ""),
    ".css": ("/* ", " */"),
    ".scss": ("// ", ""),
    ".sql": ("-- ", ""),
}

SPDX_CATEGORIES: dict[str, str] = {
    "MIT": "permissive",
    "ISC": "permissive",
    "BSD-2-Clause": "permissive",
    "BSD-3-Clause": "permissive",
    "0BSD": "permissive",
    "Unlicense": "public_domain",
    "CC0-1.0": "public_domain",
    "Apache-2.0": "permissive_patent",
    "MPL-2.0": "weak_copyleft",
    "LGPL-2.1-only": "weak_copyleft",
    "LGPL-3.0-only": "weak_copyleft",
    "EPL-2.0": "weak_copyleft",
    "GPL-2.0-only": "strong_copyleft",
    "GPL-2.0-or-later": "strong_copyleft",
    "GPL-3.0-only": "strong_copyleft",
    "GPL-3.0-or-later": "strong_copyleft",
    "AGPL-3.0-only": "network_copyleft",
    "AGPL-3.0-or-later": "network_copyleft",
    "BSL-1.1": "source_available",
    "Proprietary": "proprietary",
}

_SPDX_PATTERN = r"SPDX-License-Identifier:\s*([A-Za-z0-9.+-]+(?:\s+(?:AND|OR|WITH)\s+[A-Za-z0-9.+-]+)*)"
_COPYRIGHT_PATTERN = r"SPDX-FileCopyrightText:\s*(.+)|Copyright\s+(?:\(c\)\s*)?(.+)"
_ENCODING_PATTERN = r"^#.*coding[:=]\s*[-\w.]+"


def _ext_for_path(path: str) -> str:
    lower = path.replace("\\", "/").lower()
    base = lower.rsplit("/", 1)[-1]
    dot = base.rfind(".")
    return base[dot:] if dot != -1 else ""


def _comment_style(path: str) -> tuple[str, str] | None:
    ext = _ext_for_path(path)
    return COMMENT_STYLES.get(ext)


def _format_comment(text: str, style: tuple[str, str]) -> str:
    prefix, suffix = style
    return f"{prefix}{text}{suffix}".rstrip()


def _extract_header_info(content: str, scan_lines: int = 20) -> dict[str, Any]:
    lines = content.replace("\r\n", "\n").split("\n")[:scan_lines]
    found_spdx: list[str] = []
    found_copyright: list[str] = []
    spdx_line: int | None = None

    for idx, line in enumerate(lines, start=1):
        match = re.search(_SPDX_PATTERN, line)
        if match:
            expr = re.sub(r"\s+", " ", match.group(1).strip())
            if expr not in found_spdx:
                found_spdx.append(expr)
            if spdx_line is None:
                spdx_line = idx
        c_match = re.search(_COPYRIGHT_PATTERN, line)
        if c_match:
            val = (c_match.group(1) or c_match.group(2) or "").strip()
            val = re.sub(r"\s*\*/\s*$", "", val)
            if val and val not in found_copyright:
                found_copyright.append(val)

    return {
        "spdx_ids": found_spdx,
        "spdx_line": spdx_line,
        "copyrights": found_copyright,
    }


def _should_skip_file(path: str, ignore_patterns: list[str]) -> bool:
    norm = path.replace("\\", "/").lstrip("./")
    for pat in ignore_patterns:
        regex = re.escape(pat).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
        if re.fullmatch(regex, norm) or norm.endswith("/" + pat) or norm.startswith(pat.rstrip("/") + "/"):
            return True
    return False


def audit_spdx_headers(
    files: list[dict[str, str]],
    expected_spdx: str | None = None,
    require_copyright: bool = False,
    ignore_patterns: list[str] | None = None,
    scan_lines: int = 20,
) -> dict[str, Any]:
    """Audit source file records ({path, content}) for SPDX license header compliance."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of {path, content} objects.")

    ignores = ignore_patterns or []
    results: list[dict[str, Any]] = []
    detected_licenses: dict[str, int] = {}
    status_counts = {"compliant": 0, "missing": 0, "mismatch": 0, "duplicate": 0, "unsupported": 0, "ignored": 0}

    for entry in files:
        if not isinstance(entry, dict) or "path" not in entry or "content" not in entry:
            raise ValueError("Each file entry must contain 'path' and 'content'.")
        path = str(entry["path"]).replace("\\", "/")
        content = str(entry["content"])

        if _should_skip_file(path, ignores):
            status_counts["ignored"] += 1
            results.append({"path": path, "status": "ignored", "spdx_ids": [], "issues": []})
            continue

        style = _comment_style(path)
        if style is None:
            status_counts["unsupported"] += 1
            results.append({"path": path, "status": "unsupported", "spdx_ids": [], "issues": ["Unsupported extension."]})
            continue

        info = _extract_header_info(content, scan_lines=scan_lines)
        ids = info["spdx_ids"]
        issues: list[str] = []

        for lic in ids:
            detected_licenses[lic] = detected_licenses.get(lic, 0) + 1

        if not ids:
            status = "missing"
            issues.append("Missing SPDX-License-Identifier header.")
        elif len(ids) > 1:
            status = "duplicate"
            issues.append(f"Multiple distinct SPDX identifiers found: {', '.join(ids)}.")
        elif expected_spdx and ids[0] != expected_spdx:
            status = "mismatch"
            issues.append(f"Expected '{expected_spdx}', found '{ids[0]}'.")
        else:
            status = "compliant"

        if require_copyright and not info["copyrights"]:
            issues.append("Missing copyright or SPDX-FileCopyrightText notice.")
            if status == "compliant":
                status = "mismatch"

        status_counts[status] += 1
        results.append(
            {
                "path": path,
                "status": status,
                "spdx_ids": ids,
                "spdx_line": info["spdx_line"],
                "copyrights": info["copyrights"],
                "issues": issues,
            }
        )

    mixed_licenses = len(detected_licenses) > 1
    return {
        "total_files": len(files),
        "status_counts": status_counts,
        "detected_licenses": detected_licenses,
        "mixed_licenses": mixed_licenses,
        "all_compliant": (
            status_counts["missing"] == 0
            and status_counts["mismatch"] == 0
            and status_counts["duplicate"] == 0
        ),
        "files": results,
    }


def _split_leading_directives(lines: list[str], ext: str) -> tuple[list[str], list[str]]:
    leading: list[str] = []
    idx = 0
    if idx < len(lines) and lines[idx].startswith("#!"):
        leading.append(lines[idx])
        idx += 1
    if ext == ".py" and idx < len(lines) and re.match(_ENCODING_PATTERN, lines[idx]):
        leading.append(lines[idx])
        idx += 1
    return leading, lines[idx:]


def insert_spdx_headers(
    files: list[dict[str, str]],
    spdx_id: str,
    copyright_holder: str = "",
    year: str = "2026",
    replace_existing: bool = False,
) -> dict[str, Any]:
    """Insert or replace SPDX headers across source files preserving shebangs and encoding lines."""
    if not isinstance(spdx_id, str) or not spdx_id.strip():
        raise ValueError("'spdx_id' must be a non-empty SPDX identifier.")
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of {path, content} objects.")

    cleaned_id = spdx_id.strip()
    updated_files: list[dict[str, Any]] = []
    modified_count = 0
    skipped_count = 0

    for entry in files:
        path = str(entry["path"]).replace("\\", "/")
        content = str(entry["content"]).replace("\r\n", "\n")
        style = _comment_style(path)
        if style is None:
            skipped_count += 1
            updated_files.append({"path": path, "action": "skipped_unsupported", "content": content})
            continue

        info = _extract_header_info(content)
        if info["spdx_ids"] and not replace_existing:
            skipped_count += 1
            updated_files.append({"path": path, "action": "unchanged", "content": content})
            continue

        lines = content.split("\n")
        ext = _ext_for_path(path)
        leading, body = _split_leading_directives(lines, ext)

        if info["spdx_ids"] and replace_existing:
            body = [
                re.sub(_SPDX_PATTERN, f"SPDX-License-Identifier: {cleaned_id}", ln)
                for ln in body
            ]
            new_content = "\n".join(leading + body)
            action = "replaced"
        else:
            header_lines: list[str] = []
            if copyright_holder.strip():
                header_lines.append(
                    _format_comment(f"SPDX-FileCopyrightText: {year} {copyright_holder.strip()}", style)
                )
            header_lines.append(_format_comment(f"SPDX-License-Identifier: {cleaned_id}", style))
            if body and body[0].strip():
                header_lines.append("")
            new_content = "\n".join(leading + header_lines + body)
            action = "inserted"

        modified_count += 1
        updated_files.append({"path": path, "action": action, "content": new_content})

    return {
        "spdx_id": cleaned_id,
        "modified_count": modified_count,
        "skipped_count": skipped_count,
        "files": updated_files,
    }


def _license_category(spdx_id: str) -> str:
    return SPDX_CATEGORIES.get(spdx_id, "unknown")


def _evaluate_pair(project_cat: str, dep_cat: str) -> tuple[str, str]:
    if dep_cat == "unknown":
        return "review", "Unrecognized SPDX identifier; verify terms manually."
    if dep_cat in {"permissive", "public_domain", "permissive_patent"}:
        return "compatible", "Permissive license is generally compatible."
    if dep_cat == "weak_copyleft":
        if project_cat == "proprietary":
            return "caution", "Weak copyleft requires file-level disclosure or dynamic linking."
        return "compatible", "Weak copyleft compatible with proper notice and modification rules."
    if dep_cat == "strong_copyleft":
        if project_cat in {"strong_copyleft", "network_copyleft"}:
            return "compatible", "Copyleft dependency aligns with copyleft project license."
        return "incompatible", "Strong copyleft may force derivative works under copyleft terms."
    if dep_cat == "network_copyleft":
        if project_cat == "network_copyleft":
            return "compatible", "Network copyleft aligns with project license."
        return "incompatible", "Network copyleft imposes SaaS source disclosure obligations."
    if dep_cat == "source_available":
        return "review", "Source-available license carries custom usage restrictions."
    return "review", "Verify license compatibility with legal guidance."


def check_license_compatibility(
    project_license: str,
    dependency_licenses: list[str],
) -> dict[str, Any]:
    """Check dependency SPDX licenses for compatibility with the project license."""
    if not isinstance(project_license, str) or not project_license.strip():
        raise ValueError("'project_license' must be a non-empty string.")
    if not isinstance(dependency_licenses, list):
        raise ValueError("'dependency_licenses' must be a list of SPDX strings.")

    proj = project_license.strip()
    proj_cat = _license_category(proj)
    findings: list[dict[str, str]] = []
    seen: list[str] = []

    for dep in dependency_licenses:
        dep_id = str(dep).strip()
        if not dep_id or dep_id in seen:
            continue
        seen.append(dep_id)
        dep_cat = _license_category(dep_id)
        status, reason = _evaluate_pair(proj_cat, dep_cat)
        findings.append(
            {
                "license": dep_id,
                "category": dep_cat,
                "status": status,
                "reason": reason,
            }
        )

    statuses = {f["status"] for f in findings}
    if "incompatible" in statuses:
        overall = "incompatible"
    elif "review" in statuses or "caution" in statuses:
        overall = "needs_review"
    else:
        overall = "compatible"

    return {
        "project_license": proj,
        "project_category": proj_cat,
        "overall_status": overall,
        "incompatible_count": sum(1 for f in findings if f["status"] == "incompatible"),
        "review_count": sum(1 for f in findings if f["status"] in {"review", "caution"}),
        "findings": findings,
    }


def generate_third_party_notices(
    dependencies: list[dict[str, str]],
    project_name: str = "Project",
    generated_date: str = "",
) -> dict[str, Any]:
    """Generate THIRD_PARTY_NOTICES.md grouped by SPDX license identifier."""
    if not isinstance(dependencies, list):
        raise ValueError("'dependencies' must be a list of dependency objects.")

    grouped: dict[str, list[dict[str, str]]] = {}
    for dep in dependencies:
        name = str(dep.get("name", "")).strip()
        if not name:
            raise ValueError("Each dependency must include a non-empty 'name'.")
        lic = str(dep.get("license", "UNKNOWN")).strip() or "UNKNOWN"
        grouped.setdefault(lic, []).append(
            {
                "name": name,
                "version": str(dep.get("version", "")).strip(),
                "copyright": str(dep.get("copyright", "")).strip(),
                "notice": str(dep.get("notice", "")).strip(),
            }
        )

    date_line = f"\nGenerated: {generated_date}\n" if generated_date else ""
    lines = [
        f"# Third-Party Notices — {project_name}",
        date_line.rstrip(),
        "",
        "This document lists open-source components distributed with this software.",
        "",
    ]

    for lic in sorted(grouped):
        entries = sorted(grouped[lic], key=lambda item: item["name"].lower())
        lines.append(f"## {lic} ({len(entries)})")
        lines.append("")
        for item in entries:
            ver = f" `{item['version']}`" if item["version"] else ""
            lines.append(f"- **{item['name']}**{ver}")
            if item["copyright"]:
                lines.append(f"  - Copyright: {item['copyright']}")
            if item["notice"]:
                lines.append(f"  - Notice: {item['notice']}")
        lines.append("")

    markdown = "\n".join(line for line in lines if line is not None).strip() + "\n"
    return {
        "project_name": project_name,
        "total_dependencies": len(dependencies),
        "license_groups": {k: len(v) for k, v in sorted(grouped.items())},
        "markdown": markdown,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_spdx_headers",
        "description": "Audit source file contents for missing, duplicate, or mismatched SPDX license headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "description": "List of {path, content} objects."},
                "expected_spdx": {"type": ["string", "null"]},
                "require_copyright": {"type": "boolean", "default": False},
                "ignore_patterns": {"type": "array", "items": {"type": "string"}},
                "scan_lines": {"type": "integer", "default": 20},
            },
            "required": ["files"],
        },
    },
    {
        "name": "insert_spdx_headers",
        "description": "Insert or replace SPDX license headers while preserving shebangs and Python encoding lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array"},
                "spdx_id": {"type": "string"},
                "copyright_holder": {"type": "string", "default": ""},
                "year": {"type": "string", "default": "2026"},
                "replace_existing": {"type": "boolean", "default": False},
            },
            "required": ["files", "spdx_id"],
        },
    },
    {
        "name": "check_license_compatibility",
        "description": "Check dependency SPDX licenses against the project license for copyleft or unknown risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_license": {"type": "string"},
                "dependency_licenses": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["project_license", "dependency_licenses"],
        },
    },
    {
        "name": "generate_third_party_notices",
        "description": "Generate a THIRD_PARTY_NOTICES.md document grouped by SPDX license identifier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dependencies": {"type": "array"},
                "project_name": {"type": "string", "default": "Project"},
                "generated_date": {"type": "string", "default": ""},
            },
            "required": ["dependencies"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "audit_spdx_headers":
        return audit_spdx_headers(
            files=args["files"],
            expected_spdx=args.get("expected_spdx"),
            require_copyright=bool(args.get("require_copyright", False)),
            ignore_patterns=args.get("ignore_patterns"),
            scan_lines=int(args.get("scan_lines", 20)),
        )
    if name == "insert_spdx_headers":
        return insert_spdx_headers(
            files=args["files"],
            spdx_id=args["spdx_id"],
            copyright_holder=str(args.get("copyright_holder", "")),
            year=str(args.get("year", "2026")),
            replace_existing=bool(args.get("replace_existing", False)),
        )
    if name == "check_license_compatibility":
        return check_license_compatibility(
            project_license=args["project_license"],
            dependency_licenses=args["dependency_licenses"],
        )
    if name == "generate_third_party_notices":
        return generate_third_party_notices(
            dependencies=args["dependencies"],
            project_name=str(args.get("project_name", "Project")),
            generated_date=str(args.get("generated_date", "")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="SPDX License Header & Notice Auditor MCP plugin")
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
