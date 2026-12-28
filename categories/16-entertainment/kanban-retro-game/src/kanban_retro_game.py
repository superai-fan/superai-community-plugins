"""Pure-Python agile sprint retrospective facilitator, icebreaker dealer, dot-voter, and action-card exporter."""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-kanban-retro-game"

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "were", "been",
    "into", "more", "less", "very", "just", "than", "then", "when", "what", "will",
    "need", "needs", "should", "could", "would", "about", "our", "are", "was", "not",
    "but", "can", "all", "too", "out", "use", "get", "had", "has", "also",
}

RETRO_FORMATS: dict[str, dict[str, Any]] = {
    "start_stop_continue": {
        "name_zh": "开始 / 停止 / 继续",
        "columns": [
            {"id": "start", "title_en": "Start", "title_zh": "开始", "prompt": "What new habit should we try next sprint?"},
            {"id": "stop", "title_en": "Stop", "title_zh": "停止", "prompt": "What drains energy or slows delivery?"},
            {"id": "continue", "title_en": "Continue", "title_zh": "继续", "prompt": "What worked great and deserves protection?"},
        ],
    },
    "sailboat": {
        "name_zh": "帆船复盘",
        "columns": [
            {"id": "wind", "title_en": "Wind (Helps)", "title_zh": "顺风动力", "prompt": "What propelled the team forward?"},
            {"id": "anchor", "title_en": "Anchor (Slows)", "title_zh": "船锚阻力", "prompt": "What held us back?"},
            {"id": "rocks", "title_en": "Rocks (Risks)", "title_zh": "前方暗礁", "prompt": "What upcoming risks should we watch?"},
            {"id": "island", "title_en": "Island (Goal)", "title_zh": "目标岛屿", "prompt": "What milestone matters most next?"},
        ],
    },
    "four_ls": {
        "name_zh": "4L 复盘",
        "columns": [
            {"id": "liked", "title_en": "Liked", "title_zh": "喜欢", "prompt": "Highlights from the iteration."},
            {"id": "learned", "title_en": "Learned", "title_zh": "学到", "prompt": "Surprises and lessons captured."},
            {"id": "lacked", "title_en": "Lacked", "title_zh": "欠缺", "prompt": "Tools, clarity, or support we missed."},
            {"id": "longed_for", "title_en": "Longed For", "title_zh": "期待", "prompt": "Wishes for a smoother next cycle."},
        ],
    },
    "mad_sad_glad": {
        "name_zh": "喜怒哀复盘",
        "columns": [
            {"id": "mad", "title_en": "Mad", "title_zh": "抓狂", "prompt": "Frictions that blocked momentum."},
            {"id": "sad", "title_en": "Sad", "title_zh": "遗憾", "prompt": "Missed opportunities or disappointments."},
            {"id": "glad", "title_en": "Glad", "title_zh": "开心", "prompt": "Wins, kudos, and bright spots."},
        ],
    },
}

ICEBREAKERS: tuple[dict[str, str], ...] = (
    {"en": "If this sprint were a weather forecast, what would it be?", "zh": "如果本轮迭代是天气预报，它是什么天气？"},
    {"en": "Which small tool or shortcut saved you the most time this week?", "zh": "本周哪个小工具或技巧最帮你省时间？"},
    {"en": "Share one surprising win from outside your main task.", "zh": "分享一个主线任务之外的小惊喜。"},
    {"en": "Two truths and a playful lie about your favorite snack or hobby.", "zh": "关于你的爱好或零食：说两句真话和一句无害的假话。"},
    {"en": "What fictional character would survive our backlog best?", "zh": "哪个虚构角色最擅长清理我们的待办池？"},
    {"en": "One word to describe your energy level today (plus why).", "zh": "用一个词形容你今天的能量状态并简述原因。"},
    {"en": "What soundtrack song fits the final day of this sprint?", "zh": "哪首歌最适合作为本轮冲刺最后一天的配乐？"},
    {"en": "Describe a recent bug or hurdle as a movie title.", "zh": "用一部电影名形容你最近遇到的棘手问题。"},
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "deal_retro_session",
        "description": "Deal a structured sprint retrospective board format and seeded bilingual icebreaker prompts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": list(RETRO_FORMATS.keys()), "description": "Retro format."},
                "icebreaker_count": {"type": "integer", "description": "Number of icebreakers to deal (1..5, default 2)."},
                "participants": {"type": "array", "items": {"type": "string"}, "description": "Optional roster to randomize speaking order."},
                "seed": {"type": "integer", "description": "Optional deterministic seed (default 42)."},
            },
        },
    },
    {
        "name": "tally_dot_votes",
        "description": "Tally dot votes enforcing per-voter vote budgets and producing a ranked leaderboard with ties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "votes": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {voter, item_id, count?}.",
                },
                "items": {"type": "object", "description": "Optional map of item_id -> text label."},
                "budget_per_voter": {"type": "integer", "description": "Maximum votes per participant (default 3)."},
            },
            "required": ["votes"],
        },
    },
    {
        "name": "cluster_retro_notes",
        "description": "Cluster retro sticky notes into themes using shared keyword overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}, "description": "List of {id, text, column?}."},
                "max_clusters": {"type": "integer", "description": "Maximum number of top themes (default 6)."},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "export_action_cards",
        "description": "Validate and export sprint retrospective action cards as Markdown and structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "actions": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {title, owner?, due?, priority?, column?}.",
                },
                "sprint_name": {"type": "string", "description": "Sprint identifier label."},
            },
            "required": ["actions"],
        },
    },
]


