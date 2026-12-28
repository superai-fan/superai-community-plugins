"""Strict SuperAI manifest schema linter, bilingual completeness scorer, and SPDX license gate."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-manifest-lint"

REQUIRED_KEYS = frozenset(
    {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
)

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

PERMISSIVE_SPDX = frozenset(
    {
        "MIT",
        "Apache-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "ISC",
        "0BSD",
        "Unlicense",
        "Zlib",
        "CC0-1.0",
        "BSL-1.0",
    }
)
WEAK_COPYLEFT_SPDX = frozenset({"MPL-2.0", "EPL-2.0", "LGPL-2.1-only", "LGPL-3.0-only"})
BLOCKED_COPYLEFT_PREFIXES = ("GPL-", "AGPL-", "SSPL-", "EUPL-")

_ID_RE = re.compile(r"^superai-([0-9]{2}|[a-z][a-z0-9-]{1,30})$")
_SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
_SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_manifest",
        "description": "Validate a superai-plugin.json manifest strictly against SuperAI v2 rules.",
        "inputSchema": {
            "type": "object",
            "required": ["manifest"],
            "properties": {
                "manifest": {"type": "object"},
                "require_mit": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "score_bilingual",
        "description": "Score bilingual English and Chinese completeness for a plugin manifest.",
        "inputSchema": {
            "type": "object",
            "required": ["manifest"],
            "properties": {
                "manifest": {"type": "object"},
            },
        },
    },
    {
        "name": "check_license",
        "description": "Check an SPDX license identifier or OR/AND expression against the permissive gate.",
        "inputSchema": {
            "type": "object",
            "required": ["spdx"],
            "properties": {
                "spdx": {"type": "string"},
                "allow_weak_copyleft": {"type": "boolean", "default": False},
            },
        },
    },
]


def check_license(spdx: str, allow_weak_copyleft: bool = False) -> dict[str, Any]:
    expr = str(spdx or "").strip()
    if not expr:
        return {"spdx": expr, "allowed": False, "classification": "missing", "reason": "Empty license identifier."}

    if " OR " in expr:
        options = [check_license(part.strip(), allow_weak_copyleft) for part in expr.split(" OR ")]
        allowed = any(opt["allowed"] for opt in options)
        return {
            "spdx": expr,
            "allowed": allowed,
            "classification": "dual_or",
            "options": options,
        }
    if " AND " in expr:
        parts = [check_license(part.strip(), allow_weak_copyleft) for part in expr.split(" AND ")]
        allowed = all(part["allowed"] for part in parts)
        return {
            "spdx": expr,
            "allowed": allowed,
            "classification": "combined_and",
            "parts": parts,
        }

    if expr in PERMISSIVE_SPDX:
        return {"spdx": expr, "allowed": True, "classification": "permissive", "reason": "Approved permissive SPDX license."}
    if expr in WEAK_COPYLEFT_SPDX:
        return {
            "spdx": expr,
            "allowed": allow_weak_copyleft,
            "classification": "weak_copyleft",
            "reason": "Weak copyleft license requires explicit opt-in.",
        }
    if expr.startswith(BLOCKED_COPYLEFT_PREFIXES) or expr in {"GPL", "AGPL", "SSPL"}:
        return {"spdx": expr, "allowed": False, "classification": "strong_copyleft", "reason": "Blocked strong copyleft license."}
    return {"spdx": expr, "allowed": False, "classification": "unknown", "reason": "Unrecognized SPDX identifier."}


def score_bilingual(manifest: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")

    score = 0
    breakdown: dict[str, int] = {}
    suggestions: list[str] = []

    name_en = str(manifest.get("name_en") or "").strip()
    name_zh = str(manifest.get("name_zh") or "").strip()
    summary_en = str(manifest.get("summary_en") or "").strip()
    summary_zh = str(manifest.get("summary_zh") or "").strip()
    tags = manifest.get("intent_tags") if isinstance(manifest.get("intent_tags"), list) else []

    if name_en and _LATIN_RE.search(name_en):
        breakdown["name_en"] = 20
        score += 20
    else:
        breakdown["name_en"] = 0
        suggestions.append("Provide an English name_en containing Latin characters.")

    if name_zh and _CJK_RE.search(name_zh):
        breakdown["name_zh"] = 20
        score += 20
    else:
        breakdown["name_zh"] = 0
        suggestions.append("Provide a Chinese name_zh containing CJK characters.")

    if len(summary_en) >= 24 and _LATIN_RE.search(summary_en):
        breakdown["summary_en"] = 20
        score += 20
    elif len(summary_en) >= 12 and _LATIN_RE.search(summary_en):
        breakdown["summary_en"] = 12
        score += 12
        suggestions.append("Expand summary_en to at least 24 characters for clearer discovery.")
    else:
        breakdown["summary_en"] = 0
        suggestions.append("Provide a descriptive summary_en (12..280 chars).")

    if len(summary_zh) >= 12 and _CJK_RE.search(summary_zh):
        breakdown["summary_zh"] = 20
        score += 20
    elif len(summary_zh) >= 8 and _CJK_RE.search(summary_zh):
        breakdown["summary_zh"] = 12
        score += 12
        suggestions.append("Expand summary_zh to at least 12 characters for clearer Chinese discovery.")
    else:
        breakdown["summary_zh"] = 0
        suggestions.append("Provide a descriptive summary_zh (8..200 chars).")

    has_en_tag = any(_LATIN_RE.search(str(t)) for t in tags)
    has_zh_tag = any(_CJK_RE.search(str(t)) for t in tags)
    if has_en_tag and has_zh_tag:
        breakdown["bilingual_tags"] = 20
        score += 20
    elif has_en_tag or has_zh_tag:
        breakdown["bilingual_tags"] = 10
        score += 10
        suggestions.append("Include both English and Chinese intent_tags.")
    else:
        breakdown["bilingual_tags"] = 0
        suggestions.append("Add bilingual intent_tags.")

    return {
        "score": score,
        "grade": "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D")),
        "breakdown": breakdown,
        "suggestions": suggestions,
    }


def _check_len(val: Any, field: str, lo: int, hi: int, errors: list[str]) -> None:
    if not isinstance(val, str) or not (lo <= len(val) <= hi):
        errors.append(f"Field '{field}' must be a string with length {lo}..{hi}.")


def lint_manifest(manifest: dict[str, Any], require_mit: bool = True) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")

    errors: list[str] = []
    warnings: list[str] = []

    keys = set(manifest.keys())
    missing = sorted(REQUIRED_KEYS - keys)
    extra = sorted(keys - REQUIRED_KEYS)
    if missing:
        errors.append(f"Missing required keys: {', '.join(missing)}")
    if extra:
        errors.append(f"Unexpected extra keys: {', '.join(extra)}")

    slug = manifest.get("slug")
    if not isinstance(slug, str) or not _SLUG_RE.match(slug):
        errors.append("Field 'slug' must be kebab-case matching ^[a-z][a-z0-9-]{1,30}$.")

    pid = manifest.get("id")
    if not isinstance(pid, str) or not _ID_RE.match(pid):
        errors.append("Field 'id' must match ^superai-([0-9]{2}|[a-z][a-z0-9-]{1,30})$.")
    elif isinstance(slug, str) and pid != f"superai-{slug}":
        errors.append(f"Field 'id' must equal 'superai-{slug}'.")

    _check_len(manifest.get("name_en"), "name_en", 2, 80, errors)
    _check_len(manifest.get("name_zh"), "name_zh", 2, 80, errors)
    _check_len(manifest.get("summary_en"), "summary_en", 12, 280, errors)
    _check_len(manifest.get("summary_zh"), "summary_zh", 8, 200, errors)

    version = manifest.get("version")
    if not isinstance(version, str) or not _SEMVER_RE.match(version):
        errors.append("Field 'version' must be valid SemVer 2.0.0.")

    category = manifest.get("category")
    if category not in CATEGORIES:
        errors.append("Field 'category' must be one of the 23 official SuperAI categories.")

    mode = manifest.get("execution_mode")
    if mode not in EXECUTION_MODES:
        errors.append(f"Field 'execution_mode' must be one of {sorted(EXECUTION_MODES)}.")

    compat = manifest.get("compat")
    if not isinstance(compat, list) or not compat or not all(isinstance(c, str) for c in compat):
        errors.append("Field 'compat' must be a non-empty list of strings.")
    else:
        if "superai" not in compat:
            errors.append("Field 'compat' must include 'superai'.")
        bad_compat = sorted(set(compat) - ALLOWED_COMPAT)
        if bad_compat:
            errors.append(f"Field 'compat' contains unsupported values: {', '.join(bad_compat)}.")
        if len(compat) != len(set(compat)):
            warnings.append("Field 'compat' contains duplicate entries.")

    lic = manifest.get("license")
    lic_check = check_license(str(lic or ""))
    if require_mit and lic != "MIT":
        errors.append("Field 'license' must be 'MIT' under community policy.")
    elif not lic_check["allowed"]:
        errors.append(f"License gate rejected '{lic}': {lic_check.get('reason', lic_check['classification'])}")

    tags = manifest.get("intent_tags")
    if not isinstance(tags, list) or not (2 <= len(tags) <= 15):
        errors.append("Field 'intent_tags' must contain 2..15 items.")
    elif not all(isinstance(t, str) and t.strip() for t in tags):
        errors.append("All 'intent_tags' entries must be non-empty strings.")
    elif len(tags) != len(set(tags)):
        errors.append("Field 'intent_tags' entries must be unique.")

    homepage = manifest.get("homepage")
    expected_home = f"https://superai.fan/plugins/{slug}" if isinstance(slug, str) else ""
    if not isinstance(homepage, str) or (expected_home and homepage != expected_home):
        errors.append(f"Field 'homepage' must equal '{expected_home}'.")

    if manifest.get("zero_trust_verified") is not True:
        errors.append("Field 'zero_trust_verified' must be boolean true.")

    bilingual = score_bilingual(manifest)
    if bilingual["score"] < 80:
        warnings.append(f"Bilingual score is {bilingual['score']}/100; consider improving localization.")

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "license_check": lic_check,
        "bilingual": bilingual,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "lint_manifest":
            return {"ok": True, "result": lint_manifest(args["manifest"], bool(args.get("require_mit", True)))}
        if tool_name == "score_bilingual":
            return {"ok": True, "result": score_bilingual(args["manifest"])}
        if tool_name == "check_license":
            return {"ok": True, "result": check_license(args["spdx"], bool(args.get("allow_weak_copyleft", False)))}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Strict SuperAI plugin manifest linter")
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
