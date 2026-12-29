"""Docs Frontmatter & Metadata Schema Linter (文档 Frontmatter 元数据规范审计器).

Pure Python 3.12 standard-library plugin providing:
- Zero-dependency YAML-subset frontmatter parser with syntax diagnostics
- Schema validation for required fields, types, ISO dates, enums, and tag bounds
- Batch auditing for duplicate slugs/titles, drafts, and tag-casing drift
- Normalized documentation index JSON generator with taxonomy statistics
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-yaml-front-audit"

_DEFAULT_SCHEMA: dict[str, Any] = {
    "required": ["title", "date", "slug"],
    "types": {
        "title": "str",
        "slug": "str",
        "date": "str",
        "tags": "list",
        "draft": "bool",
    },
    "date_fields": ["date", "updated"],
    "min_tags": 1,
    "max_tags": 8,
    "max_title_len": 120,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_yaml_frontmatter",
        "description": "Parse YAML-subset frontmatter from Markdown without external libraries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "validate_frontmatter_schema",
        "description": "Validate a single document's frontmatter against a metadata schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "schema": {"type": "object"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_docs_metadata",
        "description": "Batch-audit multiple docs for schema compliance, duplicate slugs, and tag drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "build_metadata_index",
        "description": "Build a normalized index JSON with sorted entries and tag/draft counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "include_drafts": {"type": "boolean", "default": False},
            },
            "required": ["docs"],
        },
    },
]


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if s == "" or s.lower() in ("null", "~"):
        return None
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item) for item in inner.split(",")]
    if s.lower() == "true":
        return True
    if s.lower() == "false":
        return False
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    # Strip trailing inline comment outside quotes
    if " #" in s:
        s = s.split(" #", 1)[0].strip()
    return s


def parse_yaml_frontmatter(markdown: str) -> dict[str, Any]:
    """Parse YAML-subset frontmatter from Markdown and emit syntax diagnostics."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    text = markdown.replace("\r\n", "\n").lstrip("\ufeff")
    warnings: list[str] = []
    if not text.startswith("---\n"):
        return {"has_frontmatter": False, "metadata": {}, "body": text, "warnings": ["No frontmatter block found."]}

    end_idx = text.find("\n---", 4)
    if end_idx == -1:
        return {"has_frontmatter": False, "metadata": {}, "body": text, "warnings": ["Unclosed frontmatter delimiter '---'."]}

    after = text[end_idx + 4 :]
    raw_block = text[4:end_idx]
    body = after.lstrip("\n")

    metadata: dict[str, Any] = {}
    current_key: str | None = None
    lines = raw_block.splitlines()

    for line_no, line in enumerate(lines, start=2):
        if "\t" in line:
            warnings.append(f"Line {line_no}: tab character found in YAML frontmatter.")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if re.match(r"^\s*-\s+", line):
            if current_key is None:
                warnings.append(f"Line {line_no}: orphan list item without parent key.")
                continue
            item_val = _parse_scalar(re.sub(r"^\s*-\s+", "", line))
            if not isinstance(metadata.get(current_key), list):
                metadata[current_key] = []
            metadata[current_key].append(item_val)
            continue

        indent = len(line) - len(line.lstrip(" "))
        if indent >= 2 and current_key is not None and ":" in stripped:
            nk, nv = stripped.split(":", 1)
            if not isinstance(metadata.get(current_key), dict):
                metadata[current_key] = {}
            metadata[current_key][nk.strip()] = _parse_scalar(nv)
            continue

        if ":" not in stripped:
            warnings.append(f"Line {line_no}: could not parse '{stripped}'.")
            continue

        key, val = stripped.split(":", 1)
        k = key.strip()
        if k in metadata:
            warnings.append(f"Line {line_no}: duplicate key '{k}' overrides earlier value.")
        v_str = val.strip()
        if v_str == "":
            metadata[k] = None
            current_key = k
        else:
            metadata[k] = _parse_scalar(v_str)
            current_key = None

    return {
        "has_frontmatter": True,
        "metadata": metadata,
        "body": body,
        "warnings": warnings,
    }


def _check_type(value: Any, expected: str) -> bool:
    if expected == "str":
        return isinstance(value, str)
    if expected == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "float":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "bool":
        return isinstance(value, bool)
    if expected == "list":
        return isinstance(value, list)
    if expected == "dict":
        return isinstance(value, dict)
    return True


def _is_valid_iso_date(raw: Any) -> bool:
    if not isinstance(raw, str):
        return False
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw.strip())
    if not m:
        return False
    try:
        date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return True
    except ValueError:
        return False


