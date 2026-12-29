"""RFC & ADR Architecture Decision Studio (RFC 与架构决策记录工坊).

Pure Python 3.12 standard-library plugin providing:
- ADR/RFC YAML-style frontmatter and required-section validation
- Strict lifecycle state machine transitions (Draft/Proposed/Accepted/Rejected/Superseded/Deprecated)
- Decision index/TOC generation with dangling and asymmetric reference checks
- Mermaid flowchart dependency and supersession graph rendering with cycle detection
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rfc-adr-studio"

_VALID_STATUSES = ("Draft", "Proposed", "Accepted", "Rejected", "Superseded", "Deprecated")
_STATUS_LOOKUP = {s.lower(): s for s in _VALID_STATUSES}

_TRANSITIONS: dict[str, set[str]] = {
    "Draft": {"Proposed", "Rejected"},
    "Proposed": {"Accepted", "Rejected", "Draft", "Deprecated"},
    "Accepted": {"Superseded", "Deprecated"},
    "Rejected": {"Draft", "Proposed"},
    "Deprecated": {"Superseded"},
    "Superseded": set(),
}

_REQUIRED_SECTIONS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "adr": [
        ("Context", ("context", "background", "problem", "背景", "上下文")),
        ("Decision", ("decision", "proposal", "决策", "方案")),
        ("Consequences", ("consequences", "impact", "trade-offs", "影响", "后果")),
    ],
    "rfc": [
        ("Summary", ("summary", "abstract", "overview", "摘要", "概述")),
        ("Motivation", ("motivation", "goals", "context", "动机", "目标", "背景")),
        ("Design", ("design", "proposal", "architecture", "详细设计", "方案设计", "设计")),
        ("Alternatives", ("alternatives", "options", "trade-offs", "备选方案", "替代方案")),
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_decision_doc",
        "description": "Validate an ADR or RFC Markdown document's frontmatter and required sections.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw ADR/RFC Markdown text."},
                "doc_type": {"type": "string", "enum": ["adr", "rfc"], "default": "adr"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "transition_decision_status",
        "description": "Validate and apply a lifecycle status transition to a decision record.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record": {"type": "object", "description": "Decision metadata dict (id, title, status, ...)."},
                "target_status": {"type": "string", "enum": list(_VALID_STATUSES)},
                "superseded_by": {"type": "string", "description": "Required when transitioning to Superseded."},
                "reason": {"type": "string", "default": ""},
            },
            "required": ["record", "target_status"],
        },
    },
    {
        "name": "build_decision_index",
        "description": "Build a Markdown index/TOC and audit cross-references across ADR/RFC records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "string", "enum": ["none", "status", "tag"], "default": "status"},
                "title": {"type": "string", "default": "Architecture Decision Index"},
            },
            "required": ["records"],
        },
    },
    {
        "name": "render_dependency_mermaid",
        "description": "Render a Mermaid dependency & supersession flowchart with cycle detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["LR", "TD"], "default": "LR"},
            },
            "required": ["records"],
        },
    },
]


def _parse_list_value(raw: str) -> list[str]:
    stripped = raw.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        inner = stripped[1:-1].strip()
        if not inner:
            return []
        return [p.strip().strip('"').strip("'") for p in inner.split(",") if p.strip()]
    if "," in stripped:
        return [p.strip().strip('"').strip("'") for p in stripped.split(",") if p.strip()]
    return [stripped.strip('"').strip("'")] if stripped else []


def _parse_frontmatter(markdown: str) -> tuple[dict[str, Any], str, bool]:
    text = markdown.replace("\r\n", "\n").lstrip("\ufeff")
    if not text.startswith("---\n"):
        return {}, text, False
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text, False
    raw_meta = text[4:end]
    body = text[end + 4 :].lstrip("\n")
    meta: dict[str, Any] = {}
    current_list_key: str | None = None
    for line in raw_meta.splitlines():
        if re.match(r"^\s*-\s+", line) and current_list_key:
            item = re.sub(r"^\s*-\s+", "", line).strip().strip('"').strip("'")
            meta.setdefault(current_list_key, []).append(item)
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, val = stripped.split(":", 1)
        k = key.strip().lower()
        v = val.strip()
        if k in ("authors", "tags", "depends_on", "supersedes"):
            if not v:
                meta[k] = []
                current_list_key = k
            else:
                meta[k] = _parse_list_value(v)
                current_list_key = None
        else:
            meta[k] = v.strip('"').strip("'")
            current_list_key = None
    return meta, body, True


def _extract_headings(body: str) -> list[str]:
    headings: list[str] = []
    in_fence = False
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^#{1,4}\s+(.+?)\s*$", s)
        if m:
            headings.append(m.group(1).strip())
    return headings


def validate_decision_doc(markdown: str, doc_type: str = "adr") -> dict[str, Any]:
    """Validate ADR/RFC frontmatter metadata, status, date, and required sections."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    dt = doc_type.lower().strip()
    if dt not in _REQUIRED_SECTIONS:
        raise ValueError(f"Unsupported doc_type: {doc_type}")

    meta, body, has_fm = _parse_frontmatter(markdown)
    errors: list[str] = []
    warnings: list[str] = []

    if not has_fm:
        errors.append("Missing YAML-style frontmatter block delimited by '---'.")

    for field in ("id", "title", "status", "date"):
        if not str(meta.get(field, "")).strip():
            errors.append(f"Missing required frontmatter field '{field}'.")

    raw_id = str(meta.get("id", "")).strip()
    if raw_id and not re.match(r"^(?:ADR|RFC)-\d{1,5}$", raw_id, re.IGNORECASE):
        warnings.append(f"ID '{raw_id}' does not match recommended ADR-NNN / RFC-NNN format.")

    raw_status = str(meta.get("status", "")).strip()
    norm_status = _STATUS_LOOKUP.get(raw_status.lower())
    if raw_status and norm_status is None:
        errors.append(f"Invalid status '{raw_status}'. Expected one of {', '.join(_VALID_STATUSES)}.")
    elif norm_status == "Superseded" and not str(meta.get("superseded_by", "")).strip():
        errors.append("Status 'Superseded' requires 'superseded_by' field.")

    raw_date = str(meta.get("date", "")).strip()
    if raw_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
        errors.append(f"Date '{raw_date}' must follow ISO format YYYY-MM-DD.")

    if not meta.get("authors"):
        warnings.append("Missing recommended 'authors' field.")

    headings = _extract_headings(body)
    headings_lower = [h.lower() for h in headings]
    missing_sections: list[str] = []
    for canonical, aliases in _REQUIRED_SECTIONS[dt]:
        if not any(any(a in hl for a in aliases) for hl in headings_lower):
            missing_sections.append(canonical)
            errors.append(f"Missing required {dt.upper()} section: {canonical}.")

    return {
        "valid": len(errors) == 0,
        "doc_type": dt,
        "metadata": meta,
        "normalized_status": norm_status,
        "headings": headings,
        "missing_sections": missing_sections,
        "errors": errors,
        "warnings": warnings,
    }


