"""Pure-stdlib WCAG 2.2 AA/AAA accessibility review and remediation toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-accessibility-skill"

_HEX_RE = re.compile(r"^#?([0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$")
_VALID_LEVELS = ("AA", "AAA")
_VALID_STATES = ("pass", "partial", "missing", "na")
_SEVERITY_RANK = {"blocker": 0, "serious": 1, "moderate": 2, "minor": 3}

_CRITERIA: tuple[dict[str, Any], ...] = (
    {"id": "KB-01", "domain": "keyboard", "level": "AA", "title": "All interactive controls are operable via keyboard alone."},
    {"id": "KB-02", "domain": "keyboard", "level": "AA", "title": "No keyboard focus trap exists inside modals or widgets."},
    {"id": "FV-01", "domain": "focus", "level": "AA", "title": "Visible focus indicator meets >= 3:1 contrast against background."},
    {"id": "FV-02", "domain": "focus", "level": "AA", "title": "Sticky headers or banners do not obscure focused elements."},
    {"id": "SR-01", "domain": "semantics", "level": "AA", "title": "Controls expose accurate accessible names, roles, and states."},
    {"id": "SR-02", "domain": "semantics", "level": "AA", "title": "Dynamic status updates announce cleanly via aria-live regions."},
    {"id": "SR-03", "domain": "semantics", "level": "AA", "title": "Non-text images carry descriptive alt text or empty alt if decorative."},
    {"id": "CC-01", "domain": "contrast", "level": "AA", "title": "Normal text achieves >= 4.5:1 contrast; large text >= 3.0:1."},
    {"id": "CC-02", "domain": "contrast", "level": "AAA", "title": "Enhanced text contrast meets >= 7.0:1 (4.5:1 large)."},
    {"id": "CC-03", "domain": "contrast", "level": "AA", "title": "Information is never conveyed solely through color."},
    {"id": "RM-01", "domain": "motion", "level": "AA", "title": "Animations respect prefers-reduced-motion user settings."},
    {"id": "RM-02", "domain": "motion", "level": "AAA", "title": "Non-essential motion can be paused, stopped, or hidden."},
    {"id": "RF-01", "domain": "reflow", "level": "AA", "title": "Content reflows at 320px width without two-dimensional scrolling."},
    {"id": "RF-02", "domain": "reflow", "level": "AA", "title": "Interactive pointer targets measure at least 24x24 CSS px."},
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_wcag_checklist",
        "description": "Generate a WCAG 2.2 AA or AAA review checklist across six domains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "level": {"type": "string", "enum": list(_VALID_LEVELS)},
            },
        },
    },
    {
        "name": "check_contrast_ratio",
        "description": "Compute sRGB relative luminance and WCAG AA/AAA contrast compliance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fg": {"type": "string"},
                "bg": {"type": "string"},
            },
            "required": ["fg", "bg"],
        },
    },
    {
        "name": "audit_wcag_compliance",
        "description": "Score pass/partial/missing/na evaluations across accessibility domains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "statuses": {"type": "array", "items": {"type": "object"}},
                "level": {"type": "string", "enum": list(_VALID_LEVELS)},
            },
            "required": ["statuses"],
        },
    },
    {
        "name": "build_remediation_plan",
        "description": "Prioritize accessibility defects into remediation waves by severity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "defects": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["defects"],
        },
    },
    {
        "name": "render_a11y_report",
        "description": "Render a clean Markdown WCAG accessibility review and remediation report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product": {"type": "string"},
                "level": {"type": "string", "enum": list(_VALID_LEVELS)},
                "statuses": {"type": "array", "items": {"type": "object"}},
                "defects": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["product", "statuses"],
        },
    },
]


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    match = _HEX_RE.match(str(color).strip())
    if not match:
        raise ValueError(f"Invalid hex color: {color}")
    h = match.group(1)
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def _chan(val: int) -> float:
        s = val / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def check_contrast_ratio(fg: str, bg: str) -> dict[str, Any]:
    """Compute WCAG 2.2 contrast ratio between foreground and background hex colors."""
    lum1 = _relative_luminance(_hex_to_rgb(fg))
    lum2 = _relative_luminance(_hex_to_rgb(bg))
    lighter = max(lum1, lum2)
    darker = min(lum1, lum2)
    ratio = round((lighter + 0.05) / (darker + 0.05), 2)
    return {
        "fg": fg,
        "bg": bg,
        "ratio": ratio,
        "aa_normal": ratio >= 4.5,
        "aa_large_or_ui": ratio >= 3.0,
        "aaa_normal": ratio >= 7.0,
        "aaa_large": ratio >= 4.5,
    }


def build_wcag_checklist(level: str = "AA") -> dict[str, Any]:
    """Build a WCAG 2.2 checklist for level AA or AAA."""
    lvl = level.strip().upper()
    if lvl not in _VALID_LEVELS:
        raise ValueError("level must be 'AA' or 'AAA'")
    items = [dict(c) for c in _CRITERIA if lvl == "AAA" or c["level"] == "AA"]
    domains: dict[str, int] = {}
    for it in items:
        domains[it["domain"]] = domains.get(it["domain"], 0) + 1
    return {"level": lvl, "total_items": len(items), "domain_counts": domains, "items": items}


def audit_wcag_compliance(statuses: list[dict[str, Any]], level: str = "AA") -> dict[str, Any]:
    """Score pass/partial/missing/na evaluations across accessibility domains."""
    if not isinstance(statuses, list):
        raise ValueError("statuses must be a list")
    chk = build_wcag_checklist(level=level)
    smap: dict[str, str] = {}
    for entry in statuses:
        if not isinstance(entry, dict):
            continue
        cid = str(entry.get("id", "")).strip().upper()
        st = str(entry.get("status", "missing")).strip().lower()
        if st not in _VALID_STATES:
            raise ValueError(f"Invalid status '{st}' for {cid}")
        if cid:
            smap[cid] = st

    dom_pts: dict[str, list[float]] = {}
    gaps: list[str] = []
    for item in chk["items"]:
        st = smap.get(item["id"], "missing")
        if st == "na":
            continue
        pts = 1.0 if st == "pass" else (0.5 if st == "partial" else 0.0)
        dom_pts.setdefault(item["domain"], []).append(pts)
        if st != "pass":
            gaps.append(item["id"])

    domain_scores: dict[str, float] = {}
    all_pts: list[float] = []
    for dom, vals in dom_pts.items():
        domain_scores[dom] = round((sum(vals) / len(vals)) * 100.0, 1)
        all_pts.extend(vals)
    overall = round((sum(all_pts) / len(all_pts)) * 100.0) if all_pts else 0
    grade = "A" if overall >= 90 else ("B" if overall >= 75 else ("C" if overall >= 60 else "D"))
    return {
        "level": chk["level"],
        "overall_score": overall,
        "grade": grade,
        "compliant": overall == 100,
        "domain_scores": domain_scores,
        "gaps": gaps,
    }


def build_remediation_plan(defects: list[dict[str, Any]]) -> dict[str, Any]:
    """Prioritize accessibility defects into remediation waves."""
    if not isinstance(defects, list):
        raise ValueError("defects must be a list")
    ordered: list[dict[str, Any]] = []
    for raw in defects:
        if not isinstance(raw, dict):
            continue
        sev = str(raw.get("severity", "moderate")).strip().lower()
        if sev not in _SEVERITY_RANK:
            sev = "moderate"
        wave = "wave_1_now" if sev in ("blocker", "serious") else ("wave_2_next" if sev == "moderate" else "wave_3_backlog")
        ordered.append({
            "criterion": str(raw.get("criterion", "WCAG")).strip(),
            "title": str(raw.get("title", "Accessibility defect")).strip(),
            "severity": sev,
            "owner": str(raw.get("owner", "unassigned")).strip() or "unassigned",
            "wave": wave,
        })
    ordered.sort(key=lambda d: (_SEVERITY_RANK[d["severity"]], d["criterion"], d["title"]))
    blocker_count = sum(1 for d in ordered if d["severity"] == "blocker")
    return {"total_defects": len(ordered), "blocker_count": blocker_count, "plan": ordered}


def render_a11y_report(
    product: str,
    statuses: list[dict[str, Any]],
    level: str = "AA",
    defects: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a clean Markdown WCAG accessibility review report."""
    if not product.strip():
        raise ValueError("product must be non-empty")
    comp = audit_wcag_compliance(statuses, level=level)
    rem = build_remediation_plan(defects or [])
    lines = [
        f"# WCAG 2.2 ({comp['level']}) Accessibility Report: {product.strip()}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Overall Score | **{comp['overall_score']}/100 (Grade {comp['grade']})** |",
        f"| Compliant | {'yes' if comp['compliant'] else 'no'} |",
        f"| Open Defects | {rem['total_defects']} ({rem['blocker_count']} blocker) |",
        "",
        "## Domain Scores",
        "| Domain | Score |",
        "| --- | --- |",
    ]
    for dom, sc in comp["domain_scores"].items():
        lines.append(f"| `{dom}` | {sc}% |")

    if rem["plan"]:
        lines.extend(["", "## Remediation Plan", "| Wave | Severity | Criterion | Owner | Defect |", "| --- | --- | --- | --- | --- |"])
        for d in rem["plan"]:
            lines.append(f"| `{d['wave']}` | `{d['severity']}` | `{d['criterion']}` | {d['owner']} | {d['title']} |")

    return {"markdown": "\n".join(lines) + "\n", "compliance": comp, "remediation": rem}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_wcag_checklist":
            result = build_wcag_checklist(str(payload.get("level", "AA")))
        elif name == "check_contrast_ratio":
            result = check_contrast_ratio(payload["fg"], payload["bg"])
        elif name == "audit_wcag_compliance":
            result = audit_wcag_compliance(payload["statuses"], str(payload.get("level", "AA")))
        elif name == "build_remediation_plan":
            result = build_remediation_plan(payload["defects"])
        elif name == "render_a11y_report":
            result = render_a11y_report(payload["product"], payload["statuses"], str(payload.get("level", "AA")), payload.get("defects"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="WCAG 2.2 AA/AAA accessibility review skill")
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
