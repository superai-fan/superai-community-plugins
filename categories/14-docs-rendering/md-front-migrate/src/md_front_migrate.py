"""Static-Site Frontmatter Schema Migrator (静态站点文档元数据批量迁移器).

Pure Python 3.12 standard-library plugin providing:
- Canonical frontmatter schema mapping across Hugo, Astro, Docusaurus, and VitePress
- Single-doc frontmatter migration with unified dry-run diff output
- Batch migration across multiple documents with rename statistics
- Target generator frontmatter compliance validation
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-front-migrate"

_TARGETS = ("hugo", "astro", "docusaurus", "vitepress")

# Canonical field -> site-specific key name
_FIELD_MAP: dict[str, dict[str, str]] = {
    "title": {"hugo": "title", "astro": "title", "docusaurus": "title", "vitepress": "title"},
    "description": {"hugo": "summary", "astro": "description", "docusaurus": "description", "vitepress": "description"},
    "date": {"hugo": "date", "astro": "pubDate", "docusaurus": "date", "vitepress": "date"},
    "updated": {"hugo": "lastmod", "astro": "updatedDate", "docusaurus": "last_update", "vitepress": "lastUpdated"},
    "order": {"hugo": "weight", "astro": "order", "docusaurus": "sidebar_position", "vitepress": "order"},
    "tags": {"hugo": "tags", "astro": "tags", "docusaurus": "tags", "vitepress": "tags"},
    "aliases": {"hugo": "aliases", "astro": "aliases", "docusaurus": "slug", "vitepress": "aliases"},
    "draft": {"hugo": "draft", "astro": "draft", "docusaurus": "draft", "vitepress": "draft"},
}

_REQUIRED_BY_TARGET: dict[str, list[str]] = {
    "hugo": ["title", "date"],
    "astro": ["title", "description", "pubDate"],
    "docusaurus": ["title", "description"],
    "vitepress": ["title"],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_schema_mappings",
        "description": "Return field mappings between source and target static-site generators.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "enum": list(_TARGETS), "default": "hugo"},
                "target": {"type": "string", "enum": list(_TARGETS), "default": "docusaurus"},
            },
        },
    },
    {
        "name": "migrate_frontmatter",
        "description": "Migrate a Markdown document's frontmatter across site-generator conventions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "source": {"type": "string", "enum": list(_TARGETS)},
                "target": {"type": "string", "enum": list(_TARGETS)},
                "keep_extra": {"type": "boolean", "default": True},
            },
            "required": ["markdown", "source", "target"],
        },
    },
    {
        "name": "batch_migrate_docs",
        "description": "Batch-migrate multiple Markdown docs with rename and warning statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "source": {"type": "string", "enum": list(_TARGETS)},
                "target": {"type": "string", "enum": list(_TARGETS)},
                "keep_extra": {"type": "boolean", "default": True},
            },
            "required": ["docs", "source", "target"],
        },
    },
    {
        "name": "validate_target_frontmatter",
        "description": "Validate frontmatter conformance for Hugo, Astro, Docusaurus, or VitePress.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "target": {"type": "string", "enum": list(_TARGETS)},
            },
            "required": ["markdown", "target"],
        },
    },
]


def _check_site(site: str, label: str) -> str:
    s = site.strip().lower()
    if s not in _TARGETS:
        raise ValueError(f"Unsupported {label}: {site}")
    return s


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if s == "" or s.lower() in ("null", "~"):
        return None
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        return [_parse_scalar(x) for x in inner.split(",")] if inner else []
    if s.lower() in ("true", "false"):
        return s.lower() == "true"
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def _parse_fm(markdown: str) -> tuple[dict[str, Any], str, bool]:
    text = markdown.replace("\r\n", "\n").lstrip("\ufeff")
    if not text.startswith("---\n"):
        return {}, text, False
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text, False
    raw = text[4:end]
    body = text[end + 4 :].lstrip("\n")
    meta: dict[str, Any] = {}
    cur_list_key: str | None = None
    for line in raw.splitlines():
        if re.match(r"^\s*-\s+", line) and cur_list_key:
            meta.setdefault(cur_list_key, []).append(_parse_scalar(re.sub(r"^\s*-\s+", "", line)))
            continue
        s = line.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        k, v = s.split(":", 1)
        key = k.strip()
        vs = v.strip()
        if vs == "":
            meta[key] = []
            cur_list_key = key
        else:
            meta[key] = _parse_scalar(vs)
            cur_list_key = None
    return meta, body, True


def _dump_yaml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    if val is None:
        return "null"
    if isinstance(val, list):
        items = ", ".join(json.dumps(str(x), ensure_ascii=False) if (" " in str(x) or "," in str(x)) else str(x) for x in val)
        return f"[{items}]"
    s = str(val)
    if any(ch in s for ch in (":", "#", "\n")) or s.lower() in ("true", "false", "null"):
        return json.dumps(s, ensure_ascii=False)
    return s


def _render_fm(meta: dict[str, Any], body: str) -> str:
    lines = ["---"]
    for k, v in meta.items():
        lines.append(f"{k}: {_dump_yaml_value(v)}")
    lines.append("---")
    if body:
        lines.append(body)
    return "\n".join(lines)


def list_schema_mappings(source: str = "hugo", target: str = "docusaurus") -> dict[str, Any]:
    """Return canonical field mappings from source generator to target generator."""
    src = _check_site(source, "source")
    tgt = _check_site(target, "target")
    mappings = [
        {"canonical": canon, "source_key": table[src], "target_key": table[tgt], "renamed": table[src] != table[tgt]}
        for canon, table in _FIELD_MAP.items()
    ]
    return {
        "source": src,
        "target": tgt,
        "target_required": _REQUIRED_BY_TARGET[tgt],
        "mappings": mappings,
    }


def validate_target_frontmatter(markdown: str, target: str) -> dict[str, Any]:
    """Validate frontmatter conformance against target generator requirements."""
    tgt = _check_site(target, "target")
    meta, _, has_fm = _parse_fm(markdown)
    errors: list[str] = []
    if not has_fm:
        errors.append("Missing YAML frontmatter block.")
        return {"valid": False, "target": tgt, "errors": errors, "missing_fields": list(_REQUIRED_BY_TARGET[tgt])}

    missing: list[str] = []
    for req in _REQUIRED_BY_TARGET[tgt]:
        if req not in meta or meta[req] is None or (isinstance(meta[req], str) and not meta[req].strip()):
            missing.append(req)
            errors.append(f"Missing required {tgt} field '{req}'.")

    for date_key in ("date", "pubDate", "lastmod", "updatedDate"):
        if date_key in meta and isinstance(meta[date_key], str) and not re.match(r"^\d{4}-\d{2}-\d{2}", meta[date_key]):
            errors.append(f"Field '{date_key}' value '{meta[date_key]}' should start with YYYY-MM-DD.")

    return {
        "valid": len(errors) == 0,
        "target": tgt,
        "missing_fields": missing,
        "errors": errors,
        "metadata": meta,
    }


def migrate_frontmatter(
    markdown: str,
    source: str,
    target: str,
    keep_extra: bool = True,
) -> dict[str, Any]:
    """Migrate a single Markdown document's frontmatter and return dry-run diff."""
    src = _check_site(source, "source")
    tgt = _check_site(target, "target")
    meta, body, has_fm = _parse_fm(markdown)
    if not has_fm:
        return {
            "migrated": False,
            "source": src,
            "target": tgt,
            "renames": [],
            "dropped": [],
            "valid_for_target": False,
            "diff": "",
            "markdown": markdown,
        }

    src_to_tgt = {table[src]: table[tgt] for table in _FIELD_MAP.values()}
    new_meta: dict[str, Any] = {}
    renames: list[dict[str, str]] = []
    dropped: list[str] = []

    for k, v in meta.items():
        if k in src_to_tgt:
            tk = src_to_tgt[k]
            if tk != k:
                renames.append({"from": k, "to": tk})
            new_val = v[0] if (tgt == "docusaurus" and tk == "slug" and isinstance(v, list) and v) else v
            new_meta[tk] = new_val
        elif keep_extra:
            new_meta[k] = v
        else:
            dropped.append(k)

    new_md = _render_fm(new_meta, body)
    diff_lines = list(
        difflib.unified_diff(
            markdown.replace("\r\n", "\n").splitlines(),
            new_md.splitlines(),
            fromfile=f"before ({src})",
            tofile=f"after ({tgt})",
            lineterm="",
        )
    )
    val = validate_target_frontmatter(new_md, target=tgt)
    return {
        "migrated": True,
        "source": src,
        "target": tgt,
        "renames": renames,
        "dropped": dropped,
        "valid_for_target": val["valid"],
        "target_missing": val["missing_fields"],
        "diff": "\n".join(diff_lines),
        "markdown": new_md,
    }


