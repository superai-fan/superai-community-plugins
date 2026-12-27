"""Pure-stdlib Architecture Decision Record (ADR) workflow toolkit."""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-adr-arch-skill"

_VALID_STATUSES = ("proposed", "accepted", "deprecated", "superseded", "rejected")
_ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "proposed": ("accepted", "rejected", "deprecated"),
    "accepted": ("deprecated", "superseded"),
    "deprecated": ("superseded",),
    "superseded": (),
    "rejected": (),
}
_ADR_ID_RE = re.compile(r"\bADR-(\d{1,6})\b", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$", re.MULTILINE)
_CHANGELOG_LINE_RE = re.compile(
    r"^\s*[-*]\s*(\d{4}-\d{2}-\d{2}):\s*(.+?)\s*$", re.MULTILINE
)

_REQUIRED_SECTIONS: dict[str, tuple[str, ...]] = {
    "madr": (
        "context",
        "decision drivers",
        "considered options",
        "decision outcome",
        "consequences",
    ),
    "nygard": (
        "context",
        "decision",
        "consequences",
    ),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "create_adr",
        "description": "Create a numbered MADR or Nygard ADR Markdown document with trade-off matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "template": {"type": "string", "enum": ["madr", "nygard"]},
                "number": {"type": "integer"},
                "existing_ids": {"type": "array", "items": {"type": "string"}},
                "status": {"type": "string", "enum": list(_VALID_STATUSES)},
                "date": {"type": "string"},
                "deciders": {"type": "array", "items": {"type": "string"}},
                "context": {"type": "string"},
                "drivers": {"type": "array", "items": {"type": "string"}},
                "options": {"type": "array", "items": {"type": "object"}},
                "decision": {"type": "string"},
                "positive_consequences": {"type": "array", "items": {"type": "string"}},
                "negative_consequences": {"type": "array", "items": {"type": "string"}},
                "supersedes": {"type": "array", "items": {"type": "string"}},
                "related": {"type": "array", "items": {"type": "string"}},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title"],
        },
    },
    {
        "name": "validate_adr",
        "description": "Validate an ADR Markdown document for required sections, metadata, and trade-off matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "template": {"type": "string", "enum": ["auto", "madr", "nygard"]},
            },
            "required": ["content"],
        },
    },
    {
        "name": "transition_status",
        "description": "Transition an ADR status with lifecycle validation and append a changelog entry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "new_status": {"type": "string", "enum": list(_VALID_STATUSES)},
                "date": {"type": "string"},
                "superseded_by": {"type": "string"},
                "note": {"type": "string"},
            },
            "required": ["content", "new_status"],
        },
    },
    {
        "name": "analyze_graph",
        "description": "Analyze ADR supersession and related links for broken refs, asymmetry, and cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "adrs": {"type": "array"},
            },
            "required": ["adrs"],
        },
    },
    {
        "name": "render_index",
        "description": "Render an ADR Markdown index table, status counts, and chronological changelog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "adrs": {"type": "array"},
                "title": {"type": "string"},
            },
            "required": ["adrs"],
        },
    },
]


def _normalize_id(raw: str) -> str:
    match = _ADR_ID_RE.search(str(raw).strip())
    if not match:
        return str(raw).strip().upper()
    return f"ADR-{int(match.group(1)):04d}"


def _next_adr_id(existing_ids: list[str] | None = None, explicit_number: int | None = None) -> str:
    if explicit_number is not None:
        if int(explicit_number) < 1:
            raise ValueError("number must be >= 1")
        return f"ADR-{int(explicit_number):04d}"
    highest = 0
    for item in existing_ids or []:
        match = _ADR_ID_RE.search(str(item))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"ADR-{highest + 1:04d}"


