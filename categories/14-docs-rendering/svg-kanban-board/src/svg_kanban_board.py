"""Pure-Python SVG sprint Kanban board renderer and WIP auditor."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-kanban-board"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#f8fafc",
        "surface": "#ffffff",
        "col_bg": "#f1f5f9",
        "col_over": "#fee2e2",
        "border": "#cbd5e1",
        "border_over": "#dc2626",
        "card_bg": "#ffffff",
        "card_blocked": "#fef2f2",
        "text": "#0f172a",
        "muted": "#475569",
        "accent": "#2563eb",
        "danger": "#b91c1c",
        "warn": "#b45309",
        "ok": "#15803d",
        "chip_bg": "#e2e8f0",
    },
    "dark": {
        "bg": "#0f172a",
        "surface": "#1e293b",
        "col_bg": "#1e293b",
        "col_over": "#3b171b",
        "border": "#334155",
        "border_over": "#f87171",
        "card_bg": "#0f172a",
        "card_blocked": "#451a1d",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "accent": "#60a5fa",
        "danger": "#fca5a5",
        "warn": "#fcd34d",
        "ok": "#86efac",
        "chip_bg": "#334155",
    },
}

_PRIORITY_COLORS: dict[str, str] = {
    "critical": "#dc2626",
    "high": "#ea580c",
    "medium": "#2563eb",
    "low": "#64748b",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_kanban_board",
        "description": "Validate Kanban board JSON for duplicate IDs, WIP overflows, unknown columns, and blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {"board": {"type": "object"}},
            "required": ["board"],
        },
    },
    {
        "name": "render_kanban_svg",
        "description": "Render a zero-CDN self-contained SVG sprint Kanban board with WIP and blocker highlights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "board": {"type": "object"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "group_by_lane": {"type": "boolean"},
            },
            "required": ["board"],
        },
    },
    {
        "name": "render_kanban_markdown",
        "description": "Render a Markdown summary board with per-column cards, WIP flags, and blocked items.",
        "inputSchema": {
            "type": "object",
            "properties": {"board": {"type": "object"}},
            "required": ["board"],
        },
    },
    {
        "name": "compute_board_metrics",
        "description": "Compute column counts, WIP utilization, story points, and blocker KPIs for a sprint board.",
        "inputSchema": {
            "type": "object",
            "properties": {"board": {"type": "object"}},
            "required": ["board"],
        },
    },
]


def _normalize_board(board: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(board, dict):
        raise ValueError("board must be a dict")
    raw_cols = board.get("columns")
    if not isinstance(raw_cols, list) or not raw_cols:
        raise ValueError("board.columns must be a non-empty list")
    columns: list[dict[str, Any]] = []
    seen_cols: set[str] = set()
    for idx, col in enumerate(raw_cols):
        if not isinstance(col, dict):
            raise ValueError(f"column at index {idx} must be a dict")
        cid = str(col.get("id") or "").strip()
        if not cid:
            raise ValueError(f"column at index {idx} missing id")
        if cid in seen_cols:
            raise ValueError(f"duplicate column id: {cid}")
        seen_cols.add(cid)
        wip_raw = col.get("wip_limit")
        wip_limit: int | None = None
        if wip_raw is not None:
            wip_limit = int(wip_raw)
            if wip_limit < 0:
                raise ValueError(f"wip_limit must be >= 0 for column {cid}")
        columns.append(
            {
                "id": cid,
                "title": str(col.get("title") or cid).strip(),
                "wip_limit": wip_limit,
                "done": bool(col.get("done", False)),
            }
        )
    raw_cards = board.get("cards") or []
    if not isinstance(raw_cards, list):
        raise ValueError("board.cards must be a list")
    cards: list[dict[str, Any]] = []
    for idx, card in enumerate(raw_cards):
        if not isinstance(card, dict):
            raise ValueError(f"card at index {idx} must be a dict")
        cards.append(
            {
                "id": str(card.get("id") or f"CARD-{idx + 1}").strip(),
                "title": str(card.get("title") or "Untitled").strip(),
                "column": str(card.get("column") or "").strip(),
                "assignee": str(card.get("assignee") or "unassigned").strip(),
                "points": float(card.get("points") or 0),
                "priority": str(card.get("priority") or "medium").strip().lower(),
                "lane": str(card.get("lane") or "Default").strip(),
                "blocked": bool(card.get("blocked", False)),
                "blocked_reason": str(card.get("blocked_reason") or "").strip(),
                "tags": [str(t).strip() for t in (card.get("tags") or []) if str(t).strip()],
            }
        )
    milestones = board.get("milestones") or []
    return {
        "title": str(board.get("title") or "Sprint Board").strip(),
        "sprint": str(board.get("sprint") or "").strip(),
        "columns": columns,
        "cards": cards,
        "milestones": milestones if isinstance(milestones, list) else [],
    }


def _truncate(text: str, limit: int = 34) -> str:
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _wrap_text(text: str, width: int = 28, max_lines: int = 2) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        if len(cur) + 1 + len(word) <= width:
            cur = f"{cur} {word}"
        else:
            lines.append(cur)
            cur = word
            if len(lines) == max_lines - 1:
                break
    consumed = len(" ".join(lines).split()) if lines else 0
    rest = " ".join(words[consumed:]) if consumed < len(words) else cur
    lines.append(_truncate(rest, width))
    return lines[:max_lines]


def validate_kanban_board(board: dict[str, Any]) -> dict[str, Any]:
    """Audit Kanban board integrity, WIP overflows, and blocked items."""
    norm = _normalize_board(board)
    col_map = {c["id"]: c for c in norm["columns"]}
    issues: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    col_counts: Counter[str] = Counter()
    blocked_ids: list[str] = []

    for card in norm["cards"]:
        cid = card["id"]
        if cid in seen_ids:
            issues.append({"severity": "error", "code": "duplicate_card_id", "message": f"Duplicate card id: {cid}"})
        seen_ids.add(cid)
        if card["column"] not in col_map:
            issues.append(
                {
                    "severity": "error",
                    "code": "unknown_column",
                    "message": f"Card {cid} targets unknown column: {card['column']}",
                }
            )
        else:
            col_counts[card["column"]] += 1
        if card["points"] < 0:
            issues.append({"severity": "error", "code": "negative_points", "message": f"Card {cid} has negative points"})
        if card["blocked"]:
            blocked_ids.append(cid)
            reason = card["blocked_reason"] or "no reason specified"
            issues.append({"severity": "warning", "code": "blocked_card", "message": f"Card {cid} blocked: {reason}"})

    overflow_cols: list[str] = []
    for col in norm["columns"]:
        limit = col["wip_limit"]
        count = col_counts[col["id"]]
        if limit is not None and count > limit:
            overflow_cols.append(col["id"])
            issues.append(
                {
                    "severity": "warning",
                    "code": "wip_overflow",
                    "message": f"Column {col['id']} has {count} cards (WIP limit {limit})",
                }
            )

    errors = [i for i in issues if i["severity"] == "error"]
    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(issues) - len(errors),
        "overflow_columns": overflow_cols,
        "blocked_cards": blocked_ids,
        "issues": issues,
    }


def compute_board_metrics(board: dict[str, Any]) -> dict[str, Any]:
    """Compute column utilization, point velocity, and lane distribution."""
    norm = _normalize_board(board)
    col_cards: dict[str, list[dict[str, Any]]] = defaultdict(list)
    lane_counts: Counter[str] = Counter()
    assignee_points: dict[str, float] = defaultdict(float)

    for card in norm["cards"]:
        col_cards[card["column"]].append(card)
        lane_counts[card["lane"]] += 1
        assignee_points[card["assignee"]] += card["points"]

    total_cards = len(norm["cards"])
    total_points = sum(c["points"] for c in norm["cards"])
    done_points = 0.0
    blocked_count = sum(1 for c in norm["cards"] if c["blocked"])
    columns_summary: list[dict[str, Any]] = []

    for col in norm["columns"]:
        items = col_cards[col["id"]]
        pts = sum(i["points"] for i in items)
        if col["done"]:
            done_points += pts
        limit = col["wip_limit"]
        util = round(len(items) / limit, 2) if (limit is not None and limit > 0) else None
        columns_summary.append(
            {
                "id": col["id"],
                "title": col["title"],
                "card_count": len(items),
                "points": round(pts, 2),
                "wip_limit": limit,
                "wip_utilization": util,
                "overflow": limit is not None and len(items) > limit,
                "blocked_count": sum(1 for i in items if i["blocked"]),
            }
        )

    return {
        "title": norm["title"],
        "sprint": norm["sprint"],
        "total_cards": total_cards,
        "total_points": round(total_points, 2),
        "done_points": round(done_points, 2),
        "completion_ratio": round(done_points / total_points, 4) if total_points > 0 else 0.0,
        "blocked_count": blocked_count,
        "by_lane": dict(lane_counts),
        "points_by_assignee": {k: round(v, 2) for k, v in sorted(assignee_points.items())},
        "columns": columns_summary,
    }


def render_kanban_svg(
    board: dict[str, Any],
    theme: str = "light",
    group_by_lane: bool = False,
) -> dict[str, Any]:
    """Render a self-contained pure-SVG sprint Kanban board."""
    norm = _normalize_board(board)
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    pal = _THEMES[theme]
    cols = norm["columns"]
    cards_by_col: dict[str, list[dict[str, Any]]] = defaultdict(list)
    lanes_ordered: list[str] = []
    for card in norm["cards"]:
        cards_by_col[card["column"]].append(card)
        if card["lane"] not in lanes_ordered:
            lanes_ordered.append(card["lane"])
    if not lanes_ordered:
        lanes_ordered = ["Default"]

    col_w = 248
    gap = 16
    pad = 24
    header_h = 74
    col_head_h = 46
    card_h = 92
    card_gap = 10
    lane_head_h = 26 if group_by_lane else 0

    col_heights: list[int] = []
    for col in cols:
        items = cards_by_col[col["id"]]
        if group_by_lane:
            h = col_head_h + 12
            for lane in lanes_ordered:
                lane_items = [c for c in items if c["lane"] == lane]
                if lane_items:
                    h += lane_head_h + len(lane_items) * (card_h + card_gap)
            col_heights.append(max(180, h))
        else:
            col_heights.append(max(180, col_head_h + 16 + len(items) * (card_h + card_gap)))

    width = pad * 2 + len(cols) * col_w + (len(cols) - 1) * gap
    height = header_h + max(col_heights) + pad
    esc = html.escape

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(norm["title"])}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
        f'<text x="{pad}" y="34" font-family="system-ui, sans-serif" font-size="20" '
        f'font-weight="700" fill="{pal["text"]}">{esc(norm["title"])}</text>',
    ]
    subtitle = f"{norm['sprint']} · " if norm["sprint"] else ""
    total_pts = sum(c["points"] for c in norm["cards"])
    blocked_n = sum(1 for c in norm["cards"] if c["blocked"])
    subtitle += f"{len(norm['cards'])} cards · {total_pts:g} pts · {blocked_n} blocked"
    parts.append(
        f'<text x="{pad}" y="56" font-family="system-ui, sans-serif" font-size="12" '
        f'fill="{pal["muted"]}">{esc(subtitle)}</text>'
    )

    overflow_cols: list[str] = []
    for c_idx, col in enumerate(cols):
        cx = pad + c_idx * (col_w + gap)
        cy = header_h
        ch = max(col_heights)
        items = cards_by_col[col["id"]]
        limit = col["wip_limit"]
        over = limit is not None and len(items) > limit
        if over:
            overflow_cols.append(col["id"])
        col_fill = pal["col_over"] if over else pal["col_bg"]
        col_stroke = pal["border_over"] if over else pal["border"]
        wip_txt = f"{len(items)}/{limit}" if limit is not None else f"{len(items)}"
        wip_color = pal["danger"] if over else pal["muted"]

        parts.append(
            f'<rect x="{cx}" y="{cy}" width="{col_w}" height="{ch}" rx="8" '
            f'fill="{col_fill}" stroke="{col_stroke}" stroke-width="{2 if over else 1}"/>'
        )
        parts.append(
            f'<text x="{cx + 12}" y="{cy + 26}" font-family="system-ui, sans-serif" '
            f'font-size="14" font-weight="600" fill="{pal["text"]}">{esc(_truncate(col["title"], 22))}</text>'
        )
        parts.append(
            f'<text x="{cx + col_w - 12}" y="{cy + 26}" text-anchor="end" '
            f'font-family="system-ui, sans-serif" font-size="12" font-weight="600" '
            f'fill="{wip_color}">WIP {esc(wip_txt)}</text>'
        )

        cur_y = cy + col_head_h
        groups = (
            [(ln, [i for i in items if i["lane"] == ln]) for ln in lanes_ordered]
            if group_by_lane
            else [("", items)]
        )
        for lane_name, lane_cards in groups:
            if not lane_cards:
                continue
            if group_by_lane:
                parts.append(
                    f'<text x="{cx + 12}" y="{cur_y + 16}" font-family="system-ui, sans-serif" '
                    f'font-size="11" font-weight="600" fill="{pal["accent"]}">'
                    f'{esc(_truncate(lane_name, 26))}</text>'
                )
                cur_y += lane_head_h
            for card in lane_cards:
                card_x = cx + 10
                card_w = col_w - 20
                fill = pal["card_blocked"] if card["blocked"] else pal["card_bg"]
                stroke = pal["border_over"] if card["blocked"] else pal["border"]
                pcolor = _PRIORITY_COLORS.get(card["priority"], pal["accent"])
                parts.append(
                    f'<rect x="{card_x}" y="{cur_y}" width="{card_w}" height="{card_h}" rx="6" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
                )
                parts.append(
                    f'<rect x="{card_x}" y="{cur_y}" width="4" height="{card_h}" rx="2" fill="{pcolor}"/>'
                )
                badge = "BLOCKED" if card["blocked"] else f"{card['points']:g}pt"
                badge_col = pal["danger"] if card["blocked"] else pal["muted"]
                parts.append(
                    f'<text x="{card_x + 12}" y="{cur_y + 18}" font-family="monospace" font-size="11" '
                    f'fill="{pal["muted"]}">{esc(card["id"])}</text>'
                )
                parts.append(
                    f'<text x="{card_x + card_w - 10}" y="{cur_y + 18}" text-anchor="end" '
                    f'font-family="system-ui, sans-serif" font-size="10" font-weight="700" '
                    f'fill="{badge_col}">{esc(badge)}</text>'
                )
                for l_idx, line in enumerate(_wrap_text(card["title"], width=27, max_lines=2)):
                    parts.append(
                        f'<text x="{card_x + 12}" y="{cur_y + 38 + l_idx * 16}" '
                        f'font-family="system-ui, sans-serif" font-size="12" font-weight="500" '
                        f'fill="{pal["text"]}">{esc(line)}</text>'
                    )
                meta = f"@{card['assignee']}"
                if card["tags"]:
                    meta += f" · #{card['tags'][0]}"
                parts.append(
                    f'<text x="{card_x + 12}" y="{cur_y + card_h - 10}" '
                    f'font-family="system-ui, sans-serif" font-size="10" '
                    f'fill="{pal["muted"]}">{esc(_truncate(meta, 30))}</text>'
                )
                cur_y += card_h + card_gap

    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "width": width,
        "height": height,
        "theme": theme,
        "overflow_columns": overflow_cols,
        "card_count": len(norm["cards"]),
        "svg": svg,
    }


def render_kanban_markdown(board: dict[str, Any]) -> dict[str, Any]:
    """Generate a Markdown summary report for the sprint Kanban board."""
    norm = _normalize_board(board)
    metrics = compute_board_metrics(board)
    col_cards: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for card in norm["cards"]:
        col_cards[card["column"]].append(card)

    lines: list[str] = [f"# {norm['title']}", ""]
    if norm["sprint"]:
        lines.append(f"**Sprint:** {norm['sprint']} | **Cards:** {metrics['total_cards']} | **Points:** {metrics['total_points']:g} | **Blocked:** {metrics['blocked_count']}")
    else:
        lines.append(f"**Cards:** {metrics['total_cards']} | **Points:** {metrics['total_points']:g} | **Blocked:** {metrics['blocked_count']}")
    lines.extend(["", "| Column | Cards | WIP | Points | Blocked |", "| --- | ---: | ---: | ---: | ---: |"])
    for cs in metrics["columns"]:
        wip = str(cs["wip_limit"]) if cs["wip_limit"] is not None else "-"
        flag = " (!)" if cs["overflow"] else ""
        lines.append(f"| {cs['title']}{flag} | {cs['card_count']} | {wip} | {cs['points']:g} | {cs['blocked_count']} |")

    for col in norm["columns"]:
        lines.extend(["", f"## {col['title']}", ""])
        items = col_cards[col["id"]]
        if not items:
            lines.append("_No cards_")
            continue
        for card in items:
            blk = f" **[BLOCKED: {card['blocked_reason'] or 'pending'}]**" if card["blocked"] else ""
            lines.append(f"- `{card['id']}` {card['title']} (@{card['assignee']}, {card['points']:g}pt){blk}")

    return {"markdown": "\n".join(lines), "total_cards": metrics["total_cards"]}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls."""
    args = arguments or {}
    if name == "validate_kanban_board":
        return validate_kanban_board(args.get("board"))
    if name == "render_kanban_svg":
        return render_kanban_svg(
            args.get("board"),
            theme=str(args.get("theme", "light")),
            group_by_lane=bool(args.get("group_by_lane", False)),
        )
    if name == "render_kanban_markdown":
        return render_kanban_markdown(args.get("board"))
    if name == "compute_board_metrics":
        return compute_board_metrics(args.get("board"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sprint Kanban SVG renderer CLI")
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