def validate_frontmatter_schema(
    markdown: str,
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate document frontmatter against schema requirements."""
    parsed = parse_yaml_frontmatter(markdown)
    rules = schema if schema is not None else _DEFAULT_SCHEMA
    meta = parsed["metadata"]
    errors: list[str] = []
    warnings: list[str] = list(parsed["warnings"])

    if not parsed["has_frontmatter"]:
        errors.append("Missing valid YAML frontmatter block.")
        return {"valid": False, "metadata": {}, "errors": errors, "warnings": warnings}

    for req_key in rules.get("required") or []:
        val = meta.get(req_key)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append(f"Missing required field '{req_key}'.")

    for field, expected_type in (rules.get("types") or {}).items():
        if field in meta and meta[field] is not None:
            if not _check_type(meta[field], str(expected_type)):
                errors.append(f"Field '{field}' must be of type '{expected_type}'.")

    for field, allowed_vals in (rules.get("enums") or {}).items():
        if field in meta and meta[field] is not None:
            if meta[field] not in allowed_vals:
                errors.append(f"Field '{field}' value '{meta[field]}' not in allowed set {allowed_vals}.")

    for df in rules.get("date_fields") or []:
        if df in meta and meta[df] is not None and not _is_valid_iso_date(meta[df]):
            errors.append(f"Date field '{df}' value '{meta[df]}' is not a valid YYYY-MM-DD date.")

    max_title = rules.get("max_title_len")
    if isinstance(max_title, int) and isinstance(meta.get("title"), str) and len(meta["title"]) > max_title:
        warnings.append(f"Title length {len(meta['title'])} exceeds recommended {max_title}.")

    tags = meta.get("tags")
    if isinstance(tags, list):
        min_t = rules.get("min_tags")
        max_t = rules.get("max_tags")
        if isinstance(min_t, int) and len(tags) < min_t:
            warnings.append(f"Document has {len(tags)} tags (minimum recommended {min_t}).")
        if isinstance(max_t, int) and len(tags) > max_t:
            warnings.append(f"Document has {len(tags)} tags (maximum recommended {max_t}).")

    slug = meta.get("slug")
    if isinstance(slug, str) and slug.strip() and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug.strip()):
        errors.append(f"Slug '{slug}' must be lowercase kebab-case.")

    return {
        "valid": len(errors) == 0,
        "metadata": meta,
        "errors": errors,
        "warnings": warnings,
    }


def audit_docs_metadata(
    docs: list[dict[str, Any]],
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Batch-audit docs for schema compliance, duplicate slugs, and tag drift."""
    if not isinstance(docs, list):
        raise ValueError("docs must be a list")

    slug_owners: dict[str, list[str]] = defaultdict(list)
    title_owners: dict[str, list[str]] = defaultdict(list)
    tag_variants: dict[str, set[str]] = defaultdict(set)
    per_doc: list[dict[str, Any]] = []
    invalid_count = 0
    draft_count = 0

    for idx, doc in enumerate(docs, start=1):
        path = str(doc.get("path") or f"doc-{idx}.md").strip()
        res = validate_frontmatter_schema(str(doc.get("markdown", "")), schema=schema)
        if not res["valid"]:
            invalid_count += 1
        meta = res["metadata"]
        if meta.get("draft") is True:
            draft_count += 1

        slug = str(meta.get("slug", "")).strip()
        if slug:
            slug_owners[slug.lower()].append(path)
        title = str(meta.get("title", "")).strip()
        if title:
            title_owners[title.lower()].append(path)
        tags = meta.get("tags")
        if isinstance(tags, list):
            for t in tags:
                ts = str(t).strip()
                if ts:
                    tag_variants[ts.lower()].add(ts)

        per_doc.append({"path": path, "valid": res["valid"], "errors": res["errors"], "warnings": res["warnings"]})

    dup_slugs = {k: v for k, v in sorted(slug_owners.items()) if len(v) > 1}
    dup_titles = {k: v for k, v in sorted(title_owners.items()) if len(v) > 1}
    tag_casing_drift = {k: sorted(v) for k, v in sorted(tag_variants.items()) if len(v) > 1}

    return {
        "valid": invalid_count == 0 and not dup_slugs,
        "doc_count": len(docs),
        "invalid_count": invalid_count,
        "draft_count": draft_count,
        "duplicate_slugs": dup_slugs,
        "duplicate_titles": dup_titles,
        "tag_casing_drift": tag_casing_drift,
        "results": per_doc,
    }


def build_metadata_index(
    docs: list[dict[str, Any]],
    include_drafts: bool = False,
) -> dict[str, Any]:
    """Generate a normalized sorted index JSON with tag and status statistics."""
    if not isinstance(docs, list):
        raise ValueError("docs must be a list")

    entries: list[dict[str, Any]] = []
    tag_counter: Counter[str] = Counter()
    draft_count = 0
    published_count = 0

    for idx, doc in enumerate(docs, start=1):
        path = str(doc.get("path") or f"doc-{idx}.md").strip()
        parsed = parse_yaml_frontmatter(str(doc.get("markdown", "")))
        meta = parsed["metadata"]
        is_draft = bool(meta.get("draft") is True)
        if is_draft:
            draft_count += 1
            if not include_drafts:
                continue
        else:
            published_count += 1

        tags = [str(t).strip().lower() for t in (meta.get("tags") or []) if str(t).strip()]
        for t in tags:
            tag_counter[t] += 1

        entries.append(
            {
                "path": path,
                "slug": str(meta.get("slug", "")).strip() or path.rsplit(".", 1)[0],
                "title": str(meta.get("title", "")).strip() or path,
                "date": str(meta.get("date", "")).strip(),
                "draft": is_draft,
                "tags": sorted(set(tags)),
                "summary": str(meta.get("summary", "")).strip(),
            }
        )

    entries.sort(key=lambda e: (e["date"], e["slug"]), reverse=True)
    return {
        "total_docs": len(docs),
        "indexed_count": len(entries),
        "published_count": published_count,
        "draft_count": draft_count,
        "tag_counts": dict(tag_counter.most_common()),
        "entries": entries,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_yaml_frontmatter":
        return parse_yaml_frontmatter(markdown=args.get("markdown", ""))
    if name == "validate_frontmatter_schema":
        return validate_frontmatter_schema(markdown=args.get("markdown", ""), schema=args.get("schema"))
    if name == "audit_docs_metadata":
        return audit_docs_metadata(docs=args.get("docs", []), schema=args.get("schema"))
    if name == "build_metadata_index":
        return build_metadata_index(docs=args.get("docs", []), include_drafts=bool(args.get("include_drafts", False)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Docs Frontmatter & Metadata Schema Linter CLI")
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