def deal_retro_session(
    format: str = "start_stop_continue",
    icebreaker_count: int = 2,
    participants: list[str] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a reproducible sprint retro agenda with icebreakers and speaker order."""
    fmt_key = format.strip().lower().replace("-", "_")
    if fmt_key not in RETRO_FORMATS:
        raise ValueError(f"Unsupported format {format!r}. Choose from {sorted(RETRO_FORMATS)}.")
    if icebreaker_count < 1 or icebreaker_count > 5:
        raise ValueError("icebreaker_count must be between 1 and 5.")
    rng = random.Random(seed)
    chosen_ice = rng.sample(list(ICEBREAKERS), k=min(icebreaker_count, len(ICEBREAKERS)))
    order = list(participants or [])
    rng.shuffle(order)
    fmt = RETRO_FORMATS[fmt_key]
    return {
        "seed": seed,
        "format": fmt_key,
        "format_name_zh": fmt["name_zh"],
        "columns": fmt["columns"],
        "icebreakers": chosen_ice,
        "speaking_order": order,
        "agenda_minutes": {"icebreaker": 5, "brainstorm": 10, "grouping_and_voting": 10, "actions": 10},
    }


def tally_dot_votes(
    votes: list[dict[str, Any]],
    items: dict[str, str] | None = None,
    budget_per_voter: int = 3,
) -> dict[str, Any]:
    """Tally dot votes while rejecting excess votes beyond each participant's budget."""
    if budget_per_voter < 1:
        raise ValueError("budget_per_voter must be >= 1.")
    labels = items or {}
    voter_used: Counter[str] = Counter()
    item_totals: Counter[str] = Counter()
    item_voters: dict[str, set[str]] = defaultdict(set)
    rejected: list[dict[str, Any]] = []
    accepted_count = 0

    for idx, v in enumerate(votes):
        voter = str(v.get("voter", "")).strip()
        item_id = str(v.get("item_id", "")).strip()
        weight = int(v.get("count", 1))
        if not voter or not item_id:
            rejected.append({"index": idx, "reason": "missing_voter_or_item"})
            continue
        if weight < 1:
            rejected.append({"index": idx, "voter": voter, "item_id": item_id, "reason": "non_positive_count"})
            continue
        if voter_used[voter] + weight > budget_per_voter:
            rejected.append({"index": idx, "voter": voter, "item_id": item_id, "reason": "budget_exceeded"})
            continue
        voter_used[voter] += weight
        item_totals[item_id] += weight
        item_voters[item_id].add(voter)
        accepted_count += weight

    ranked_raw = sorted(item_totals.items(), key=lambda kv: (-kv[1], -len(item_voters[kv[0]]), kv[0]))
    ranking: list[dict[str, Any]] = []
    prev_score: int | None = None
    rank = 0
    for idx, (iid, score) in enumerate(ranked_raw, start=1):
        if score != prev_score:
            rank = idx
            prev_score = score
        ranking.append(
            {
                "rank": rank,
                "item_id": iid,
                "label": labels.get(iid, iid),
                "votes": score,
                "unique_voters": len(item_voters[iid]),
            }
        )
    tied_top = len([r for r in ranking if r["rank"] == 1]) > 1
    return {
        "budget_per_voter": budget_per_voter,
        "total_accepted_votes": accepted_count,
        "rejected_count": len(rejected),
        "rejected": rejected,
        "voter_usage": dict(sorted(voter_used.items())),
        "tied_for_first": tied_top,
        "ranking": ranking,
    }


def _extract_tokens(text: str) -> set[str]:
    en_words = [w for w in re.findall(r"[a-z0-9_]{3,}", text.lower()) if w not in STOPWORDS]
    zh_chunks = re.findall(r"[\u4e00-\u9fff]{2,}", text)
    return set(en_words + zh_chunks)


def cluster_retro_notes(notes: list[dict[str, Any]], max_clusters: int = 6) -> dict[str, Any]:
    """Cluster retro sticky notes by shared keyword frequency into concise themes."""
    if not notes:
        raise ValueError("notes list cannot be empty.")
    if max_clusters < 1:
        raise ValueError("max_clusters must be >= 1.")
    token_sets: list[tuple[dict[str, Any], set[str]]] = []
    global_df: Counter[str] = Counter()
    for note in notes:
        toks = _extract_tokens(str(note.get("text", "")))
        token_sets.append((note, toks))
        for tok in toks:
            global_df[tok] += 1

    # Candidate theme keywords appear in >= 2 notes when possible.
    shared_terms = [tok for tok, cnt in global_df.most_common() if cnt >= 2]
    assigned_ids: set[str] = set()
    clusters: list[dict[str, Any]] = []

    for term in shared_terms:
        if len(clusters) >= max_clusters:
            break
        members = []
        for idx, (note, toks) in enumerate(token_sets):
            nid = str(note.get("id", f"note_{idx + 1}"))
            if nid in assigned_ids:
                continue
            if term in toks:
                members.append({"id": nid, "text": str(note.get("text", "")), "column": note.get("column")})
                assigned_ids.add(nid)
        if members:
            clusters.append({"theme": term, "size": len(members), "notes": members})

    unclustered = [
        {"id": str(note.get("id", f"note_{idx + 1}")), "text": str(note.get("text", "")), "column": note.get("column")}
        for idx, (note, _) in enumerate(token_sets)
        if str(note.get("id", f"note_{idx + 1}")) not in assigned_ids
    ]
    if unclustered:
        clusters.append({"theme": "other", "size": len(unclustered), "notes": unclustered})

    return {
        "note_count": len(notes),
        "cluster_count": len(clusters),
        "clusters": clusters,
    }


def export_action_cards(
    actions: list[dict[str, Any]],
    sprint_name: str = "Sprint Retro",
) -> dict[str, Any]:
    """Validate and export action cards as Markdown checklist and normalized JSON."""
    if not actions:
        raise ValueError("actions list cannot be empty.")
    warnings: list[str] = []
    cards: list[dict[str, Any]] = []
    md_lines = [f"# {sprint_name} — Action Cards", ""]
    for idx, act in enumerate(actions, start=1):
        title = str(act.get("title", "")).strip()
        if not title:
            raise ValueError(f"Action item {idx} is missing a title.")
        owner = str(act.get("owner", "")).strip()
        due = str(act.get("due", "TBD")).strip() or "TBD"
        priority = str(act.get("priority", "medium")).strip().lower()
        if not owner:
            warnings.append(f"Action #{idx} ('{title}') has no assigned owner.")
            owner = "Unassigned"
        card = {
            "id": f"ACT-{idx:02d}",
            "title": title,
            "owner": owner,
            "due": due,
            "priority": priority,
            "column": act.get("column"),
        }
        cards.append(card)
        md_lines.append(f"- [ ] **{card['id']}** [{priority.upper()}] {title} — Owner: `{owner}` | Due: `{due}`")
    return {
        "sprint_name": sprint_name,
        "action_count": len(cards),
        "unassigned_count": sum(1 for c in cards if c["owner"] == "Unassigned"),
        "warnings": warnings,
        "cards": cards,
        "markdown": "\n".join(md_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding retro game host function."""
    args = arguments or {}
    if name == "deal_retro_session":
        return deal_retro_session(
            format=str(args.get("format", "start_stop_continue")),
            icebreaker_count=int(args.get("icebreaker_count", 2)),
            participants=args.get("participants"),
            seed=int(args.get("seed", 42)),
        )
    if name == "tally_dot_votes":
        return tally_dot_votes(
            votes=list(args["votes"]),
            items=args.get("items"),
            budget_per_voter=int(args.get("budget_per_voter", 3)),
        )
    if name == "cluster_retro_notes":
        return cluster_retro_notes(
            notes=list(args["notes"]),
            max_clusters=int(args.get("max_clusters", 6)),
        )
    if name == "export_action_cards":
        return export_action_cards(
            actions=list(args["actions"]),
            sprint_name=str(args.get("sprint_name", "Sprint Retro")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agile Sprint Retro & Icebreaker Game Host CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