def transition_decision_status(
    record: dict[str, Any],
    target_status: str,
    superseded_by: str | None = None,
    reason: str = "",
) -> dict[str, Any]:
    """Validate and apply a lifecycle status transition on an ADR/RFC record."""
    if not isinstance(record, dict):
        raise ValueError("record must be a dict")
    current_raw = str(record.get("status", "")).strip()
    current = _STATUS_LOOKUP.get(current_raw.lower())
    if current is None:
        raise ValueError(f"Invalid current status: '{current_raw}'")

    target = _STATUS_LOOKUP.get(str(target_status).strip().lower())
    if target is None:
        raise ValueError(f"Invalid target status: '{target_status}'")

    allowed = _TRANSITIONS[current]
    if target not in allowed:
        return {
            "allowed": False,
            "record_id": str(record.get("id", "")),
            "from_status": current,
            "to_status": target,
            "allowed_targets": sorted(allowed),
            "error": f"Transition {current} -> {target} is not permitted.",
        }

    if target == "Superseded" and not (superseded_by or str(record.get("superseded_by", "")).strip()):
        return {
            "allowed": False,
            "record_id": str(record.get("id", "")),
            "from_status": current,
            "to_status": target,
            "allowed_targets": sorted(allowed),
            "error": "Transitioning to 'Superseded' requires 'superseded_by'.",
        }

    updated = dict(record)
    updated["status"] = target
    if target == "Superseded":
        updated["superseded_by"] = (superseded_by or str(record.get("superseded_by", ""))).strip()
    history = list(updated.get("history") or [])
    history.append({"from": current, "to": target, "reason": reason.strip()})
    updated["history"] = history

    return {
        "allowed": True,
        "record_id": str(updated.get("id", "")),
        "from_status": current,
        "to_status": target,
        "record": updated,
    }


