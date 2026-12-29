"""Pure-stdlib SKILL.md YAML-subset frontmatter, structure, and link linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-skill-front-linter"

_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_TRIGGER_HINTS: tuple[str, ...] = (
    "use when", "activate for", "when the user", "when asked", "triggers",
    "用于", "适用于", "当用户", "触发",
)
_UNSAFE_SCHEMES: tuple[str, ...] = ("java" + "script:", "vb" + "script:", "data:text/html")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_skill_frontmatter",
        "description": "Parse YAML-subset frontmatter and Markdown body from a SKILL.md document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "lint_skill_structure",
        "description": "Validate SKILL.md required frontmatter, naming, headings, sections, and code fences.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "max_name_length": {"type": "integer"},
                "max_desc_length": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "check_relative_links",
        "description": "Check Markdown inline links for unsafe schemes and broken relative file targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "available_files": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["content"],
        },
    },
    {
        "name": "score_discoverability",
        "description": "Score SKILL.md discoverability (0-100, grade A-F) based on triggers, structure, and examples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "suggest_skill_fixes",
        "description": "Produce actionable auto-fix suggestions and normalized frontmatter YAML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "available_files": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["content"],
        },
    },
]


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if not val:
        return ""
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    lower = val.lower()
    if lower in ("true", "yes"):
        return True
    if lower in ("false", "no"):
        return False
    if lower in ("null", "none", "~"):
        return None
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [str(_parse_scalar(part)) for part in inner.split(",")]
    if re.match(r"^-?\d+$", val):
        return int(val)
    if re.match(r"^-?\d+\.\d+$", val):
        return float(val)
    return val


def parse_skill_frontmatter(content: str) -> dict[str, Any]:
    """Parse YAML-subset frontmatter delimited by --- lines."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return {
            "has_frontmatter": False,
            "frontmatter": {},
            "body": content,
            "parse_errors": ["Missing opening '---' frontmatter delimiter"],
        }

    end_idx = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx == -1:
        return {
            "has_frontmatter": False,
            "frontmatter": {},
            "body": content,
            "parse_errors": ["Missing closing '---' frontmatter delimiter"],
        }

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])
    data: dict[str, Any] = {}
    errors: list[str] = []
    i = 0
    while i < len(fm_lines):
        raw = fm_lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if ":" not in raw:
            errors.append(f"Line {i + 2}: expected 'key: value', got {stripped!r}")
            i += 1
            continue
        key, rest = raw.split(":", 1)
        k = key.strip()
        v_raw = rest.strip()
        if not k:
            errors.append(f"Line {i + 2}: empty frontmatter key")
            i += 1
            continue
        if v_raw in (">", "|", ">-", "|-"):
            folded: list[str] = []
            i += 1
            while i < len(fm_lines) and (fm_lines[i].startswith((" ", "\t")) or not fm_lines[i].strip()):
                if fm_lines[i].strip():
                    folded.append(fm_lines[i].strip())
                i += 1
            data[k] = (" " if v_raw.startswith(">") else "\n").join(folded)
            continue
        if not v_raw:
            items: list[str] = []
            j = i + 1
            while j < len(fm_lines) and fm_lines[j].lstrip().startswith("- "):
                items.append(str(_parse_scalar(fm_lines[j].lstrip()[2:])))
                j += 1
            if items:
                data[k] = items
                i = j
                continue
            data[k] = ""
            i += 1
            continue
        data[k] = _parse_scalar(v_raw)
        i += 1

    return {
        "has_frontmatter": True,
        "frontmatter": data,
        "body": body,
        "parse_errors": errors,
    }


