"""Clean-room SuperAI/MCP/DSH plugin scaffold generator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any

PLUGIN_ID = "superai-plugin-scaffold-gen"

_SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
_TOOL_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")

CATEGORIES = frozenset(
    {
        "安全与权限",
        "插件市场与管理",
        "工具与能力",
        "工作流与自动化",
        "会话与消息",
        "记忆",
        "技能包",
        "开发与运行时",
        "浏览器与网页",
        "模型与账号接入",
        "身份与通信",
        "视觉与多模态",
        "通知与集成",
        "文档与渲染",
        "用量与计费",
        "娱乐",
        "语音与音频",
        "远程与移动端",
        "主题与外观",
        "AGI 架构探索",
        "Git 与代码评审",
        "UI 增强",
        "WSL 与 Windows 互操作",
    }
)
EXECUTION_MODES = frozenset({"cloud_mcp", "local_bridge", "hybrid", "skill_md"})
ALLOWED_COMPAT = frozenset({"superai", "mcp", "skill_md", "dsh"})

_MIT_TEXT = """MIT License

Copyright (c) 2026 SuperAI Open-Source Community

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_slug",
        "description": "Validate a plugin slug and compute derived plugin ID, module name, and homepage URL.",
        "inputSchema": {
            "type": "object",
            "required": ["slug"],
            "properties": {
                "slug": {"type": "string"},
            },
        },
    },
    {
        "name": "plan_scaffold",
        "description": "Generate a clean-room SuperAI plugin file map in memory without writing to disk.",
        "inputSchema": {
            "type": "object",
            "required": [
                "slug",
                "name_en",
                "name_zh",
                "category",
                "execution_mode",
                "summary_en",
                "summary_zh",
                "intent_tags",
            ],
            "properties": {
                "slug": {"type": "string"},
                "name_en": {"type": "string"},
                "name_zh": {"type": "string"},
                "category": {"type": "string"},
                "execution_mode": {"type": "string", "enum": sorted(EXECUTION_MODES)},
                "summary_en": {"type": "string"},
                "summary_zh": {"type": "string"},
                "intent_tags": {"type": "array", "items": {"type": "string"}},
                "version": {"type": "string", "default": "1.0.0"},
                "compat": {"type": "array", "items": {"type": "string"}},
                "tool_name": {"type": "string", "default": "run_action"},
            },
        },
    },
    {
        "name": "write_scaffold",
        "description": "Write a generated clean-room plugin scaffold safely into output_dir/<slug>.",
        "inputSchema": {
            "type": "object",
            "required": [
                "output_dir",
                "slug",
                "name_en",
                "name_zh",
                "category",
                "execution_mode",
                "summary_en",
                "summary_zh",
                "intent_tags",
            ],
            "properties": {
                "output_dir": {"type": "string"},
                "slug": {"type": "string"},
                "name_en": {"type": "string"},
                "name_zh": {"type": "string"},
                "category": {"type": "string"},
                "execution_mode": {"type": "string", "enum": sorted(EXECUTION_MODES)},
                "summary_en": {"type": "string"},
                "summary_zh": {"type": "string"},
                "intent_tags": {"type": "array", "items": {"type": "string"}},
                "version": {"type": "string", "default": "1.0.0"},
                "compat": {"type": "array", "items": {"type": "string"}},
                "tool_name": {"type": "string", "default": "run_action"},
                "overwrite": {"type": "boolean", "default": False},
            },
        },
    },
]


def validate_slug(slug: str) -> dict[str, Any]:
    raw = str(slug or "").strip()
    errors: list[str] = []
    if not _SLUG_RE.match(raw):
        errors.append("slug must match ^[a-z][a-z0-9-]{1,30}$")
    if "--" in raw or raw.endswith("-"):
        errors.append("slug must not end with '-' or contain '--'")
    mod_name = raw.replace("-", "_")
    return {
        "valid": len(errors) == 0,
        "slug": raw,
        "plugin_id": f"superai-{raw}",
        "module_name": mod_name,
        "homepage": f"https://superai.fan/plugins/{raw}",
        "errors": errors,
    }


