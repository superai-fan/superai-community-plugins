"""PRD-to-Test Requirement Traceability Matrix (需求到测试用例追溯矩阵引擎).

Pure Python 3.12 standard-library plugin providing:
- Cross-linking between PRD requirements, design sections, API endpoints, and test IDs
- Priority-weighted coverage metrics and orphan artifact detection
- Markdown traceability matrix rendering
- Zero-CDN self-contained HTML traceability matrix report rendering
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-spec-req-tracer"

_PRIORITY_WEIGHTS = {"P0": 3.0, "P1": 2.0, "P2": 1.0, "P3": 0.5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_trace_matrix",
        "description": "Cross-link requirements, design sections, API endpoints, and test IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requirements": {"type": "array", "items": {"type": "object"}},
                "designs": {"type": "array", "items": {"type": "object"}},
                "apis": {"type": "array", "items": {"type": "object"}},
                "tests": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["requirements"],
        },
    },
    {
        "name": "audit_trace_gaps",
        "description": "Audit uncovered requirements, P0/P1 gaps, and orphan artifacts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requirements": {"type": "array", "items": {"type": "object"}},
                "designs": {"type": "array", "items": {"type": "object"}},
                "apis": {"type": "array", "items": {"type": "object"}},
                "tests": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["requirements"],
        },
    },
    {
        "name": "render_matrix_markdown",
        "description": "Render the requirement traceability matrix as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requirements": {"type": "array", "items": {"type": "object"}},
                "designs": {"type": "array", "items": {"type": "object"}},
                "apis": {"type": "array", "items": {"type": "object"}},
                "tests": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Requirement Traceability Matrix"},
            },
            "required": ["requirements"],
        },
    },
    {
        "name": "render_matrix_html",
        "description": "Render a zero-CDN self-contained HTML requirement traceability matrix report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requirements": {"type": "array", "items": {"type": "object"}},
                "designs": {"type": "array", "items": {"type": "object"}},
                "apis": {"type": "array", "items": {"type": "object"}},
                "tests": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Requirement Traceability Matrix"},
            },
            "required": ["requirements"],
        },
    },
]


def _index_artifacts(
    items: list[dict[str, Any]] | None,
    valid_req_ids: set[str],
    id_field: str = "id",
) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    req_to_art: dict[str, list[str]] = defaultdict(list)
    orphans: list[dict[str, Any]] = []
    for item in items or []:
        art_id = str(item.get(id_field) or item.get("endpoint") or item.get("name") or "").strip()
        if not art_id:
            continue
        linked = [str(r).strip() for r in (item.get("req_ids") or []) if str(r).strip()]
        if not linked:
            orphans.append({"artifact": art_id, "reason": "no_req_ids"})
            continue
        for rid in linked:
            if rid in valid_req_ids:
                if art_id not in req_to_art[rid]:
                    req_to_art[rid].append(art_id)
            else:
                orphans.append({"artifact": art_id, "reason": f"unknown_req:{rid}"})
    return req_to_art, orphans


def build_trace_matrix(
    requirements: list[dict[str, Any]],
    designs: list[dict[str, Any]] | None = None,
    apis: list[dict[str, Any]] | None = None,
    tests: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a cross-linked traceability matrix from requirements to design, API, and tests."""
    if not isinstance(requirements, list) or not requirements:
        raise ValueError("requirements must be a non-empty list")

    req_ids: set[str] = set()
    dup_req_ids: list[str] = []
    for r in requirements:
        rid = str(r.get("id", "")).strip()
        if not rid:
            raise ValueError("Each requirement must define a non-empty 'id'")
        if rid in req_ids:
            dup_req_ids.append(rid)
        req_ids.add(rid)

    design_map, orphan_designs = _index_artifacts(designs, req_ids)
    api_map, orphan_apis = _index_artifacts(apis, req_ids)
    test_map, orphan_tests = _index_artifacts(tests, req_ids)

    rows: list[dict[str, Any]] = []
    full_count = 0
    partial_count = 0
    uncovered_count = 0
    total_weight = 0.0
    covered_weight = 0.0
    test_covered_count = 0

    for req in requirements:
        rid = str(req["id"]).strip()
        title = str(req.get("title", rid)).strip()
        priority = str(req.get("priority", "P1")).upper().strip()
        weight = _PRIORITY_WEIGHTS.get(priority, 1.0)
        d_refs = sorted(set(design_map.get(rid, []) + [str(x) for x in (req.get("design_refs") or [])]))
        a_refs = sorted(set(api_map.get(rid, []) + [str(x) for x in (req.get("api_refs") or [])]))
        t_refs = sorted(set(test_map.get(rid, []) + [str(x) for x in (req.get("test_refs") or [])]))

        has_design = bool(d_refs)
        has_api = bool(a_refs)
        has_test = bool(t_refs)
        if has_test:
            test_covered_count += 1

        total_weight += weight
        if has_design and has_test:
            status = "full"
            full_count += 1
            covered_weight += weight
        elif has_design or has_api or has_test:
            status = "partial"
            partial_count += 1
            covered_weight += weight * 0.5
        else:
            status = "uncovered"
            uncovered_count += 1

        rows.append(
            {
                "req_id": rid,
                "title": title,
                "priority": priority,
                "design_refs": d_refs,
                "api_refs": a_refs,
                "test_refs": t_refs,
                "status": status,
            }
        )

    total = len(rows)
    test_cov_pct = round(test_covered_count / total * 100.0, 2) if total else 0.0
    weighted_pct = round(covered_weight / total_weight * 100.0, 2) if total_weight > 0 else 0.0

    return {
        "summary": {
            "total_requirements": total,
            "full_count": full_count,
            "partial_count": partial_count,
            "uncovered_count": uncovered_count,
            "test_coverage_pct": test_cov_pct,
            "weighted_coverage_pct": weighted_pct,
            "duplicate_req_ids": sorted(set(dup_req_ids)),
        },
        "orphans": {
            "designs": orphan_designs,
            "apis": orphan_apis,
            "tests": orphan_tests,
        },
        "matrix": rows,
    }


