"""Pure-stdlib async team standup parser, blocker aging tracker, and Markdown rollup builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-standup-rollup-gen"

_SECTION_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:\*\*)?(yesterday|done|last|today|next|plan|blockers?|blocked|issues?|昨日|昨天|已完成|今日|今天|计划|阻塞|卡点|问题)(?:\*\*)?\s*[:：]\s*(.*)$",
    re.IGNORECASE,
)
_DEP_MENTION_RE = re.compile(r"@([A-Za-z][A-Za-z0-9_\-]{1,24})")
_DEP_CUE_RE = re.compile(r"\b(?:waiting on|blocked by|depends on|dependency on|need review from|pending from)\s+([^.,;!\n]{2,48})", re.IGNORECASE)
_DEP_ZH_RE = re.compile(r"(?:等待|依赖|需要)\s*(@?[A-Za-z0-9_\-\u4e00-\u9fff]{2,16})(?:\s*(?:确认|审批|提供|回复|支持|配合))?")
_NO_BLOCKER_RE = re.compile(r"^\s*(?:none|n/a|na|no blockers?|nothing|-+|无|暂无|没有)\s*[.!。]*$", re.IGNORECASE)
_STOP_EN = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "by", "with", "at", "still"}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_standup_updates",
        "description": "Extract yesterday, today, and blocker items per contributor from async standup updates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["updates"],
        },
    },
    {
        "name": "age_carried_blockers",
        "description": "Track consecutive carry-over days for blockers across sequential daily standup snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {"type": "array", "items": {"type": "object"}},
                "stale_days": {"type": "integer"},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["snapshots"],
        },
    },
    {
        "name": "detect_cross_team_deps",
        "description": "Detect cross-team dependency mentions (@team, waiting on, blocked by) in standup updates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["updates"],
        },
    },
    {
        "name": "check_missing_updates",
        "description": "Identify expected roster members who have not submitted a standup update.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_roster": {"type": "array", "items": {"type": "string"}},
                "submitted_authors": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["expected_roster", "submitted_authors"],
        },
    },
    {
        "name": "render_standup_rollup",
        "description": "Render parsed standup rollup with blockers, dependencies, and missing members as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parsed": {"type": "object"},
                "title": {"type": "string"},
                "expected_roster": {"type": "array", "items": {"type": "string"}},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
            },
            "required": ["parsed"],
        },
    },
]


def _canon_section(header: str) -> str:
    low = header.lower()
    if low in ("yesterday", "done", "last", "昨日", "昨天", "已完成"):
        return "yesterday"
    if low in ("today", "next", "plan", "今日", "今天", "计划"):
        return "today"
    return "blockers"


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.add(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.add(run)
        else:
            for i in range(len(run) - 1):
                out.add(run[i : i + 2])
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def parse_standup_updates(updates: list[dict[str, Any]]) -> dict[str, Any]:
    """Parse contributor standup updates into yesterday, today, and blockers lists."""
    if not isinstance(updates, list) or not updates:
        raise ValueError("updates must be a non-empty list of objects")

    contributors: list[dict[str, Any]] = []
    all_blockers: list[dict[str, str]] = []

    for idx, upd in enumerate(updates, start=1):
        if not isinstance(upd, dict):
            continue
        author = str(upd.get("author") or upd.get("speaker") or f"member_{idx}").strip()
        content = str(upd.get("content", "")).strip()
        if not content:
            continue
        sections: dict[str, list[str]] = {"yesterday": [], "today": [], "blockers": []}
        current: str | None = None
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            ms = _SECTION_RE.match(line)
            if ms:
                current = _canon_section(ms.group(1))
                rest = ms.group(2).strip()
                if rest and not (current == "blockers" and _NO_BLOCKER_RE.match(rest)):
                    sections[current].append(rest)
            else:
                cleaned = re.sub(r"^[-*•]\s+", "", line)
                if current is not None:
                    if not (current == "blockers" and _NO_BLOCKER_RE.match(cleaned)):
                        sections[current].append(cleaned)
                else:
                    sections["today"].append(cleaned)

        for b in sections["blockers"]:
            all_blockers.append({"author": author, "text": b})
        contributors.append({"author": author, **sections})

    return {
        "contributor_count": len(contributors),
        "submitted_authors": [c["author"] for c in contributors],
        "blocker_count": len(all_blockers),
        "summary": {
            "yesterday_items": sum(len(c["yesterday"]) for c in contributors),
            "today_items": sum(len(c["today"]) for c in contributors),
            "blockers": len(all_blockers),
        },
        "contributors": contributors,
        "blockers": all_blockers,
    }


def age_carried_blockers(
    snapshots: list[dict[str, Any]],
    stale_days: int = 2,
    similarity_threshold: float = 0.6,
) -> dict[str, Any]:
    """Age carried-over blockers across sequential daily snapshots."""
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError("snapshots must be a non-empty list of objects")
    if stale_days < 2:
        raise ValueError("stale_days must be >= 2")

    active: list[dict[str, Any]] = []
    for snap in snapshots:
        date_label = str(snap.get("date", ""))
        blockers = snap.get("blockers", [])
        if not isinstance(blockers, list):
            continue
        parsed_b = [
            b if isinstance(b, dict) else {"author": "Unknown", "text": str(b)}
            for b in blockers
            if (isinstance(b, dict) and str(b.get("text", "")).strip()) or (isinstance(b, str) and b.strip())
        ]
        new_active: list[dict[str, Any]] = []
        used_prev: set[int] = set()
        for item in parsed_b:
            tset = _tokens(str(item["text"]))
            best_idx = -1
            best_sim = 0.0
            for idx, prev in enumerate(active):
                if idx in used_prev:
                    continue
                sim = _jaccard(tset, prev["_tokens"])
                if sim >= similarity_threshold and sim > best_sim:
                    best_sim = sim
                    best_idx = idx
            if best_idx == -1:
                new_active.append({
                    "author": str(item.get("author", "Unknown")),
                    "text": str(item["text"]),
                    "age_days": 1,
                    "first_seen": date_label,
                    "_tokens": tset,
                })
            else:
                used_prev.add(best_idx)
                prev = active[best_idx]
                new_active.append({
                    "author": str(item.get("author", prev["author"])),
                    "text": str(item["text"]),
                    "age_days": prev["age_days"] + 1,
                    "first_seen": prev["first_seen"],
                    "_tokens": tset | prev["_tokens"],
                })
        active = new_active

    cleaned = [{k: v for k, v in a.items() if k != "_tokens"} for a in active]
    cleaned.sort(key=lambda x: (-x["age_days"], x["author"]))
    stale = [b for b in cleaned if b["age_days"] >= stale_days]
    return {
        "snapshot_count": len(snapshots),
        "active_blocker_count": len(cleaned),
        "stale_blocker_count": len(stale),
        "blockers": cleaned,
        "stale_blockers": stale,
    }


def detect_cross_team_deps(updates: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract cross-team dependency mentions from standup messages."""
    if not isinstance(updates, list) or not updates:
        raise ValueError("updates must be a non-empty list of objects")
    deps: list[dict[str, str]] = []
    targets: set[str] = set()

    for idx, upd in enumerate(updates, start=1):
        if not isinstance(upd, dict):
            continue
        author = str(upd.get("author") or f"member_{idx}").strip()
        content = str(upd.get("content", ""))
        for line in content.splitlines():
            line_s = line.strip()
            if not line_s:
                continue
            for m in _DEP_MENTION_RE.finditer(line_s):
                tgt = m.group(1).strip()
                targets.add(tgt)
                deps.append({"author": author, "target": f"@{tgt}", "kind": "mention", "excerpt": line_s[:120]})
            for m in _DEP_CUE_RE.finditer(line_s):
                tgt = m.group(1).strip()
                deps.append({"author": author, "target": tgt, "kind": "dependency_cue", "excerpt": line_s[:120]})
            for m in _DEP_ZH_RE.finditer(line_s):
                tgt = m.group(1).strip()
                if not tgt.startswith("@"):
                    deps.append({"author": author, "target": tgt, "kind": "zh_dependency", "excerpt": line_s[:120]})

    return {
        "dependency_count": len(deps),
        "mentioned_teams": sorted(targets),
        "dependencies": deps,
    }


