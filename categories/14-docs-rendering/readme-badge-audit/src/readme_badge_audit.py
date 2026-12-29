"""Open-Source README Structure & Quality QA (开源项目 README 结构与完整度体检器).

Pure Python 3.12 standard-library plugin providing:
- README completeness scoring across essential open-source sections
- Stale placeholder, code-fence, and bilingual coverage checks
- Relative link, badge/image alt-text, and unsafe-scheme auditing
- Bilingual README skeleton generation and QA scorecard rendering
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-readme-badge-audit"

_SECTION_RUBRIC: list[tuple[str, int, tuple[str, ...]]] = [
    ("overview", 15, ("overview", "about", "introduction", "summary", "简介", "概述", "介绍")),
    ("installation", 18, ("install", "installation", "setup", "quick start", "getting started", "安装", "快速开始")),
    ("usage", 22, ("usage", "example", "cli", "how to use", "用法", "示例", "命令行")),
    ("api_features", 18, ("api", "features", "tools", "commands", "reference", "功能", "工具", "接口")),
    ("testing", 15, ("test", "testing", "pytest", "verification", "测试", "验证")),
    ("license", 12, ("license", "licence", "copyright", "协议", "许可")),
]

_PLACEHOLDER_PAT = r"\b(?:TODO|TBD|FIXME|XXX)\b|lorem\s+ipsum|<your[-_a-z0-9]*>|example\s+placeholder"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_readme",
        "description": "Score README completeness, placeholders, code fences, and bilingual coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "require_bilingual": {"type": "boolean", "default": False},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_readme_links",
        "description": "Check relative links against known files, unsafe schemes, and image alt text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "known_files": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "generate_readme_skeleton",
        "description": "Generate a bilingual README skeleton for python, cli, or mcp_plugin projects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_name": {"type": "string"},
                "project_type": {"type": "string", "enum": ["python", "cli", "mcp_plugin"], "default": "python"},
                "license_name": {"type": "string", "default": "MIT"},
            },
            "required": ["project_name"],
        },
    },
    {
        "name": "render_audit_report_markdown",
        "description": "Render the README quality scorecard and checklist as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "require_bilingual": {"type": "boolean", "default": False},
                "title": {"type": "string", "default": "README Quality Audit"},
            },
            "required": ["markdown"],
        },
    },
]


def _extract_headings_and_fences(markdown: str) -> tuple[list[tuple[int, str]], int, bool]:
    headings: list[tuple[int, str]] = []
    unlabeled_fences = 0
    in_fence = False
    for line in markdown.replace("\r\n", "\n").splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            if not in_fence:
                if not s[3:].strip():
                    unlabeled_fences += 1
                in_fence = True
            else:
                in_fence = False
            continue
        if in_fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", s)
        if m:
            headings.append((len(m.group(1)), m.group(2).strip()))
    return headings, unlabeled_fences, in_fence


def audit_readme(markdown: str, require_bilingual: bool = False) -> dict[str, Any]:
    """Audit README structure, section coverage, placeholders, and bilingual balance."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    headings, unlabeled_fences, unclosed_fence = _extract_headings_and_fences(markdown)
    heading_texts = [h[1].lower() for h in headings]
    full_low = markdown.lower()

    has_h1 = any(lv == 1 for lv, _ in headings)
    findings: list[dict[str, str]] = []
    score = 0
    section_status: dict[str, bool] = {}

    if not has_h1:
        findings.append({"severity": "warning", "code": "MISSING_H1", "message": "README should begin with a single H1 project title."})

    for key, weight, aliases in _SECTION_RUBRIC:
        present = any(any(a in ht for a in aliases) for ht in heading_texts)
        if not present and key == "license" and re.search(r"\b(?:mit|apache[- ]2\.0|bsd|isc)\s+license\b", full_low):
            present = True
        section_status[key] = present
        if present:
            score += weight
        else:
            sev = "warning" if key in ("installation", "usage", "license") else "info"
            findings.append({"severity": sev, "code": f"MISSING_{key.upper()}", "message": f"Missing recommended section: {key}."})

    placeholders: list[dict[str, Any]] = []
    for line_no, line in enumerate(markdown.splitlines(), start=1):
        for m in re.finditer(_PLACEHOLDER_PAT, line, re.IGNORECASE):
            placeholders.append({"line": line_no, "text": m.group(0)})
    if placeholders:
        score = max(0, score - min(20, len(placeholders) * 5))
        findings.append({"severity": "warning", "code": "STALE_PLACEHOLDERS", "message": f"Found {len(placeholders)} stale placeholder(s)."})

    if unclosed_fence:
        score = max(0, score - 15)
        findings.append({"severity": "error", "code": "UNCLOSED_CODE_FENCE", "message": "Unclosed fenced code block detected."})
    if unlabeled_fences:
        score = max(0, score - min(10, unlabeled_fences * 3))
        findings.append({"severity": "info", "code": "UNLABELED_CODE_FENCE", "message": f"{unlabeled_fences} code fence(s) missing language tag."})

    has_zh = bool(re.search(r"[\u4e00-\u9fff]", markdown))
    has_en = bool(re.search(r"[A-Za-z]{3,}", markdown))
    bilingual = has_zh and has_en
    if require_bilingual and not bilingual:
        score = max(0, score - 10)
        findings.append({"severity": "warning", "code": "NOT_BILINGUAL", "message": "README is missing either English or Chinese content."})

    score = max(0, min(100, score))
    if score >= 90:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 60:
        grade = "C"
    else:
        grade = "D"

    return {
        "score": score,
        "grade": grade,
        "has_h1": has_h1,
        "bilingual": bilingual,
        "section_status": section_status,
        "missing_sections": [k for k, v in section_status.items() if not v],
        "placeholder_count": len(placeholders),
        "placeholders": placeholders,
        "unclosed_fence": unclosed_fence,
        "unlabeled_fences": unlabeled_fences,
        "finding_count": len(findings),
        "findings": findings,
    }