def _audit_links(records: list[dict[str, Any]]) -> list[dict[str, str]]:
    by_id = {str(r.get("id", "")).strip(): r for r in records if str(r.get("id", "")).strip()}
    issues: list[dict[str, str]] = []
    for rec in records:
        rid = str(rec.get("id", "")).strip()
        for dep in rec.get("depends_on") or []:
            dep_id = str(dep).strip()
            if dep_id and dep_id not in by_id:
                issues.append({"record_id": rid, "type": "DANGLING_DEPENDS_ON", "target": dep_id})
        for old_id in rec.get("supersedes") or []:
            oid = str(old_id).strip()
            if oid not in by_id:
                issues.append({"record_id": rid, "type": "DANGLING_SUPERSEDES", "target": oid})
            else:
                old_rec = by_id[oid]
                if str(old_rec.get("status", "")).lower() != "superseded":
                    issues.append({"record_id": oid, "type": "STATUS_NOT_SUPERSEDED", "target": rid})
                if str(old_rec.get("superseded_by", "")).strip() != rid:
                    issues.append({"record_id": oid, "type": "ASYMMETRIC_SUPERSESSION", "target": rid})
        sb = str(rec.get("superseded_by", "")).strip()
        if sb and sb not in by_id:
            issues.append({"record_id": rid, "type": "DANGLING_SUPERSEDED_BY", "target": sb})
    return issues


def build_decision_index(
    records: list[dict[str, Any]],
    group_by: str = "status",
    title: str = "Architecture Decision Index",
) -> dict[str, Any]:
    """Generate a Markdown decision catalog and audit cross-references."""
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    if group_by not in ("none", "status", "tag"):
        raise ValueError(f"Unsupported group_by: {group_by}")

    status_counts: dict[str, int] = defaultdict(int)
    for rec in records:
        st = _STATUS_LOOKUP.get(str(rec.get("status", "")).strip().lower(), "Unknown")
        status_counts[st] += 1

    issues = _audit_links(records)
    lines = [f"# {title}", ""]
    lines.append("Summary: " + ", ".join(f"{k}: {v}" for k, v in sorted(status_counts.items())))
    lines.append("")

    def _row(rec: dict[str, Any]) -> str:
        rid = str(rec.get("id", "N/A"))
        rtitle = str(rec.get("title", "Untitled")).replace("|", "/")
        st = _STATUS_LOOKUP.get(str(rec.get("status", "")).strip().lower(), str(rec.get("status", "Unknown")))
        dt = str(rec.get("date", ""))
        tags = ", ".join(str(t) for t in (rec.get("tags") or []))
        path = str(rec.get("path", f"{rid.lower()}.md"))
        return f"| [{rid}]({path}) | {rtitle} | `{st}` | {dt} | {tags} |"

    sorted_recs = sorted(records, key=lambda r: str(r.get("id", "")))
    if group_by == "none":
        lines.extend(["| ID | Title | Status | Date | Tags |", "| --- | --- | --- | --- | --- |"])
        lines.extend(_row(r) for r in sorted_recs)
    elif group_by == "status":
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in sorted_recs:
            st = _STATUS_LOOKUP.get(str(r.get("status", "")).strip().lower(), "Unknown")
            grouped[st].append(r)
        for st in list(_VALID_STATUSES) + (["Unknown"] if "Unknown" in grouped else []):
            if st not in grouped:
                continue
            lines.extend([f"## {st} ({len(grouped[st])})", "", "| ID | Title | Status | Date | Tags |", "| --- | --- | --- | --- | --- |"])
            lines.extend(_row(r) for r in grouped[st])
            lines.append("")
    else:
        grouped_tag: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in sorted_recs:
            tags = r.get("tags") or ["untagged"]
            for t in tags:
                grouped_tag[str(t)].append(r)
        for tag in sorted(grouped_tag):
            lines.extend([f"## {tag}", "", "| ID | Title | Status | Date | Tags |", "| --- | --- | --- | --- | --- |"])
            lines.extend(_row(r) for r in grouped_tag[tag])
            lines.append("")

    if issues:
        lines.extend(["## Reference Integrity Warnings", ""])
        for iss in issues:
            lines.append(f"- `{iss['type']}`: {iss['record_id']} -> {iss['target']}")

    return {
        "record_count": len(records),
        "status_counts": dict(status_counts),
        "issue_count": len(issues),
        "issues": issues,
        "markdown": "\n".join(lines).strip(),
    }