def _render_module(plugin_id: str, name_en: str, tool_name: str) -> str:
    return (
        f'"""{name_en} clean-room plugin module."""\n\n'
        "from __future__ import annotations\n\n"
        "import argparse\n"
        "import json\n"
        "import sys\n"
        "from typing import Any\n\n"
        f'PLUGIN_ID = "{plugin_id}"\n\n'
        "TOOL_SPEC: list[dict[str, Any]] = [\n"
        "    {\n"
        f'        "name": "{tool_name}",\n'
        f'        "description": "Execute primary action for {name_en}.",\n'
        '        "inputSchema": {\n'
        '            "type": "object",\n'
        '            "properties": {\n'
        '                "text": {"type": "string", "default": ""},\n'
        "            },\n"
        "        },\n"
        "    }\n"
        "]\n\n\n"
        "def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:\n"
        "    args = arguments or {}\n"
        '    if not isinstance(args, dict):\n'
        '        return {"ok": False, "error": "arguments must be a JSON object"}\n'
        f'    if tool_name == "{tool_name}":\n'
        '        text = str(args.get("text", ""))\n'
        '        return {"ok": True, "result": {"echo": text, "length": len(text)}}\n'
        '    return {"ok": False, "error": f"Unknown tool: {tool_name}"}\n\n\n'
        "def main(argv: list[str] | None = None) -> int:\n"
        f'    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="{name_en}")\n'
        '    parser.add_argument("--list-tools", action="store_true")\n'
        '    parser.add_argument("--tool", type=str)\n'
        '    parser.add_argument("--args", type=str, default="{}")\n'
        "    ns = parser.parse_args(argv)\n"
        "    if ns.list_tools:\n"
        '        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))\n'
        "        return 0\n"
        "    if not ns.tool:\n"
        "        parser.print_help(sys.stderr)\n"
        "        return 2\n"
        "    try:\n"
        "        parsed = json.loads(ns.args)\n"
        "    except json.JSONDecodeError as exc:\n"
        '        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))\n'
        "        return 1\n"
        "    out = handle_tool(ns.tool, parsed)\n"
        "    print(json.dumps(out, ensure_ascii=False, indent=2))\n"
        '    return 0 if out.get("ok") else 1\n\n\n'
        'if __name__ == "__main__":\n'
        "    raise SystemExit(main())\n"
    )


def _render_test(plugin_id: str, mod_name: str, tool_name: str) -> str:
    return (
        f'"""Tests for {plugin_id}."""\n\n'
        "from __future__ import annotations\n\n"
        "import json\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "ROOT = Path(__file__).resolve().parents[1]\n"
        'sys.path.insert(0, str(ROOT / "src"))\n\n'
        f"import {mod_name} as mod  # noqa: E402\n\n\n"
        "def test_manifest_valid() -> None:\n"
        '    data = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))\n'
        f'    assert data["id"] == mod.PLUGIN_ID == "{plugin_id}"\n'
        '    assert data["license"] == "MIT"\n'
        "    assert len(data) == 14\n\n\n"
        "def test_primary_tool() -> None:\n"
        f'    res = mod.handle_tool("{tool_name}", {{"text": "hello"}})\n'
        '    assert res["ok"] is True\n'
        '    assert res["result"] == {"echo": "hello", "length": 5}\n\n\n'
        "def test_unknown_tool() -> None:\n"
        '    res = mod.handle_tool("missing", {})\n'
        '    assert res["ok"] is False\n\n\n'
        "def test_cli_list_tools(capsys) -> None:\n"
        '    assert mod.main(["--list-tools"]) == 0\n'
        "    out = json.loads(capsys.readouterr().out)\n"
        f'    assert out["plugin_id"] == "{plugin_id}"\n'
    )


def _render_readme(manifest: dict[str, Any], mod_name: str, tool_name: str) -> str:
    return (
        f"# {manifest['name_en']} / {manifest['name_zh']}\n\n"
        f"**ID:** `{manifest['id']}`  \n"
        f"**Category:** {manifest['category']}  \n"
        f"**Execution Mode:** `{manifest['execution_mode']}`  \n"
        f"**Compat:** {', '.join(f'`{c}`' for c in manifest['compat'])}  \n"
        f"**License:** {manifest['license']}\n\n"
        "## Overview / 简介\n\n"
        f"{manifest['summary_en']}\n\n"
        f"{manifest['summary_zh']}\n\n"
        "## CLI Usage / 命令行用法\n\n"
        "```text\n"
        f"python src/{mod_name}.py --list-tools\n"
        f'python src/{mod_name}.py --tool {tool_name} --args \'{{"text":"hello"}}\'\n'
        "```\n\n"
        "## Links & License / 链接与许可证\n\n"
        "- Portal: <https://superai.fan>\n"
        "- Source: <https://github.com/superai-fan>\n"
        "- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)\n"
    )