def audit_readme_links(
    markdown: str,
    known_files: list[str] | None = None,
) -> dict[str, Any]:
    """Audit README links, unsafe URLs, and image/badge alt text."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    file_set = {posixpath.normpath(f.replace("\\", "/")).lstrip("./").lower() for f in (known_files or [])}
    missing_alt: list[dict[str, Any]] = []
    unsafe_urls: list[dict[str, Any]] = []
    broken_rel: list[dict[str, Any]] = []
    external_count = 0
    badge_count = 0
    in_fence = False

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        clean = re.sub(r"`[^`]+`", "", line)
        for m_img in re.finditer(r"!\[([^\]]*)\]\(([^)\s]+)\)", clean):
            alt, src = m_img.group(1).strip(), m_img.group(2).strip()
            badge_count += 1
            if not alt:
                missing_alt.append({"line": line_no, "src": src})
            if src.lower().startswith(("javascript:", "vbscript:")):
                unsafe_urls.append({"line": line_no, "url": src})
        for m_lnk in re.finditer(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)", clean):
            target = m_lnk.group(2).strip()
            low = target.lower()
            if low.startswith(("javascript:", "vbscript:", "data:")):
                unsafe_urls.append({"line": line_no, "url": target})
                continue
            if low.startswith(("https://", "http://", "mailto:")):
                external_count += 1
                continue
            if target.startswith("#"):
                continue
            if file_set:
                norm_target = posixpath.normpath(target.partition("#")[0].replace("\\", "/")).lstrip("./").lower()
                if norm_target not in file_set:
                    broken_rel.append({"line": line_no, "target": target})

    valid = not unsafe_urls and not broken_rel
    return {
        "valid": valid,
        "badge_or_image_count": badge_count,
        "external_link_count": external_count,
        "missing_alt_count": len(missing_alt),
        "unsafe_count": len(unsafe_urls),
        "broken_relative_count": len(broken_rel),
        "missing_alt": missing_alt,
        "unsafe_urls": unsafe_urls,
        "broken_relative_links": broken_rel,
    }


def generate_readme_skeleton(
    project_name: str,
    project_type: str = "python",
    license_name: str = "MIT",
) -> dict[str, Any]:
    """Generate a clean bilingual README skeleton tailored to project type."""
    if project_type not in ("python", "cli", "mcp_plugin"):
        raise ValueError(f"Unsupported project_type: {project_type}")
    slug = re.sub(r"[^a-z0-9-]+", "-", project_name.strip().lower()).strip("-") or "project"
    mod = slug.replace("-", "_")

    if project_type == "mcp_plugin":
        usage_block = f"```bash\npython -m src.{mod} --list-tools\n```"
        features = "| Tool | Description (EN) | 说明 (ZH) |\n| --- | --- | --- |\n| `main_tool` | Core capability. | 核心功能。 |"
    elif project_type == "cli":
        usage_block = f"```bash\npython -m {mod} --help\n```"
        features = "- Fast command-line workflow / 高效命令行工作流\n- Deterministic JSON output / 确定性 JSON 输出"
    else:
        usage_block = f"```python\nimport {mod}\n```"
        features = "- Zero unnecessary dependencies / 轻量零多余依赖\n- Typed public API / 类型化公共接口"

    lines = [
        f"# {project_name}",
        "",
        "## Overview / 简介",
        "",
        f"Concise description of `{project_name}` and its purpose.",
        "",
        "## Installation / 安装",
        "",
        "```bash",
        f"python -m pip install {slug}",
        "```",
        "",
        "## Features & API / 功能与接口",
        "",
        features,
        "",
        "## Usage / 用法",
        "",
        usage_block,
        "",
        "## Testing / 测试",
        "",
        "```bash",
        "python -m pytest -q",
        "```",
        "",
        "## License / 许可协议",
        "",
        f"Released under the {license_name} License.",
    ]
    return {"project_name": project_name, "project_type": project_type, "markdown": "\n".join(lines)}


def render_audit_report_markdown(
    markdown: str,
    require_bilingual: bool = False,
    title: str = "README Quality Audit",
) -> dict[str, Any]:
    """Render the README audit scorecard and fix checklist as Markdown."""
    res = audit_readme(markdown, require_bilingual=require_bilingual)
    lines = [
        f"# {title}",
        "",
        f"- **Score:** `{res['score']}/100` (Grade **{res['grade']}**)",
        f"- **Bilingual:** {'Yes' if res['bilingual'] else 'No'} | **Placeholders:** `{res['placeholder_count']}`",
        "",
        "## Section Checklist",
        "",
        "| Section | Present |",
        "| --- | --- |",
    ]
    for sec, present in res["section_status"].items():
        lines.append(f"| `{sec}` | {'Yes' if present else 'No'} |")
    if res["findings"]:
        lines.extend(["", "## Findings", ""])
        for f in res["findings"]:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['code']}`: {f['message']}")
    return {"score": res["score"], "grade": res["grade"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "audit_readme":
        return audit_readme(markdown=args.get("markdown", ""), require_bilingual=bool(args.get("require_bilingual", False)))
    if name == "audit_readme_links":
        return audit_readme_links(markdown=args.get("markdown", ""), known_files=args.get("known_files"))
    if name == "generate_readme_skeleton":
        return generate_readme_skeleton(
            project_name=args.get("project_name", "Demo Project"),
            project_type=args.get("project_type", "python"),
            license_name=args.get("license_name", "MIT"),
        )
    if name == "render_audit_report_markdown":
        return render_audit_report_markdown(
            markdown=args.get("markdown", ""),
            require_bilingual=bool(args.get("require_bilingual", False)),
            title=args.get("title", "README Quality Audit"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Open-Source README Structure & Quality QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