def _slugify(title: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return cleaned[:64] or "untitled-decision"


def _parse_list_field(raw: str) -> list[str]:
    stripped = raw.strip()
    if not stripped or stripped.lower() in ("none", "[]", "n/a"):
        return []
    if stripped.startswith("[") and stripped.endswith("]"):
        stripped = stripped[1:-1]
    parts = [p.strip().strip("'\"") for p in stripped.split(",")]
    return [p for p in parts if p]


def _parse_frontmatter(content: str) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    lines = content.splitlines()
    if lines and lines[0].strip() == "---":
        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        if end_idx is not None:
            for line in lines[1:end_idx]:
                if ":" not in line:
                    continue
                key, val = line.split(":", 1)
                k = key.strip().lower().replace("-", "_")
                v = val.strip()
                if k in ("supersedes", "related", "tags", "deciders"):
                    meta[k] = _parse_list_field(v)
                else:
                    meta[k] = v.strip("'\"")
    return meta


def _parse_adr(entry: Any) -> dict[str, Any]:
    if isinstance(entry, dict) and "content" not in entry:
        adr_id = _normalize_id(entry.get("id", "ADR-0000"))
        return {
            "id": adr_id,
            "title": str(entry.get("title", "Untitled")).strip(),
            "status": str(entry.get("status", "proposed")).strip().lower(),
            "date": str(entry.get("date", "")).strip(),
            "supersedes": [_normalize_id(x) for x in entry.get("supersedes", []) if str(x).strip()],
            "superseded_by": _normalize_id(entry["superseded_by"]) if entry.get("superseded_by") else "",
            "related": [_normalize_id(x) for x in entry.get("related", []) if str(x).strip()],
            "tags": [str(x).strip() for x in entry.get("tags", []) if str(x).strip()],
            "deciders": [str(x).strip() for x in entry.get("deciders", []) if str(x).strip()],
            "changelog": entry.get("changelog", []),
            "headings": [],
            "body": "",
        }

    content = entry["content"] if isinstance(entry, dict) else str(entry)
    meta = _parse_frontmatter(content)

    # Extract title and ID from H1 heading when present.
    h1_match = re.search(r"^#\s+(.+?)\s*$", content, re.MULTILINE)
    raw_h1 = h1_match.group(1).strip() if h1_match else ""
    id_from_h1 = _ADR_ID_RE.search(raw_h1)
    adr_id = _normalize_id(meta.get("id") or (id_from_h1.group(0) if id_from_h1 else "ADR-0000"))
    title = meta.get("title") or re.sub(r"^ADR-\d+\s*[:—-]?\s*", "", raw_h1, flags=re.IGNORECASE).strip() or "Untitled"

    # Fallback inline metadata lines for Nygard style docs.
    def _inline_field(label: str) -> str:
        pat = re.compile(rf"^\s*(?:[-*]\s*)?\*?\*{label}:?\*?\*:?\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
        match = pat.search(content)
        if not match:
            pat_plain = re.compile(rf"^\s*(?:[-*]\s*)?{label}:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
            match = pat_plain.search(content)
        return match.group(1).strip() if match else ""

    status = (meta.get("status") or _inline_field("status") or "proposed").lower().strip("` ")
    adr_date = (meta.get("date") or _inline_field("date") or "").strip("` ")
    sup_raw = meta.get("supersedes")
    if sup_raw is None:
        sup_raw = _parse_list_field(_inline_field("supersedes"))
    supersedes = [_normalize_id(x) for x in sup_raw if x and _ADR_ID_RE.search(x)]

    sup_by_raw = meta.get("superseded_by") or _inline_field("superseded_by") or _inline_field("superseded by")
    superseded_by = _normalize_id(sup_by_raw) if sup_by_raw and _ADR_ID_RE.search(sup_by_raw) else ""

    rel_raw = meta.get("related")
    if rel_raw is None:
        rel_raw = _parse_list_field(_inline_field("related"))
    related = [_normalize_id(x) for x in rel_raw if x and _ADR_ID_RE.search(x)]

    headings = [m.group(2).strip().lower() for m in _HEADING_RE.finditer(content)]
    changelog: list[dict[str, str]] = []
    if "## changelog" in content.lower():
        sec = re.split(r"##\s+changelog", content, flags=re.IGNORECASE, maxsplit=1)[1]
        for cm in _CHANGELOG_LINE_RE.finditer(sec):
            changelog.append({"date": cm.group(1), "entry": cm.group(2)})

    return {
        "id": adr_id,
        "title": title,
        "status": status,
        "date": adr_date,
        "supersedes": supersedes,
        "superseded_by": superseded_by,
        "related": related,
        "tags": meta.get("tags", []),
        "deciders": meta.get("deciders", []),
        "changelog": changelog,
        "headings": headings,
        "heading_id": _normalize_id(id_from_h1.group(0)) if id_from_h1 else "",
        "body": content,
    }


def _render_tradeoff_matrix(drivers: list[str], options: list[dict[str, Any]]) -> list[str]:
    if not options:
        return []
    cols = drivers or ["Complexity", "Performance", "Maintainability"]
    header = "| Option | " + " | ".join(cols) + " |"
    sep = "| --- | " + " | ".join("---" for _ in cols) + " |"
    rows = [header, sep]
    for opt in options:
        name = str(opt.get("name", "Option")).strip()
        scores = opt.get("scores", {}) if isinstance(opt.get("scores"), dict) else {}
        vals = [str(scores.get(col, "TBD")).strip() or "TBD" for col in cols]
        rows.append(f"| {name} | " + " | ".join(vals) + " |")
    return rows


def create_adr(
    title: str,
    template: str = "madr",
    number: int | None = None,
    existing_ids: list[str] | None = None,
    status: str = "proposed",
    adr_date: str | None = None,
    deciders: list[str] | None = None,
    context: str = "",
    drivers: list[str] | None = None,
    options: list[dict[str, Any]] | None = None,
    decision: str = "",
    positive_consequences: list[str] | None = None,
    negative_consequences: list[str] | None = None,
    supersedes: list[str] | None = None,
    related: list[str] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Create a numbered MADR or Nygard ADR Markdown document."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    tmpl = template.strip().lower()
    if tmpl not in ("madr", "nygard"):
        raise ValueError("template must be 'madr' or 'nygard'")
    st = status.strip().lower()
    if st not in _VALID_STATUSES:
        raise ValueError(f"status must be one of {_VALID_STATUSES}")
    dt = adr_date or date.today().isoformat()
    if not _ISO_DATE_RE.match(dt):
        raise ValueError("date must be in YYYY-MM-DD format")

    adr_id = _next_adr_id(existing_ids=existing_ids, explicit_number=number)
    filename = f"{adr_id.lower()}-{_slugify(title)}.md"
    sup_norm = [_normalize_id(s) for s in (supersedes or []) if str(s).strip()]
    rel_norm = [_normalize_id(r) for r in (related or []) if str(r).strip()]
    dec_list = [str(d).strip() for d in (deciders or ["architecture-team"]) if str(d).strip()]
    tag_list = [str(t).strip() for t in (tags or []) if str(t).strip()]
    drv_list = [str(d).strip() for d in (drivers or ["Maintainability", "Reliability", "Delivery speed"]) if str(d).strip()]
    opt_list = options if options else [
        {"name": "Option A (Proposed)", "scores": {d: "High" for d in drv_list}},
        {"name": "Option B (Status quo)", "scores": {d: "Medium" for d in drv_list}},
    ]
    pos_list = positive_consequences or ["Improves clarity and long-term maintainability."]
    neg_list = negative_consequences or ["Introduces initial migration and documentation overhead."]

    lines: list[str] = [
        "---",
        f"id: {adr_id}",
        f"title: {title.strip()}",
        f"status: {st}",
        f"date: {dt}",
        f"deciders: [{', '.join(dec_list)}]",
        f"supersedes: [{', '.join(sup_norm)}]",
        "superseded_by: ",
        f"related: [{', '.join(rel_norm)}]",
        f"tags: [{', '.join(tag_list)}]",
        "---",
        "",
        f"# {adr_id}: {title.strip()}",
        "",
        f"- **Status:** {st}",
        f"- **Date:** {dt}",
        f"- **Deciders:** {', '.join(dec_list)}",
    ]
    if sup_norm:
        lines.append(f"- **Supersedes:** {', '.join(sup_norm)}")
    if rel_norm:
        lines.append(f"- **Related:** {', '.join(rel_norm)}")

    if tmpl == "madr":
        lines.extend([
            "",
            "## Context and Problem Statement",
            context.strip() or "Describe the technical context, constraints, and decision problem.",
            "",
            "## Decision Drivers",
        ])
        lines.extend(f"- {drv}" for drv in drv_list)
        lines.extend(["", "## Considered Options"])
        lines.extend(f"- **{opt.get('name', 'Option')}**" for opt in opt_list)
        lines.extend(["", "### Trade-off Matrix"])
        lines.extend(_render_tradeoff_matrix(drv_list, opt_list))
        lines.extend([
            "",
            "## Decision Outcome",
            decision.strip() or f"Chosen option: **{opt_list[0].get('name', 'Option A')}**.",
            "",
            "## Consequences",
            "### Positive",
        ])
        lines.extend(f"- {p}" for p in pos_list)
        lines.extend(["", "### Negative"])
        lines.extend(f"- {n}" for n in neg_list)
    else:
        lines.extend([
            "",
            "## Context",
            context.strip() or "Describe the forces at play: technical, operational, and organizational.",
            "",
            "## Decision",
            decision.strip() or "State the architecture decision clearly and concisely.",
            "",
            "## Consequences",
        ])
        lines.extend(f"- (+) {p}" for p in pos_list)
        lines.extend(f"- (-) {n}" for n in neg_list)

    lines.extend([
        "",
        "## Changelog",
        f"- {dt}: Created with status `{st}`.",
        "",
    ])
    return {
        "adr_id": adr_id,
        "filename": filename,
        "template": tmpl,
        "status": st,
        "date": dt,
        "markdown": "\n".join(lines),
    }


def _check_tradeoff_matrix(body: str) -> dict[str, Any]:
    table_lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|") and ln.strip().endswith("|")]
    if len(table_lines) < 3:
        return {"present": False, "rows": 0, "columns": 0, "tbd_cells": 0}
    header_cells = [c.strip() for c in table_lines[0].strip("|").split("|")]
    data_rows = []
    tbd_cells = 0
    for ln in table_lines[2:]:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if len(cells) < 2:
            continue
        data_rows.append(cells)
        tbd_cells += sum(1 for c in cells[1:] if not c or c.upper() == "TBD")
    return {
        "present": len(data_rows) >= 2 and len(header_cells) >= 3,
        "rows": len(data_rows),
        "columns": len(header_cells),
        "tbd_cells": tbd_cells,
    }


def validate_adr(content: str, template: str = "auto") -> dict[str, Any]:
    """Parse and validate an ADR document against MADR or Nygard rules."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    parsed = _parse_adr(content)
    headings = parsed["headings"]

    tmpl = template.strip().lower()
    if tmpl == "auto":
        tmpl = "madr" if any("decision drivers" in h or "considered options" in h for h in headings) else "nygard"
    if tmpl not in ("madr", "nygard"):
        raise ValueError("template must be 'auto', 'madr', or 'nygard'")

    issues: list[str] = []
    score = 100
    if parsed["id"] == "ADR-0000":
        issues.append("missing_adr_id")
        score -= 10
    if parsed["heading_id"] and parsed["heading_id"] != parsed["id"]:
        issues.append(f"id_mismatch:{parsed['id']}_vs_{parsed['heading_id']}")
        score -= 10
    if parsed["status"] not in _VALID_STATUSES:
        issues.append(f"invalid_status:{parsed['status']}")
        score -= 15
    if not _ISO_DATE_RE.match(parsed["date"]):
        issues.append("invalid_or_missing_date")
        score -= 10
    if parsed["status"] == "superseded" and not parsed["superseded_by"]:
        issues.append("superseded_missing_superseded_by")
        score -= 10

    missing_sections: list[str] = []
    for req in _REQUIRED_SECTIONS[tmpl]:
        if not any(req in h for h in headings):
            missing_sections.append(req)
            issues.append(f"missing_section:{req}")
            score -= 12

    matrix = _check_tradeoff_matrix(content)
    if tmpl == "madr":
        if not matrix["present"]:
            issues.append("missing_or_incomplete_tradeoff_matrix")
            score -= 12
        elif matrix["tbd_cells"] > 0:
            issues.append(f"tradeoff_matrix_has_{matrix['tbd_cells']}_tbd_cells")
            score -= 5

    score = max(0, score)
    return {
        "valid": len(issues) == 0,
        "template_detected": tmpl,
        "score": score,
        "metadata": {
            "id": parsed["id"],
            "title": parsed["title"],
            "status": parsed["status"],
            "date": parsed["date"],
            "supersedes": parsed["supersedes"],
            "superseded_by": parsed["superseded_by"],
            "related": parsed["related"],
        },
        "missing_sections": missing_sections,
        "tradeoff_matrix": matrix,
        "issues": issues,
    }


def transition_status(
    content: str,
    new_status: str,
    transition_date: str | None = None,
    superseded_by: str | None = None,
    note: str = "",
) -> dict[str, Any]:
    """Enforce ADR lifecycle transitions and rewrite status + changelog."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    target = new_status.strip().lower()
    if target not in _VALID_STATUSES:
        raise ValueError(f"new_status must be one of {_VALID_STATUSES}")
    dt = transition_date or date.today().isoformat()
    if not _ISO_DATE_RE.match(dt):
        raise ValueError("date must be in YYYY-MM-DD format")

    parsed = _parse_adr(content)
    current = parsed["status"]
    if target == current:
        raise ValueError(f"ADR {parsed['id']} is already in status '{current}'")
    allowed = _ALLOWED_TRANSITIONS.get(current, ())
    if target not in allowed:
        raise ValueError(f"Invalid transition from '{current}' to '{target}'. Allowed: {list(allowed)}")
    if target == "superseded" and not superseded_by:
        raise ValueError("superseded_by is required when transitioning to 'superseded'")

    sup_id = _normalize_id(superseded_by) if superseded_by else ""
    updated = re.sub(r"(?im)^(status:\s*).*$", rf"\g<1>{target}", content)
    updated = re.sub(r"(?im)^(-\s*\*\*Status:\*\*\s*).*$", rf"\g<1>{target}", updated)
    updated = re.sub(r"(?im)^(date:\s*).*$", rf"\g<1>{dt}", updated)
    updated = re.sub(r"(?im)^(-\s*\*\*Date:\*\*\s*).*$", rf"\g<1>{dt}", updated)
    if sup_id:
        if re.search(r"(?im)^superseded_by:", updated):
            updated = re.sub(r"(?im)^(superseded_by:\s*).*$", rf"\g<1>{sup_id}", updated)
        if re.search(r"(?im)^-\s*\*\*Superseded By:\*\*", updated):
            updated = re.sub(r"(?im)^(-\s*\*\*Superseded By:\*\*\s*).*$", rf"\g<1>{sup_id}", updated)
        else:
            updated = re.sub(
                r"(?im)^(-\s*\*\*Status:\*\*.*$)",
                rf"\g<1>\n- **Superseded By:** {sup_id}",
                updated,
                count=1,
            )

    suffix = f" by {sup_id}" if sup_id else ""
    reason = f" — {note.strip()}" if note.strip() else ""
    entry = f"- {dt}: Status changed `{current}` -> `{target}`{suffix}{reason}."
    if "## changelog" in updated.lower():
        updated = updated.rstrip() + "\n" + entry + "\n"
    else:
        updated = updated.rstrip() + "\n\n## Changelog\n" + entry + "\n"

    return {
        "adr_id": parsed["id"],
        "previous_status": current,
        "new_status": target,
        "superseded_by": sup_id,
        "date": dt,
        "markdown": updated,
    }


def analyze_graph(adrs: list[Any]) -> dict[str, Any]:
    """Analyze supersession and related links across a collection of ADRs."""
    if not isinstance(adrs, list):
        raise ValueError("adrs must be a list")
    nodes: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for raw in adrs:
        parsed = _parse_adr(raw)
        adr_id = parsed["id"]
        if adr_id in nodes:
            duplicates.append(adr_id)
        nodes[adr_id] = parsed

    broken_links: list[dict[str, str]] = []
    asymmetric_links: list[dict[str, str]] = []
    edges: dict[str, str] = {}
    orphan_superseded: list[str] = []

    for adr_id, node in nodes.items():
        for old_id in node["supersedes"]:
            if old_id not in nodes:
                broken_links.append({"from": adr_id, "type": "supersedes", "target": old_id})
            else:
                edges[old_id] = adr_id
                if nodes[old_id]["superseded_by"] != adr_id:
                    asymmetric_links.append({"new_adr": adr_id, "old_adr": old_id, "reason": "missing_backlink_superseded_by"})
        sup_by = node["superseded_by"]
        if sup_by:
            if sup_by not in nodes:
                broken_links.append({"from": adr_id, "type": "superseded_by", "target": sup_by})
            else:
                edges.setdefault(adr_id, sup_by)
                if adr_id not in nodes[sup_by]["supersedes"]:
                    asymmetric_links.append({"new_adr": sup_by, "old_adr": adr_id, "reason": "missing_forward_supersedes"})
        for rel_id in node["related"]:
            if rel_id not in nodes:
                broken_links.append({"from": adr_id, "type": "related", "target": rel_id})
        if node["status"] == "superseded" and not sup_by and adr_id not in edges:
            orphan_superseded.append(adr_id)

    cycles: list[list[str]] = []
    seen_cycle_keys: set[tuple[str, ...]] = set()
    active_chains: dict[str, str] = {}
    for start in sorted(nodes.keys()):
        curr = start
        visited: list[str] = [curr]
        while curr in edges:
            nxt = edges[curr]
            if nxt in visited:
                raw_cycle = visited[visited.index(nxt):]
                min_idx = raw_cycle.index(min(raw_cycle))
                canonical = raw_cycle[min_idx:] + raw_cycle[:min_idx]
                key = tuple(canonical)
                if key not in seen_cycle_keys:
                    seen_cycle_keys.add(key)
                    cycles.append(canonical + [canonical[0]])
                curr = ""
                break
            visited.append(nxt)
            curr = nxt
        if curr:
            active_chains[start] = curr

    healthy = not (duplicates or broken_links or asymmetric_links or cycles or orphan_superseded)
    return {
        "total_adrs": len(nodes),
        "healthy": healthy,
        "duplicates": duplicates,
        "broken_links": broken_links,
        "asymmetric_links": asymmetric_links,
        "cycles": cycles,
        "orphan_superseded": orphan_superseded,
        "active_resolution": active_chains,
    }


def render_index(adrs: list[Any], title: str = "Architecture Decision Records") -> dict[str, Any]:
    """Render a Markdown ADR index table, status counts, and chronological changelog."""
    if not isinstance(adrs, list):
        raise ValueError("adrs must be a list")
    parsed_list = sorted((_parse_adr(a) for a in adrs), key=lambda item: item["id"])
    counts: dict[str, int] = {st: 0 for st in _VALID_STATUSES}
    changelog_events: list[dict[str, str]] = []
    for item in parsed_list:
        st = item["status"]
        counts[st] = counts.get(st, 0) + 1
        for ch in item.get("changelog", []):
            changelog_events.append({
                "date": str(ch.get("date", item["date"])),
                "adr_id": item["id"],
                "entry": str(ch.get("entry", "")),
            })

    changelog_events.sort(key=lambda e: (e["date"], e["adr_id"]), reverse=True)
    lines: list[str] = [
        f"# {title.strip() or 'Architecture Decision Records'}",
        "",
        "## Status Summary",
        "| Status | Count |",
        "| --- | --- |",
    ]
    for st in _VALID_STATUSES:
        lines.append(f"| `{st}` | {counts.get(st, 0)} |")

    lines.extend([
        "",
        "## Decision Index",
        "| ID | Title | Status | Date | Supersedes | Superseded By |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for item in parsed_list:
        sup = ", ".join(item["supersedes"]) or "—"
        sup_by = item["superseded_by"] or "—"
        lines.append(
            f"| `{item['id']}` | {item['title']} | `{item['status']}` | {item['date'] or 'TBD'} | {sup} | {sup_by} |"
        )

    lines.extend(["", "## Changelog"])
    if changelog_events:
        for ev in changelog_events:
            lines.append(f"- **{ev['date']}** (`{ev['adr_id']}`): {ev['entry']}")
    else:
        lines.append("- No changelog entries recorded.")

    return {
        "total": len(parsed_list),
        "status_counts": counts,
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "create_adr":
            result = create_adr(
                title=payload["title"],
                template=str(payload.get("template", "madr")),
                number=payload.get("number"),
                existing_ids=payload.get("existing_ids"),
                status=str(payload.get("status", "proposed")),
                adr_date=payload.get("date"),
                deciders=payload.get("deciders"),
                context=str(payload.get("context", "")),
                drivers=payload.get("drivers"),
                options=payload.get("options"),
                decision=str(payload.get("decision", "")),
                positive_consequences=payload.get("positive_consequences"),
                negative_consequences=payload.get("negative_consequences"),
                supersedes=payload.get("supersedes"),
                related=payload.get("related"),
                tags=payload.get("tags"),
            )
        elif name == "validate_adr":
            result = validate_adr(payload["content"], str(payload.get("template", "auto")))
        elif name == "transition_status":
            result = transition_status(
                content=payload["content"],
                new_status=payload["new_status"],
                transition_date=payload.get("date"),
                superseded_by=payload.get("superseded_by"),
                note=str(payload.get("note", "")),
            )
        elif name == "analyze_graph":
            result = analyze_graph(payload["adrs"])
        elif name == "render_index":
            result = render_index(payload["adrs"], str(payload.get("title", "Architecture Decision Records")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="ADR workflow toolkit")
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