def plan_scaffold(
    slug: str,
    name_en: str,
    name_zh: str,
    category: str,
    execution_mode: str,
    summary_en: str,
    summary_zh: str,
    intent_tags: list[str],
    version: str = "1.0.0",
    compat: list[str] | None = None,
    tool_name: str = "run_action",
) -> dict[str, Any]:
    slug_info = validate_slug(slug)
    if not slug_info["valid"]:
        raise ValueError("; ".join(slug_info["errors"]))
    if category not in CATEGORIES:
        raise ValueError(f"Unsupported category: {category}")
    if execution_mode not in EXECUTION_MODES:
        raise ValueError(f"Unsupported execution_mode: {execution_mode}")
    if not _SEMVER_RE.match(str(version)):
        raise ValueError("version must be valid SemVer X.Y.Z")
    if not _TOOL_RE.match(str(tool_name)):
        raise ValueError("tool_name must match ^[a-z][a-z0-9_]{1,40}$")
    if not (2 <= len(name_en.strip()) <= 80 and 2 <= len(name_zh.strip()) <= 80):
        raise ValueError("name_en and name_zh must be 2..80 chars")
    if not (12 <= len(summary_en.strip()) <= 280 and 8 <= len(summary_zh.strip()) <= 200):
        raise ValueError("summary_en must be 12..280 chars and summary_zh 8..200 chars")
    if not isinstance(intent_tags, list) or not (2 <= len(intent_tags) <= 15) or len(intent_tags) != len(set(intent_tags)):
        raise ValueError("intent_tags must contain 2..15 unique strings")

    default_compat = ["superai", "mcp", "dsh"]
    if execution_mode == "skill_md":
        default_compat = ["superai", "skill_md", "mcp", "dsh"]
    eff_compat = list(compat) if compat is not None else default_compat
    if "superai" not in eff_compat or not set(eff_compat).issubset(ALLOWED_COMPAT):
        raise ValueError("compat must be a subset of {superai, mcp, skill_md, dsh} containing 'superai'")

    plugin_id = slug_info["plugin_id"]
    mod_name = slug_info["module_name"]
    manifest = {
        "id": plugin_id,
        "slug": slug_info["slug"],
        "name_en": name_en.strip(),
        "name_zh": name_zh.strip(),
        "version": str(version),
        "category": category,
        "execution_mode": execution_mode,
        "compat": eff_compat,
        "license": "MIT",
        "intent_tags": [str(t).strip() for t in intent_tags],
        "summary_en": summary_en.strip(),
        "summary_zh": summary_zh.strip(),
        "homepage": slug_info["homepage"],
        "zero_trust_verified": True,
    }

    files: dict[str, str] = {
        "superai-plugin.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        "LICENSE": _MIT_TEXT,
        "README.md": _render_readme(manifest, mod_name, tool_name),
        "src/__init__.py": (
            f'"""{manifest["name_en"]} package."""\n\n'
            f"from .{mod_name} import PLUGIN_ID, TOOL_SPEC, handle_tool, main\n\n"
            '__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]\n'
        ),
        f"src/{mod_name}.py": _render_module(plugin_id, manifest["name_en"], tool_name),
        f"tests/test_{mod_name}.py": _render_test(plugin_id, mod_name, tool_name),
    }
    if execution_mode == "skill_md":
        files["SKILL.md"] = (
            f"---\nname: {slug_info['slug']}\ndescription: {manifest['summary_en']}\n---\n\n"
            f"# {manifest['name_en']} / {manifest['name_zh']}\n\n"
            f"{manifest['summary_zh']}\n"
        )

    return {
        "plugin_id": plugin_id,
        "slug": slug_info["slug"],
        "module_name": mod_name,
        "file_count": len(files),
        "file_list": sorted(files.keys()),
        "files": files,
    }


def write_scaffold(output_dir: str, overwrite: bool = False, **kwargs: Any) -> dict[str, Any]:
    plan = plan_scaffold(**kwargs)
    base = Path(output_dir).resolve()
    target_root = (base / plan["slug"]).resolve()
    if not target_root.is_relative_to(base):
        raise ValueError("Resolved target directory escapes output_dir")

    written: list[str] = []
    skipped: list[str] = []
    for rel, content in sorted(plan["files"].items()):
        posix = PurePosixPath(rel)
        if posix.is_absolute() or ".." in posix.parts:
            raise ValueError(f"Unsafe scaffold path: {rel}")
        dest = (target_root / Path(*posix.parts)).resolve()
        if not dest.is_relative_to(target_root):
            raise ValueError(f"Scaffold path escapes target root: {rel}")
        if dest.exists() and not overwrite:
            skipped.append(rel)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        written.append(rel)

    return {
        "plugin_id": plan["plugin_id"],
        "slug": plan["slug"],
        "target_dir": str(target_root),
        "written": written,
        "skipped": skipped,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "validate_slug":
            return {"ok": True, "result": validate_slug(args["slug"])}
        if tool_name == "plan_scaffold":
            return {"ok": True, "result": plan_scaffold(**args)}
        if tool_name == "write_scaffold":
            return {"ok": True, "result": write_scaffold(**args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Clean-room SuperAI plugin scaffold generator")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