def audit_trace_gaps(
    requirements: list[dict[str, Any]],
    designs: list[dict[str, Any]] | None = None,
    apis: list[dict[str, Any]] | None = None,
    tests: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Identify missing test/design links, critical P0 gaps, and orphan artifacts."""
    built = build_trace_matrix(requirements, designs=designs, apis=apis, tests=tests)
    gaps: list[dict[str, Any]] = []
    critical_p0_gaps: list[str] = []

    for row in built["matrix"]:
        missing: list[str] = []
        if not row["design_refs"]:
            missing.append("design")
        if not row["test_refs"]:
            missing.append("test")
        if missing:
            sev = "high" if row["priority"] == "P0" else ("medium" if row["priority"] == "P1" else "low")
            gaps.append(
                {
                    "req_id": row["req_id"],
                    "title": row["title"],
                    "priority": row["priority"],
                    "missing": missing,
                    "severity": sev,
                }
            )
            if row["priority"] == "P0":
                critical_p0_gaps.append(row["req_id"])

    orphan_total = sum(len(v) for v in built["orphans"].values())
    return {
        "release_ready": len(critical_p0_gaps) == 0 and built["summary"]["uncovered_count"] == 0,
        "summary": built["summary"],
        "critical_p0_gaps": critical_p0_gaps,
        "gap_count": len(gaps),
        "orphan_count": orphan_total,
        "gaps": gaps,
        "orphans": built["orphans"],
    }


def render_matrix_markdown(
    requirements: list[dict[str, Any]],
    designs: list[dict[str, Any]] | None = None,
    apis: list[dict[str, Any]] | None = None,
    tests: list[dict[str, Any]] | None = None,
    title: str = "Requirement Traceability Matrix",
) -> dict[str, Any]:
    """Render the traceability matrix and summary metrics as Markdown."""
    built = build_trace_matrix(requirements, designs=designs, apis=apis, tests=tests)
    s = built["summary"]
    lines = [
        f"# {title}",
        "",
        f"- **Requirements:** {s['total_requirements']} (Full: {s['full_count']}, Partial: {s['partial_count']}, Uncovered: {s['uncovered_count']})",
        f"- **Test Coverage:** {s['test_coverage_pct']}% | **Weighted Coverage:** {s['weighted_coverage_pct']}%",
        "",
        "| ID | Priority | Title | Design | API | Tests | Status |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in built["matrix"]:
        d = ", ".join(r["design_refs"]) or "-"
        a = ", ".join(r["api_refs"]) or "-"
        t = ", ".join(r["test_refs"]) or "-"
        lines.append(f"| `{r['req_id']}` | `{r['priority']}` | {r['title'].replace('|', '/')} | {d} | {a} | {t} | **{r['status'].upper()}** |")
    return {"summary": s, "markdown": "\n".join(lines)}


def render_matrix_html(
    requirements: list[dict[str, Any]],
    designs: list[dict[str, Any]] | None = None,
    apis: list[dict[str, Any]] | None = None,
    tests: list[dict[str, Any]] | None = None,
    title: str = "Requirement Traceability Matrix",
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML traceability matrix report."""
    built = build_trace_matrix(requirements, designs=designs, apis=apis, tests=tests)
    s = built["summary"]
    safe_title = html.escape(title)

    rows_html: list[str] = []
    for r in built["matrix"]:
        st = r["status"]
        rows_html.append(
            "<tr>"
            f"<td><code>{html.escape(r['req_id'])}</code></td>"
            f'<td><span class="prio prio-{html.escape(r["priority"].lower())}">{html.escape(r["priority"])}</span></td>'
            f"<td>{html.escape(r['title'])}</td>"
            f"<td>{html.escape(', '.join(r['design_refs']) or '-')}</td>"
            f"<td>{html.escape(', '.join(r['api_refs']) or '-')}</td>"
            f"<td>{html.escape(', '.join(r['test_refs']) or '-')}</td>"
            f'<td><span class="badge st-{st}">{st.upper()}</span></td>'
            "</tr>"
        )

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 24px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    h1 { margin: 0 0 16px 0; font-size: 1.5rem; }
    .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 18px; }
    .kpi { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px 16px; }
    .kpi .val { font-size: 1.4rem; font-weight: 700; color: #163a5f; }
    .kpi .lbl { font-size: 0.8rem; color: #64748b; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.9rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }
    th { background: #163a5f; color: #ffffff; }
    .badge, .prio { display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 0.74rem; font-weight: 700; color: #ffffff; }
    .st-full { background: #15803d; }
    .st-partial { background: #b45309; }
    .st-uncovered { background: #b91c1c; }
    .prio-p0 { background: #991b1b; }
    .prio-p1 { background: #1d4ed8; }
    .prio-p2 { background: #475569; }
    .prio-p3 { background: #64748b; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><h1>{safe_title}</h1>"
        '<div class="kpis">'
        f'<div class="kpi"><div class="val">{s["total_requirements"]}</div><div class="lbl">Requirements</div></div>'
        f'<div class="kpi"><div class="val">{s["full_count"]}</div><div class="lbl">Fully Covered</div></div>'
        f'<div class="kpi"><div class="val">{s["test_coverage_pct"]}%</div><div class="lbl">Test Coverage</div></div>'
        f'<div class="kpi"><div class="val">{s["weighted_coverage_pct"]}%</div><div class="lbl">Weighted Coverage</div></div>'
        "</div>"
        "<table><thead><tr><th>ID</th><th>Priority</th><th>Title</th><th>Design</th><th>API</th><th>Tests</th><th>Status</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></body></html>"
    )
    return {"summary": s, "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "build_trace_matrix":
        return build_trace_matrix(
            requirements=args.get("requirements", []),
            designs=args.get("designs"),
            apis=args.get("apis"),
            tests=args.get("tests"),
        )
    if name == "audit_trace_gaps":
        return audit_trace_gaps(
            requirements=args.get("requirements", []),
            designs=args.get("designs"),
            apis=args.get("apis"),
            tests=args.get("tests"),
        )
    if name == "render_matrix_markdown":
        return render_matrix_markdown(
            requirements=args.get("requirements", []),
            designs=args.get("designs"),
            apis=args.get("apis"),
            tests=args.get("tests"),
            title=args.get("title", "Requirement Traceability Matrix"),
        )
    if name == "render_matrix_html":
        return render_matrix_html(
            requirements=args.get("requirements", []),
            designs=args.get("designs"),
            apis=args.get("apis"),
            tests=args.get("tests"),
            title=args.get("title", "Requirement Traceability Matrix"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="PRD-to-Test Requirement Traceability Matrix CLI")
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