def batch_migrate_docs(
    docs: list[dict[str, Any]],
    source: str,
    target: str,
    keep_extra: bool = True,
) -> dict[str, Any]:
    """Batch-migrate multiple Markdown documents and summarize rename statistics."""
    if not isinstance(docs, list) or not docs:
        raise ValueError("docs must be a non-empty list")
    results: list[dict[str, Any]] = []
    total_renames = 0
    valid_after = 0

    for idx, doc in enumerate(docs, start=1):
        path = str(doc.get("path") or f"doc-{idx}.md").strip()
        res = migrate_frontmatter(str(doc.get("markdown", "")), source=source, target=target, keep_extra=keep_extra)
        total_renames += len(res["renames"])
        if res["valid_for_target"]:
            valid_after += 1
        results.append(
            {
                "path": path,
                "migrated": res["migrated"],
                "rename_count": len(res["renames"]),
                "valid_for_target": res["valid_for_target"],
                "target_missing": res.get("target_missing", []),
                "markdown": res["markdown"],
            }
        )

    return {
        "source": source,
        "target": target,
        "doc_count": len(docs),
        "valid_after_count": valid_after,
        "total_renames": total_renames,
        "results": results,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "list_schema_mappings":
        return list_schema_mappings(source=args.get("source", "hugo"), target=args.get("target", "docusaurus"))
    if name == "migrate_frontmatter":
        return migrate_frontmatter(
            markdown=args.get("markdown", ""),
            source=args.get("source", "hugo"),
            target=args.get("target", "docusaurus"),
            keep_extra=bool(args.get("keep_extra", True)),
        )
    if name == "batch_migrate_docs":
        return batch_migrate_docs(
            docs=args.get("docs", []),
            source=args.get("source", "hugo"),
            target=args.get("target", "docusaurus"),
            keep_extra=bool(args.get("keep_extra", True)),
        )
    if name == "validate_target_frontmatter":
        return validate_target_frontmatter(markdown=args.get("markdown", ""), target=args.get("target", "docusaurus"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Static-Site Frontmatter Schema Migrator CLI")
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
