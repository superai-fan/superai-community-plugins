"""Markdown image alt-text, path portability, format, and hotlink auditor."""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-img-alt-audit"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_HEADING_PAT = r"^#{1,6}\s+(.+?)\s*$"
_MD_IMG_PAT = r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)'
_HTML_IMG_PAT = r"<img\b([^>]*)>"
_ATTR_ALT_PAT = r'\balt\s*=\s*(?:"([^"]*)"|\'([^\']*)\')'
_ATTR_SRC_PAT = r'\bsrc\s*=\s*(?:"([^"]*)"|\'([^\']*)\')'
_GENERIC_ALTS = frozenset({"image", "img", "picture", "photo", "screenshot", "diagram", "logo", "icon", "untitled"})
_LEGACY_FORMATS = frozenset({".bmp", ".tif", ".tiff", ".ico"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_images",
        "description": "Extract Markdown and HTML image references with line numbers, alt text, and extensions.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_image_refs",
        "description": "Audit image alt quality, formats, hotlinks, and existence against optional asset inventory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "existing_assets": {"type": "array", "items": {"type": "string"}},
                "asset_sizes_kb": {"type": "object"},
                "max_size_kb": {"type": "number"},
                "allow_external": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "suggest_alt_text",
        "description": "Suggest human-readable alt-text drafts from image filenames and heading context.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "render_image_audit_markdown",
        "description": "Render a Markdown image accessibility and hygiene report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "existing_assets": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _get_ext(src: str) -> str:
    clean = src.split("?", 1)[0].split("#", 1)[0]
    _, ext = posixpath.splitext(clean.lower())
    return ext


def _is_external(src: str) -> bool:
    return src.lower().startswith(("http://", "https://", "//"))


def _looks_like_filename(alt: str, src: str) -> bool:
    low = alt.strip().lower()
    if not low:
        return False
    if low in _GENERIC_ALTS:
        return True
    if re.search(r"\.(png|jpe?g|gif|webp|svg|bmp|tiff?)$", low):
        return True
    if re.match(r"^(img|dsc|screenshot|image)[_-]?\d+$", low):
        return True
    stem = posixpath.splitext(posixpath.basename(src.split("?", 1)[0]))[0].lower()
    if stem and low == stem and ("_" in stem or "-" in stem or any(ch.isdigit() for ch in stem)):
        return True
    return False


def _scan_images(markdown: str) -> list[dict[str, Any]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    items: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    heading = "Document"

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        fm = re.match(_FENCE_PAT, line)
        if fm:
            mk = fm.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, mk[0], len(mk)
            elif mk[0] == fence_char and len(mk) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        hm = re.match(_HEADING_PAT, line)
        if hm:
            heading = hm.group(1).strip()

        for m in re.finditer(_MD_IMG_PAT, line):
            src = m.group(2).strip()
            items.append(
                {
                    "line": line_no,
                    "syntax": "markdown",
                    "alt": m.group(1).strip(),
                    "src": src,
                    "title": (m.group(3) or "").strip(),
                    "ext": _get_ext(src),
                    "external": _is_external(src),
                    "section": heading,
                }
            )
        for hm_img in re.finditer(_HTML_IMG_PAT, line, flags=re.IGNORECASE):
            attrs = hm_img.group(1)
            sm = re.search(_ATTR_SRC_PAT, attrs, flags=re.IGNORECASE)
            if not sm:
                continue
            src = (sm.group(1) or sm.group(2) or "").strip()
            am = re.search(_ATTR_ALT_PAT, attrs, flags=re.IGNORECASE)
            alt = (am.group(1) or am.group(2) or "").strip() if am else ""
            items.append(
                {
                    "line": line_no,
                    "syntax": "html",
                    "alt": alt,
                    "src": src,
                    "title": "",
                    "ext": _get_ext(src),
                    "external": _is_external(src),
                    "section": heading,
                }
            )
    return items


def extract_images(markdown: str) -> dict[str, Any]:
    """Return structured metadata for all images in Markdown."""
    imgs = _scan_images(markdown)
    return {"image_count": len(imgs), "images": imgs}


def audit_image_refs(
    markdown: str,
    existing_assets: list[str] | None = None,
    asset_sizes_kb: dict[str, float] | None = None,
    max_size_kb: float = 500.0,
    allow_external: bool = False,
) -> dict[str, Any]:
    """Audit image alt quality, formats, sizes, hotlinks, and missing assets."""
    imgs = _scan_images(markdown)
    asset_set = {str(a).strip().lstrip("./") for a in existing_assets} if existing_assets is not None else None
    size_map = {str(k).strip().lstrip("./"): float(v) for k, v in (asset_sizes_kb or {}).items()}
    issues: list[dict[str, Any]] = []

    for img in imgs:
        line = img["line"]
        src = img["src"]
        alt = img["alt"]
        if not alt:
            issues.append({"line": line, "src": src, "severity": "error", "code": "missing_alt", "message": f"Missing alt text on '{src}'"})
        elif _looks_like_filename(alt, src):
            issues.append({"line": line, "src": src, "severity": "warning", "code": "generic_alt", "message": f"Alt text '{alt}' looks generic or filename-like"})
        elif len(alt) > 125:
            issues.append({"line": line, "src": src, "severity": "warning", "code": "alt_too_long", "message": f"Alt text length {len(alt)} > 125 chars"})

        if src.lower().startswith("http://"):
            issues.append({"line": line, "src": src, "severity": "warning", "code": "insecure_http", "message": f"Insecure HTTP image URL: '{src}'"})
        if img["external"] and not allow_external:
            issues.append({"line": line, "src": src, "severity": "warning", "code": "external_hotlink", "message": f"External hotlink risk: '{src}'"})
        if img["ext"] in _LEGACY_FORMATS:
            issues.append({"line": line, "src": src, "severity": "warning", "code": "unoptimized_format", "message": f"Prefer SVG/WebP/PNG instead of '{img['ext']}'"})
        if not img["external"]:
            norm_src = posixpath.normpath(src).lstrip("./")
            if norm_src.startswith(".."):
                issues.append({"line": line, "src": src, "severity": "warning", "code": "parent_traversal", "message": f"Relative parent path '{src}' may break publishing"})
            if asset_set is not None and norm_src not in asset_set:
                issues.append({"line": line, "src": src, "severity": "error", "code": "missing_asset", "message": f"Asset not found in inventory: '{src}'"})
            if norm_src in size_map and size_map[norm_src] > max_size_kb:
                issues.append({"line": line, "src": src, "severity": "warning", "code": "oversized_image", "message": f"Image size {size_map[norm_src]:.0f}KB exceeds {max_size_kb:.0f}KB"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    penalty = errors * 18.0 + (len(issues) - errors) * 6.0
    score = round(max(0.0, 100.0 - penalty), 1)
    return {
        "valid": errors == 0,
        "image_count": len(imgs),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "score": score,
        "issues": issues,
    }


def suggest_alt_text(markdown: str) -> dict[str, Any]:
    """Generate draft alt-text descriptions for missing or generic alt tags."""
    imgs = _scan_images(markdown)
    suggestions: list[dict[str, Any]] = []
    for img in imgs:
        if img["alt"] and not _looks_like_filename(img["alt"], img["src"]):
            continue
        stem = posixpath.splitext(posixpath.basename(img["src"].split("?", 1)[0]))[0]
        readable = re.sub(r"[_-]+", " ", stem).strip()
        readable = re.sub(r"\s+", " ", readable).capitalize() or "Illustration"
        draft = f"{img['section']}: {readable}" if img["section"] != "Document" else readable
        suggestions.append({"line": img["line"], "src": img["src"], "suggested_alt": draft})
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def render_image_audit_markdown(
    markdown: str,
    existing_assets: list[str] | None = None,
    title: str = "Markdown Image Audit",
) -> dict[str, Any]:
    """Format image audit results as a Markdown summary report."""
    res = audit_image_refs(markdown, existing_assets=existing_assets)
    lines = [
        f"# {title}",
        "",
        f"- **Score:** {res['score']:.1f}/100 | **Images:** {res['image_count']} | **Errors:** {res['error_count']} | **Warnings:** {res['warning_count']}",
    ]
    if res["issues"]:
        lines.extend(["", "| Line | Severity | Code | Message |", "| ---: | :---: | --- | --- |"])
        for iss in res["issues"]:
            lines.append(f"| {iss['line']} | {iss['severity']} | `{iss['code']}` | {iss['message']} |")
    return {"score": res["score"], "valid": res["valid"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "extract_images":
        return extract_images(args.get("markdown", ""))
    if name == "audit_image_refs":
        return audit_image_refs(
            args.get("markdown", ""),
            existing_assets=args.get("existing_assets"),
            asset_sizes_kb=args.get("asset_sizes_kb"),
            max_size_kb=float(args.get("max_size_kb", 500.0)),
            allow_external=bool(args.get("allow_external", False)),
        )
    if name == "suggest_alt_text":
        return suggest_alt_text(args.get("markdown", ""))
    if name == "render_image_audit_markdown":
        return render_image_audit_markdown(
            args.get("markdown", ""),
            existing_assets=args.get("existing_assets"),
            title=str(args.get("title", "Markdown Image Audit")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown image alt & path auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
