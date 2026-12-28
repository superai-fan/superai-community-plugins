"""UTF-8 BOM, CRLF & Trailing-Space Doctor plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-win-line-bom-fix"

UTF8_BOM = "\ufeff"
CRLF = "\r\n"
LF = "\n"
CR = "\r"
TARGET_EOLS = ("lf", "crlf")
LF_EXTS = frozenset(
    {".sh", ".bash", ".zsh", ".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".yaml", ".yml", ".toml", ".md", ".css", ".html", ".sql", ".go", ".rs", ".ini", ".cfg"}
)
CRLF_EXTS = frozenset({".bat", ".cmd", ".ps1", ".psm1", ".psd1", ".reg"})
LF_BASENAMES = frozenset({"makefile", "dockerfile", "containerfile", ".gitattributes", ".gitignore", ".editorconfig"})
SEVERITY_PENALTY = {"error": 20, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_text_hygiene",
        "description": "Inspect text for UTF-8 BOM, CRLF/LF/CR counts, mixed line endings, trailing whitespace, and missing final newline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Text buffer to inspect.",
                },
                "filename": {
                    "type": "string",
                    "description": "Optional filename used to check OS-appropriate EOL and BOM conventions.",
                },
                "allow_trailing_spaces_md": {
                    "type": "boolean",
                    "description": "Ignore 2-space Markdown hard breaks when filename ends with .md (default true).",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "normalize_text_hygiene",
        "description": "Normalize BOM, line endings (lf/crlf), trailing whitespace, and final newline with exact diff statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Input text buffer.",
                },
                "target_eol": {
                    "type": "string",
                    "enum": ["lf", "crlf"],
                    "description": "Desired line ending style (default lf).",
                },
                "strip_bom": {
                    "type": "boolean",
                    "description": "Remove leading UTF-8 BOM (default true).",
                },
                "add_bom": {
                    "type": "boolean",
                    "description": "Ensure leading UTF-8 BOM when strip_bom is false (default false).",
                },
                "trim_trailing": {
                    "type": "boolean",
                    "description": "Trim trailing spaces and tabs on each line (default true).",
                },
                "ensure_final_newline": {
                    "type": "boolean",
                    "description": "Append trailing EOL if non-empty text lacks one (default true).",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "batch_audit_buffers",
        "description": "Audit multiple named text buffers and return per-file findings plus aggregate summary metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "object",
                    "description": "Mapping of filename to text content.",
                },
            },
            "required": ["files"],
        },
    },
    {
        "name": "recommend_eol_policy",
        "description": "Recommend cross-OS line-ending and BOM settings for a given filename or extension.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "Filename or path to classify.",
                },
            },
            "required": ["filename"],
        },
    },
]


def _count_line_endings(text: str) -> dict[str, int]:
    crlf_count = text.count(CRLF)
    without_crlf = text.replace(CRLF, "")
    lf_count = without_crlf.count(LF)
    cr_count = without_crlf.count(CR)
    return {"crlf": crlf_count, "lf": lf_count, "cr": cr_count}


def _extract_basename_and_ext(filename: str) -> tuple[str, str]:
    clean = filename.strip().replace(chr(92), "/")
    base = clean.rsplit("/", 1)[-1].lower()
    if "." in base and not base.startswith("."):
        ext = "." + base.rsplit(".", 1)[-1]
    elif base.count(".") > 1:
        ext = "." + base.rsplit(".", 1)[-1]
    else:
        ext = ""
    return base, ext


def recommend_eol_policy(filename: str) -> dict[str, Any]:
    """Recommend cross-OS EOL and BOM policy for a filename."""
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("filename must be a non-empty string")
    base, ext = _extract_basename_and_ext(filename)
    if ext in CRLF_EXTS:
        bom = ext == ".ps1"
        return {
            "filename": filename,
            "recommended_eol": "crlf",
            "recommended_bom": bom,
            "reason": f"Windows script extension '{ext}' expects CRLF line endings.",
        }
    if base in LF_BASENAMES or ext in LF_EXTS:
        return {
            "filename": filename,
            "recommended_eol": "lf",
            "recommended_bom": False,
            "reason": "Cross-OS source/config/script format expects UTF-8 without BOM and LF.",
        }
    return {
        "filename": filename,
        "recommended_eol": "lf",
        "recommended_bom": False,
        "reason": "Default cross-OS portable policy is UTF-8 without BOM and LF.",
    }


def inspect_text_hygiene(
    text: str,
    filename: str | None = None,
    allow_trailing_spaces_md: bool = True,
) -> dict[str, Any]:
    """Inspect a text buffer for BOM, EOL, trailing whitespace, and final newline issues."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    has_bom = text.startswith(UTF8_BOM)
    body = text[1:] if has_bom else text
    eols = _count_line_endings(body)
    present_styles = [name for name, count in eols.items() if count > 0]
    mixed_eol = len(present_styles) > 1

    policy = recommend_eol_policy(filename) if filename else None
    is_md = bool(filename and filename.lower().endswith(".md"))
    has_shebang = body.startswith("#!")

    lines = body.replace(CRLF, LF).replace(CR, LF).split(LF)
    if body.endswith((LF, CR)):
        lines = lines[:-1]

    trailing_space_lines: list[int] = []
    tab_indent_lines: list[int] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.rstrip(" \t")
        if len(stripped) < len(line):
            suffix = line[len(stripped) :]
            if is_md and allow_trailing_spaces_md and suffix == "  ":
                continue
            trailing_space_lines.append(idx)
        if line.startswith("\t"):
            tab_indent_lines.append(idx)

    missing_final_newline = bool(body) and not body.endswith((LF, CR))
    findings: list[dict[str, Any]] = []

    if has_bom:
        if has_shebang:
            findings.append(
                {
                    "code": "BOM_WITH_SHEBANG",
                    "severity": "error",
                    "message": "UTF-8 BOM before '#!' breaks script execution on Linux/WSL.",
                }
            )
        elif policy and not policy["recommended_bom"]:
            findings.append(
                {
                    "code": "UNEXPECTED_UTF8_BOM",
                    "severity": "warning",
                    "message": f"Unexpected UTF-8 BOM for '{filename}'.",
                }
            )
        elif policy is None:
            findings.append(
                {
                    "code": "UTF8_BOM_PRESENT",
                    "severity": "warning",
                    "message": "Leading UTF-8 BOM detected.",
                }
            )

    if mixed_eol:
        findings.append(
            {
                "code": "MIXED_LINE_ENDINGS",
                "severity": "error",
                "message": f"Mixed line endings detected: {eols}.",
            }
        )
    elif has_shebang and (eols["crlf"] > 0 or eols["cr"] > 0):
        findings.append(
            {
                "code": "CRLF_ON_SHEBANG_SCRIPT",
                "severity": "error",
                "message": "Shebang script uses CRLF/CR line endings which fail under WSL.",
            }
        )
    elif policy and policy["recommended_eol"] == "lf" and eols["crlf"] > 0:
        findings.append(
            {
                "code": "UNEXPECTED_CRLF",
                "severity": "warning",
                "message": f"CRLF line endings found in '{filename}' (expected LF).",
            }
        )
    elif eols["cr"] > 0:
        findings.append(
            {
                "code": "LEGACY_CR_ENDING",
                "severity": "warning",
                "message": "Legacy bare CR line endings detected.",
            }
        )

    if trailing_space_lines:
        findings.append(
            {
                "code": "TRAILING_WHITESPACE",
                "severity": "warning",
                "message": f"Trailing whitespace on line(s): {trailing_space_lines[:10]}.",
                "lines": trailing_space_lines,
            }
        )
    if missing_final_newline:
        findings.append(
            {
                "code": "MISSING_FINAL_NEWLINE",
                "severity": "info",
                "message": "Non-empty buffer does not end with a newline.",
            }
        )
    if tab_indent_lines and filename and filename.lower().endswith(".py"):
        findings.append(
            {
                "code": "TAB_INDENT_IN_PYTHON",
                "severity": "warning",
                "message": f"Leading tabs in Python file on line(s): {tab_indent_lines[:10]}.",
            }
        )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    dominant = present_styles[0] if len(present_styles) == 1 else ("mixed" if mixed_eol else "none")
    return {
        "filename": filename,
        "has_bom": has_bom,
        "line_count": len(lines),
        "eol_counts": eols,
        "dominant_eol": dominant,
        "trailing_space_count": len(trailing_space_lines),
        "missing_final_newline": missing_final_newline,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def normalize_text_hygiene(
    text: str,
    target_eol: str = "lf",
    strip_bom: bool = True,
    add_bom: bool = False,
    trim_trailing: bool = True,
    ensure_final_newline: bool = True,
) -> dict[str, Any]:
    """Normalize BOM, line endings, trailing whitespace, and final newline."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    eol_mode = target_eol.strip().lower() if isinstance(target_eol, str) else ""
    if eol_mode not in TARGET_EOLS:
        raise ValueError(f"target_eol must be one of {TARGET_EOLS}")

    bom_removed = False
    bom_added = False
    working = text
    if working.startswith(UTF8_BOM):
        if strip_bom:
            working = working[1:]
            bom_removed = True
    elif add_bom and not strip_bom:
        working = UTF8_BOM + working
        bom_added = True

    before_eols = _count_line_endings(working.lstrip(UTF8_BOM))
    had_bom_prefix = working.startswith(UTF8_BOM)
    payload = working[1:] if had_bom_prefix else working

    normalized_lf = payload.replace(CRLF, LF).replace(CR, LF)
    lines = normalized_lf.split(LF)
    trailing_lines_trimmed = 0
    if trim_trailing:
        new_lines: list[str] = []
        for line in lines:
            trimmed = line.rstrip(" \t")
            if len(trimmed) < len(line):
                trailing_lines_trimmed += 1
            new_lines.append(trimmed)
        lines = new_lines

    rebuilt = LF.join(lines)
    newline_added = False
    if ensure_final_newline and rebuilt and not rebuilt.endswith(LF):
        rebuilt += LF
        newline_added = True

    sep = CRLF if eol_mode == "crlf" else LF
    if sep == CRLF:
        rebuilt = rebuilt.replace(LF, CRLF)
    final_text = (UTF8_BOM + rebuilt) if had_bom_prefix else rebuilt

    converted_eols = before_eols["crlf"] + before_eols["cr"] if eol_mode == "lf" else before_eols["lf"] + before_eols["cr"]
    return {
        "changed": final_text != text,
        "target_eol": eol_mode,
        "bom_removed": bom_removed,
        "bom_added": bom_added,
        "eols_converted": converted_eols,
        "trailing_lines_trimmed": trailing_lines_trimmed,
        "final_newline_added": newline_added,
        "text": final_text,
    }


def batch_audit_buffers(files: dict[str, str]) -> dict[str, Any]:
    """Audit multiple named text buffers and return aggregate results."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object mapping filenames to text")

    reports: dict[str, dict[str, Any]] = {}
    failed_files: list[str] = []
    total_errors = 0
    total_warnings = 0

    for fname in sorted(files):
        content = files[fname]
        if not isinstance(content, str):
            raise ValueError(f"content for '{fname}' must be a string")
        rep = inspect_text_hygiene(content, filename=fname)
        reports[fname] = rep
        total_errors += rep["counts"]["error"]
        total_warnings += rep["counts"]["warning"]
        if rep["status"] == "fail":
            failed_files.append(fname)

    return {
        "file_count": len(reports),
        "failed_count": len(failed_files),
        "failed_files": failed_files,
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "status": "pass" if total_errors == 0 else "fail",
        "reports": reports,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "inspect_text_hygiene":
        return inspect_text_hygiene(
            text=args["text"],
            filename=args.get("filename"),
            allow_trailing_spaces_md=bool(args.get("allow_trailing_spaces_md", True)),
        )
    if name == "normalize_text_hygiene":
        return normalize_text_hygiene(
            text=args["text"],
            target_eol=args.get("target_eol", "lf"),
            strip_bom=bool(args.get("strip_bom", True)),
            add_bom=bool(args.get("add_bom", False)),
            trim_trailing=bool(args.get("trim_trailing", True)),
            ensure_final_newline=bool(args.get("ensure_final_newline", True)),
        )
    if name == "batch_audit_buffers":
        return batch_audit_buffers(files=args["files"])
    if name == "recommend_eol_policy":
        return recommend_eol_policy(filename=args["filename"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UTF-8 BOM, CRLF & Trailing-Space Doctor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