def _find_cycles(edges: list[tuple[str, str]]) -> list[list[str]]:
    adj: dict[str, list[str]] = defaultdict(list)
    nodes: set[str] = set()
    for u, v in edges:
        adj[u].append(v)
        nodes.add(u)
        nodes.add(v)

    visited: set[str] = set()
    in_stack: set[str] = set()
    stack: list[str] = []
    cycles: list[list[str]] = []

    def _dfs(node: str) -> None:
        visited.add(node)
        in_stack.add(node)
        stack.append(node)
        for nxt in adj.get(node, []):
            if nxt not in visited:
                _dfs(nxt)
            elif nxt in in_stack:
                start = stack.index(nxt)
                cycles.append(stack[start:] + [nxt])
        stack.pop()
        in_stack.remove(node)

    for n in sorted(nodes):
        if n not in visited:
            _dfs(n)
    return cycles


def _safe_node_id(raw_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", raw_id) or "node"


def render_dependency_mermaid(records: list[dict[str, Any]], direction: str = "LR") -> dict[str, Any]:
    """Render a Mermaid flowchart showing ADR/RFC dependencies and supersessions."""
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    if direction not in ("LR", "TD"):
        raise ValueError(f"Unsupported direction: {direction}")

    lines = [
        f"flowchart {direction}",
        "  classDef accepted fill:#dcfce7,stroke:#15803d,color:#14532d",
        "  classDef proposed fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a",
        "  classDef draft fill:#f1f5f9,stroke:#475569,color:#0f172a",
        "  classDef superseded fill:#fef3c7,stroke:#b45309,color:#78350f",
        "  classDef rejected fill:#fee2e2,stroke:#b91c1c,color:#7f1d1d",
        "  classDef deprecated fill:#e2e8f0,stroke:#64748b,color:#334155",
    ]
    known_ids: set[str] = set()
    edges: list[tuple[str, str]] = []

    for rec in records:
        rid = str(rec.get("id", "")).strip()
        if not rid:
            continue
        known_ids.add(rid)
        nid = _safe_node_id(rid)
        title = str(rec.get("title", rid)).replace('"', "'")
        st = _STATUS_LOOKUP.get(str(rec.get("status", "")).strip().lower(), "Draft")
        lines.append(f'  {nid}["{rid}: {title} ({st})"]:::{st.lower()}')

    for rec in records:
        rid = str(rec.get("id", "")).strip()
        if not rid:
            continue
        src = _safe_node_id(rid)
        for dep in rec.get("depends_on") or []:
            dep_id = str(dep).strip()
            if dep_id:
                dst = _safe_node_id(dep_id)
                lines.append(f"  {src} -->|depends on| {dst}")
                edges.append((rid, dep_id))
        for old_id in rec.get("supersedes") or []:
            oid = str(old_id).strip()
            if oid:
                dst = _safe_node_id(oid)
                lines.append(f"  {src} -.->|supersedes| {dst}")
                edges.append((rid, oid))

    cycles = _find_cycles(edges)
    return {
        "node_count": len(known_ids),
        "edge_count": len(edges),
        "has_cycles": len(cycles) > 0,
        "cycles": cycles,
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "validate_decision_doc":
        return validate_decision_doc(markdown=args.get("markdown", ""), doc_type=args.get("doc_type", "adr"))
    if name == "transition_decision_status":
        return transition_decision_status(
            record=args.get("record", {}),
            target_status=args.get("target_status", ""),
            superseded_by=args.get("superseded_by"),
            reason=args.get("reason", ""),
        )
    if name == "build_decision_index":
        return build_decision_index(
            records=args.get("records", []),
            group_by=args.get("group_by", "status"),
            title=args.get("title", "Architecture Decision Index"),
        )
    if name == "render_dependency_mermaid":
        return render_dependency_mermaid(records=args.get("records", []), direction=args.get("direction", "LR"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="RFC & ADR Architecture Decision Studio CLI")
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