def _scan_body_structure(body: str) -> dict[str, Any]:
    headings: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_count = 0
    unclosed_fence_line: int | None = None
    heading_skips: list[str] = []
    prev_level = 0
    code_block_count = 0

    for lineno, line in enumerate(body.splitlines(), start=1):
        fm = _FENCE_RE.match(line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_count = len(marker)
                unclosed_fence_line = lineno
            elif marker[0] == fence_char and len(marker) >= fence_count:
                in_fence = False
                fence_char = ""
                fence_count = 0
                unclosed_fence_line = None
                code_block_count += 1
            continue
        if in_fence:
            continue
        hm = _HEADING_RE.match(line)
        if hm:
            level = len(hm.group(1))
            title = hm.group(2).strip()
            if prev_level and level > prev_level + 1:
                heading_skips.append(f"Body line {lineno}: jumped from H{prev_level} to H{level} ({title})")
            prev_level = level
            headings.append({"level": level, "title": title, "line": lineno})

    return {
        "headings": headings,
        "unclosed_fence_line": unclosed_fence_line,
        "heading_skips": heading_skips,
        "code_block_count": code_block_count,
    }


def lint_skill_structure(
    content: str,
    max_name_length: int = 64,
    max_desc_length: int = 500,
) -> dict[str, Any]:
    """Validate SKILL.md frontmatter, sections, headings, and code fences."""
    parsed = parse_skill_frontmatter(content)
    fm = parsed["frontmatter"]
    errors: list[str] = list(parsed["parse_errors"])
    warnings: list[str] = []

    name = str(fm.get("name", "")).strip()
    if not name:
        errors.append("Missing required frontmatter field: 'name'")
    else:
        if len(name) > max_name_length:
            errors.append(f"name length ({len(name)}) exceeds max ({max_name_length})")
        if not _NAME_RE.match(name):
            warnings.append(f"name '{name}' should use lowercase kebab-case")

    desc = str(fm.get("description", "")).strip()
    if not desc:
        errors.append("Missing required frontmatter field: 'description'")
    else:
        if len(desc) < 20:
            warnings.append("description is very short (<20 chars); add clear trigger guidance")
        if len(desc) > max_desc_length:
            errors.append(f"description length ({len(desc)}) exceeds max ({max_desc_length})")
        if not any(h in desc.lower() for h in _TRIGGER_HINTS):
            warnings.append("description lacks explicit trigger phrase (e.g. 'Use when ...')")

    struct = _scan_body_structure(parsed["body"])
    if struct["unclosed_fence_line"] is not None:
        errors.append(f"Unclosed fenced code block opened at body line {struct['unclosed_fence_line']}")
    warnings.extend(struct["heading_skips"])

    heading_titles = " ".join(h["title"].lower() for h in struct["headings"])
    if not struct["headings"]:
        warnings.append("Body contains no Markdown headings")
    if not any(k in heading_titles for k in ("workflow", "steps", "usage", "流程", "步骤", "用法")):
        warnings.append("Consider adding a Workflow / Steps / Usage section")
    if not any(k in heading_titles for k in ("example", "sample", "示例", "范例")):
        warnings.append("Consider adding an Examples section")

    return {
        "valid": len(errors) == 0,
        "name": name,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "heading_count": len(struct["headings"]),
        "code_block_count": struct["code_block_count"],
    }


def check_relative_links(content: str, available_files: list[str] | None = None) -> dict[str, Any]:
    """Audit inline Markdown links for broken relative targets and unsafe schemes."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    file_set = {str(p).replace("\\", "/").lstrip("./") for p in (available_files or [])}
    check_files = available_files is not None

    external: list[str] = []
    relative: list[str] = []
    broken: list[dict[str, str]] = []
    unsafe: list[dict[str, str]] = []

    for match in _LINK_RE.finditer(content):
        text, target = match.group(1), match.group(2).strip()
        lower = target.lower()
        if any(lower.startswith(s) for s in _UNSAFE_SCHEMES):
            unsafe.append({"text": text, "target": target, "reason": "unsafe_scheme"})
            continue
        if lower.startswith("#"):
            continue
        if lower.startswith(("http://", "https://", "mailto:")):
            external.append(target)
            continue
        clean = target.split("#", 1)[0].split("?", 1)[0].replace("\\", "/").lstrip("./")
        relative.append(target)
        if check_files and clean and clean not in file_set:
            broken.append({"text": text, "target": target, "reason": "target_not_found"})

    return {
        "valid": not broken and not unsafe,
        "external_count": len(external),
        "relative_count": len(relative),
        "broken": broken,
        "unsafe": unsafe,
        "external_links": external,
        "relative_links": relative,
    }


def score_discoverability(content: str) -> dict[str, Any]:
    """Score SKILL.md discoverability from 0-100 with grade A-F."""
    lint = lint_skill_structure(content)
    parsed = parse_skill_frontmatter(content)
    fm = parsed["frontmatter"]
    desc = str(fm.get("description", "")).lower()
    body = parsed["body"]

    score = 0
    breakdown: dict[str, int] = {}

    fm_pts = 25 if parsed["has_frontmatter"] and fm.get("name") and fm.get("description") else 0
    breakdown["frontmatter"] = fm_pts
    score += fm_pts

    trigger_pts = 25 if any(h in desc for h in _TRIGGER_HINTS) else (10 if len(desc) >= 20 else 0)
    breakdown["trigger_clarity"] = trigger_pts
    score += trigger_pts

    kw_pts = 15 if len(desc.split()) >= 8 or len(desc) >= 35 else (8 if len(desc) >= 15 else 0)
    breakdown["keyword_density"] = kw_pts
    score += kw_pts

    struct_pts = 20 if lint["heading_count"] >= 2 else (10 if lint["heading_count"] == 1 else 0)
    breakdown["structure"] = struct_pts
    score += struct_pts

    ex_pts = 15 if lint["code_block_count"] >= 1 or "example" in body.lower() or "示例" in body else 0
    breakdown["examples"] = ex_pts
    score += ex_pts

    score = max(0, min(100, score - lint["error_count"] * 10))
    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 60:
        grade = "D"
    else:
        grade = "F"

    return {
        "name": lint["name"],
        "score": score,
        "grade": grade,
        "breakdown": breakdown,
        "errors": lint["errors"],
        "warnings": lint["warnings"],
    }


def suggest_skill_fixes(content: str, available_files: list[str] | None = None) -> dict[str, Any]:
    """Generate concrete fix suggestions and normalized frontmatter YAML."""
    parsed = parse_skill_frontmatter(content)
    lint = lint_skill_structure(content)
    links = check_relative_links(content, available_files=available_files)
    fm = parsed["frontmatter"]

    raw_name = str(fm.get("name", "unnamed-skill")).strip().lower()
    norm_name = re.sub(r"[^a-z0-9]+", "-", raw_name).strip("-") or "unnamed-skill"
    raw_desc = str(fm.get("description", "")).strip()
    norm_desc = raw_desc if raw_desc else "Use when executing this workflow."
    if not any(h in norm_desc.lower() for h in _TRIGGER_HINTS):
        norm_desc = f"Use when {norm_desc[0].lower() + norm_desc[1:]}" if norm_desc else "Use when needed."

    fixes: list[str] = []
    for err in lint["errors"]:
        fixes.append(f"ERROR: {err}")
    for warn in lint["warnings"]:
        fixes.append(f"IMPROVE: {warn}")
    for b in links["broken"]:
        fixes.append(f"LINK: Fix or remove broken relative link '{b['target']}'")
    for u in links["unsafe"]:
        fixes.append(f"SECURITY: Remove unsafe link scheme '{u['target']}'")

    yaml_lines = [
        "---",
        f"name: {norm_name}",
        f'description: "{norm_desc.replace(chr(34), chr(39))}"',
        "---",
    ]
    return {
        "fix_count": len(fixes),
        "fixes": fixes,
        "normalized_frontmatter": "\n".join(yaml_lines),
        "lint_valid": lint["valid"] and links["valid"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_skill_frontmatter":
            res = parse_skill_frontmatter(args["content"])
        elif tool_name == "lint_skill_structure":
            res = lint_skill_structure(
                args["content"],
                max_name_length=int(args.get("max_name_length", 64)),
                max_desc_length=int(args.get("max_desc_length", 500)),
            )
        elif tool_name == "check_relative_links":
            res = check_relative_links(args["content"], available_files=args.get("available_files"))
        elif tool_name == "score_discoverability":
            res = score_discoverability(args["content"])
        elif tool_name == "suggest_skill_fixes":
            res = suggest_skill_fixes(args["content"], available_files=args.get("available_files"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SKILL.md frontmatter and structure linter")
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