def check_missing_updates(
    expected_roster: list[str],
    submitted_authors: list[str],
) -> dict[str, Any]:
    """Identify expected team members missing from submitted standup authors."""
    if not isinstance(expected_roster, list) or not isinstance(submitted_authors, list):
        raise ValueError("expected_roster and submitted_authors must be lists of strings")
    submitted_norm = {str(a).strip().lower() for a in submitted_authors if str(a).strip()}
    missing = [str(m).strip() for m in expected_roster if str(m).strip() and str(m).strip().lower() not in submitted_norm]
    total = len([m for m in expected_roster if str(m).strip()])
    rate = round(((total - len(missing)) / total) * 100.0, 1) if total > 0 else 100.0
    return {
        "expected_count": total,
        "submitted_count": total - len(missing),
        "missing_count": len(missing),
        "participation_pct": rate,
        "missing_members": missing,
    }


def render_standup_rollup(
    parsed: dict[str, Any],
    title: str = "Daily Standup Rollup",
    expected_roster: list[str] | None = None,
    fmt: str = "markdown",
) -> dict[str, Any]:
    """Render standup rollup digest as Markdown or JSON."""
    if not isinstance(parsed, dict):
        raise ValueError("parsed must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    missing_info = (
        check_missing_updates(expected_roster, parsed.get("submitted_authors", []))
        if expected_roster is not None
        else None
    )
    if fmt == "json":
        obj = {"title": title, **parsed, "participation": missing_info}
        return {"format": "json", "rendered": json.dumps(obj, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Contributors**: {parsed.get('contributor_count', 0)} | **Blockers**: {parsed.get('blocker_count', 0)}",
    ]
    if missing_info is not None:
        miss = ", ".join(missing_info["missing_members"]) or "none"
        lines.append(f"- **Participation**: {missing_info['participation_pct']}% | **Missing**: {miss}")

    lines.append("")
    lines.append("## Active Blockers")
    blockers = parsed.get("blockers", [])
    if not blockers:
        lines.append("- _No blockers reported._")
    else:
        for b in blockers:
            lines.append(f"- **{b['author']}**: {b['text']}")

    for c in parsed.get("contributors", []):
        lines.append("")
        lines.append(f"### {c['author']}")
        for label, key in (("Yesterday", "yesterday"), ("Today", "today"), ("Blockers", "blockers")):
            items = c.get(key, [])
            if items:
                lines.append(f"- **{label}**: {'; '.join(items)}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "parse_standup_updates":
            result = parse_standup_updates(payload["updates"])
        elif name == "age_carried_blockers":
            result = age_carried_blockers(
                payload["snapshots"],
                int(payload.get("stale_days", 2)),
                float(payload.get("similarity_threshold", 0.6)),
            )
        elif name == "detect_cross_team_deps":
            result = detect_cross_team_deps(payload["updates"])
        elif name == "check_missing_updates":
            result = check_missing_updates(payload["expected_roster"], payload["submitted_authors"])
        elif name == "render_standup_rollup":
            result = render_standup_rollup(
                payload["parsed"],
                str(payload.get("title", "Daily Standup Rollup")),
                payload.get("expected_roster"),
                str(payload.get("fmt", "markdown")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Async team standup rollup generator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
