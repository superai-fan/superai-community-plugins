"""Pure-stdlib SM-2 / FSRS-inspired spaced-repetition scheduler for memory cards."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

PLUGIN_ID = "superai-spaced-review-deck"

_VALID_ALGORITHMS = frozenset({"sm2", "fsrs_lite"})
_DEFAULT_EASE = 2.5
_MIN_EASE = 1.3
_MAX_INTERVAL = 3650
_MATURE_INTERVAL_DAYS = 21

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "schedule_review",
        "description": "Apply a review rating to a memory card and compute next interval, ease, stability, and retrievability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "card": {"type": "object"},
                "rating": {"type": "integer"},
                "algorithm": {"type": "string", "enum": ["sm2", "fsrs_lite"]},
                "review_date": {"type": "string"},
                "target_retention": {"type": "number"},
                "max_interval": {"type": "integer"},
            },
            "required": ["card", "rating"],
        },
    },
    {
        "name": "build_due_queue",
        "description": "Generate a prioritized due review queue capped by daily review and new-card budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cards": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "max_reviews": {"type": "integer"},
                "max_new": {"type": "integer"},
                "deck": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "forecast_load",
        "description": "Forecast upcoming daily review counts over N days with backlog and peak-load detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cards": {"type": "array", "items": {"type": "object"}},
                "days": {"type": "integer"},
                "start_date": {"type": "string"},
                "daily_budget": {"type": "integer"},
                "deck": {"type": "string"},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "deck_stats",
        "description": "Compute deck mastery, mature ratio, estimated retention, status breakdown, and at-risk cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cards": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "target_retention": {"type": "number"},
                "risk_threshold": {"type": "number"},
            },
            "required": ["cards"],
        },
    },
    {
        "name": "compute_retrievability",
        "description": "Compute FSRS power-law retrievability and optimal next interval for a given stability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stability": {"type": "number"},
                "elapsed_days": {"type": "number"},
                "target_retention": {"type": "number"},
                "horizon_days": {"type": "integer"},
            },
            "required": ["stability"],
        },
    },
]


def _parse_date(value: Any, fallback: date | None = None) -> date:
    """Parse an ISO date or datetime string into a date object."""
    if value is None or value == "":
        if fallback is not None:
            return fallback
        return date.today()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return fallback if fallback is not None else date.today()
        if len(raw) >= 10 and "T" not in raw and " " not in raw:
            return date.fromisoformat(raw[:10])
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        return datetime.fromisoformat(raw).date()
    raise ValueError(f"Invalid date value: {value!r}")


def _clamp(value: float, low: float, high: float) -> float:
    """Clamp a floating-point number to [low, high]."""
    return max(low, min(high, value))


def _power_law_retrievability(elapsed_days: float, stability: float) -> float:
    """Estimate memory retrievability using the FSRS-inspired power-law decay curve."""
    if stability <= 0.0:
        return 0.0
    t = max(0.0, elapsed_days)
    return (1.0 + t / (9.0 * stability)) ** -1.0


def _interval_for_retention(stability: float, target_retention: float, max_interval: int) -> int:
    """Solve R(t, S) = target_retention for the next review interval in whole days."""
    if not (0.5 < target_retention < 0.999):
        raise ValueError("target_retention must be strictly between 0.5 and 0.999")
    if stability <= 0.0:
        return 1
    raw_days = 9.0 * stability * ((1.0 / target_retention) - 1.0)
    return int(_clamp(round(raw_days), 1, max(1, max_interval)))


def _derive_status(reps: int, interval_days: int, lapses: int, last_rating: int | None = None) -> str:
    """Derive card lifecycle status from scheduling counters."""
    if reps == 0 and interval_days == 0 and lapses == 0:
        return "new"
    if last_rating is not None and last_rating <= 1 and reps == 0:
        return "relearning"
    if interval_days >= _MATURE_INTERVAL_DAYS:
        return "mastered"
    if reps >= 2 or interval_days >= 4:
        return "review"
    return "learning"


def _normalize_card(raw: dict[str, Any], idx: int = 0) -> dict[str, Any]:
    """Validate and fill defaults for a memory card object."""
    if not isinstance(raw, dict):
        raise ValueError(f"Card at index {idx} must be an object")
    card_id = str(raw.get("card_id", raw.get("id", f"card-{idx + 1}"))).strip()
    if not card_id:
        raise ValueError(f"Card at index {idx} has empty card_id")
    deck = str(raw.get("deck", "default") or "default").strip()
    front = str(raw.get("front", "") or "")
    tags_raw = raw.get("tags", [])
    tags = [str(t).strip().lower() for t in tags_raw if str(t).strip()] if isinstance(tags_raw, list) else []
    reps = max(0, int(raw.get("reps", 0)))
    lapses = max(0, int(raw.get("lapses", 0)))
    interval_days = max(0, int(raw.get("interval_days", 0)))
    ease = _clamp(float(raw.get("ease_factor", _DEFAULT_EASE)), _MIN_EASE, 5.0)
    default_stability = max(0.5, float(interval_days)) if interval_days > 0 else 1.0
    stability = max(0.1, float(raw.get("stability", default_stability)))
    difficulty = _clamp(float(raw.get("difficulty", 5.0)), 1.0, 10.0)
    priority = float(raw.get("priority", 1.0))
    last_review = _parse_date(raw.get("last_review")) if raw.get("last_review") else None
    due_date = _parse_date(raw.get("due_date")) if raw.get("due_date") else None
    status = str(raw.get("status", "") or "").strip() or _derive_status(reps, interval_days, lapses)
    return {
        "card_id": card_id,
        "deck": deck,
        "front": front,
        "tags": sorted(set(tags)),
        "reps": reps,
        "lapses": lapses,
        "interval_days": interval_days,
        "ease_factor": round(ease, 4),
        "stability": round(stability, 4),
        "difficulty": round(difficulty, 4),
        "priority": round(priority, 3),
        "last_review": last_review.isoformat() if last_review else None,
        "due_date": due_date.isoformat() if due_date else None,
        "status": status,
    }


def _current_retrievability(card: dict[str, Any], as_of: date) -> float:
    """Compute a card's retrievability as of a given date."""
    if card["status"] == "new" and card["last_review"] is None:
        return 1.0
    if card["last_review"] is not None:
        elapsed = (as_of - _parse_date(card["last_review"])).days
    elif card["due_date"] is not None:
        elapsed = card["interval_days"] + (as_of - _parse_date(card["due_date"])).days
    else:
        elapsed = card["interval_days"]
    return _power_law_retrievability(max(0, elapsed), card["stability"])


def _overdue_days(card: dict[str, Any], as_of: date) -> int:
    """Return number of days past due (0 if due today or not yet due)."""
    if not card["due_date"]:
        return 0
    return max(0, (as_of - _parse_date(card["due_date"])).days)


def schedule_review(
    card: dict[str, Any],
    rating: int,
    algorithm: str = "sm2",
    review_date: str | None = None,
    target_retention: float = 0.9,
    max_interval: int = _MAX_INTERVAL,
) -> dict[str, Any]:
    """Update a card's schedule after a single review using SM-2 or FSRS-lite."""
    if algorithm not in _VALID_ALGORITHMS:
        raise ValueError(f"algorithm must be one of {sorted(_VALID_ALGORITHMS)}")
    if not (0.5 < target_retention < 0.999):
        raise ValueError("target_retention must be strictly between 0.5 and 0.999")
    norm = _normalize_card(card)
    rev_dt = _parse_date(review_date)
    pre_r = _current_retrievability(norm, rev_dt)
    grade = int(rating)

    reps = norm["reps"]
    lapses = norm["lapses"]
    ease = norm["ease_factor"]
    interval = norm["interval_days"]
    stability = norm["stability"]
    difficulty = norm["difficulty"]

    if algorithm == "sm2":
        if not (0 <= grade <= 5):
            raise ValueError("SM-2 rating must be an integer between 0 and 5")
        if grade < 3:
            reps = 0
            lapses += 1
            interval = 1
            stability = max(0.5, stability * 0.45)
            difficulty = _clamp(difficulty + 0.8, 1.0, 10.0)
        else:
            if reps == 0:
                interval = 1
            elif reps == 1:
                interval = 6
            else:
                interval = int(_clamp(round(max(1, interval) * ease), 1, max_interval))
            reps += 1
            stability = max(1.0, stability * (1.0 + 0.35 * (grade - 2)) * (1.0 + 0.5 * (1.0 - pre_r)))
            difficulty = _clamp(difficulty - 0.35 * (grade - 3), 1.0, 10.0)
        ease_delta = 0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02)
        ease = _clamp(ease + ease_delta, _MIN_EASE, 5.0)
        norm_rating = 1 if grade < 3 else (2 if grade == 3 else (3 if grade == 4 else 4))
    else:
        if not (1 <= grade <= 4):
            raise ValueError("FSRS-lite rating must be an integer between 1 and 4")
        norm_rating = grade
        if grade == 1:
            reps = 0
            lapses += 1
            difficulty = _clamp(difficulty + 1.0, 1.0, 10.0)
            stability = max(0.4, (stability ** 0.4) * (1.0 + 0.15 * (10.0 - difficulty)))
            ease = _clamp(ease - 0.2, _MIN_EASE, 5.0)
            interval = 1
        else:
            reps += 1
            d_shift = {2: 0.4, 3: -0.1, 4: -0.6}[grade]
            difficulty = _clamp(difficulty + d_shift, 1.0, 10.0)
            gain_factor = {2: 0.85, 3: 1.45, 4: 2.15}[grade]
            spacing_bonus = 1.0 + 2.2 * (1.0 - pre_r)
            diff_factor = 1.0 + (11.0 - difficulty) * 0.08
            if norm["reps"] == 0:
                stability = {2: 1.2, 3: 2.6, 4: 4.8}[grade]
            else:
                stability = stability * (1.0 + gain_factor * diff_factor * spacing_bonus * 0.5)
            stability = _clamp(stability, 0.5, float(max_interval))
            ease = _clamp(ease + {2: -0.05, 3: 0.04, 4: 0.12}[grade], _MIN_EASE, 5.0)
            interval = _interval_for_retention(stability, target_retention, max_interval)

    next_due = rev_dt + timedelta(days=interval)
    new_status = _derive_status(reps, interval, lapses, last_rating=norm_rating)
    updated = {
        **norm,
        "reps": reps,
        "lapses": lapses,
        "interval_days": interval,
        "ease_factor": round(ease, 4),
        "stability": round(stability, 4),
        "difficulty": round(difficulty, 4),
        "last_review": rev_dt.isoformat(),
        "due_date": next_due.isoformat(),
        "status": new_status,
    }
    expected_r = _power_law_retrievability(interval, stability)
    return {
        "algorithm": algorithm,
        "review_date": rev_dt.isoformat(),
        "rating": grade,
        "pre_review_retrievability": round(pre_r, 4),
        "expected_retention_at_due": round(expected_r, 4),
        "previous_interval_days": norm["interval_days"],
        "next_interval_days": interval,
        "card": updated,
    }


def build_due_queue(
    cards: list[dict[str, Any]],
    as_of: str | None = None,
    max_reviews: int = 50,
    max_new: int = 10,
    deck: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Select and prioritize due review cards capped by daily budgets."""
    if not isinstance(cards, list):
        raise ValueError("cards must be a list")
    if max_reviews < 0 or max_new < 0:
        raise ValueError("Daily budgets must be non-negative")
    today = _parse_date(as_of)
    wanted_tags = {str(t).strip().lower() for t in (tags or []) if str(t).strip()}

    review_candidates: list[dict[str, Any]] = []
    new_candidates: list[dict[str, Any]] = []

    for idx, raw in enumerate(cards):
        card = _normalize_card(raw, idx)
        if deck and card["deck"] != deck:
            continue
        if wanted_tags and not wanted_tags.intersection(card["tags"]):
            continue
        if card["status"] == "new" and card["due_date"] is None:
            new_candidates.append({
                "card_id": card["card_id"],
                "deck": card["deck"],
                "front": card["front"],
                "kind": "new",
                "overdue_days": 0,
                "retrievability": 1.0,
                "urgency_score": round(0.4 + 0.1 * card["priority"], 4),
                "card": card,
            })
            continue
        due_dt = _parse_date(card["due_date"]) if card["due_date"] else today
        if due_dt <= today:
            overdue = max(0, (today - due_dt).days)
            retr = _current_retrievability(card, today)
            urgency = (1.0 - retr) * 2.0 + overdue * 0.05 + card["lapses"] * 0.15 + card["priority"] * 0.2
            review_candidates.append({
                "card_id": card["card_id"],
                "deck": card["deck"],
                "front": card["front"],
                "kind": "relearning" if card["status"] == "relearning" else "review",
                "overdue_days": overdue,
                "retrievability": round(retr, 4),
                "urgency_score": round(urgency, 4),
                "card": card,
            })

    review_candidates.sort(key=lambda x: (-x["urgency_score"], -x["overdue_days"], x["card_id"]))
    new_candidates.sort(key=lambda x: (-x["card"]["priority"], x["card_id"]))

    picked_reviews = review_candidates[:max_reviews]
    picked_new = new_candidates[:max_new]
    queue = picked_reviews + picked_new
    for pos, item in enumerate(queue, start=1):
        item["position"] = pos

    return {
        "as_of": today.isoformat(),
        "max_reviews": max_reviews,
        "max_new": max_new,
        "due_reviews_total": len(review_candidates),
        "new_available_total": len(new_candidates),
        "queued_reviews": len(picked_reviews),
        "queued_new": len(picked_new),
        "deferred_reviews": max(0, len(review_candidates) - len(picked_reviews)),
        "deferred_new": max(0, len(new_candidates) - len(picked_new)),
        "queue": queue,
    }


def forecast_load(
    cards: list[dict[str, Any]],
    days: int = 14,
    start_date: str | None = None,
    daily_budget: int | None = None,
    deck: str | None = None,
) -> dict[str, Any]:
    """Forecast upcoming review load per day over N days."""
    if not isinstance(cards, list):
        raise ValueError("cards must be a list")
    if days < 1 or days > 365:
        raise ValueError("days must be between 1 and 365")
    start = _parse_date(start_date)
    end = start + timedelta(days=days - 1)
    by_day: Counter[str] = Counter()
    overdue_backlog = 0
    unscheduled_new = 0

    for idx, raw in enumerate(cards):
        card = _normalize_card(raw, idx)
        if deck and card["deck"] != deck:
            continue
        if not card["due_date"]:
            unscheduled_new += 1
            continue
        due_dt = _parse_date(card["due_date"])
        if due_dt < start:
            overdue_backlog += 1
            by_day[start.isoformat()] += 1
        elif start <= due_dt <= end:
            by_day[due_dt.isoformat()] += 1

    schedule: list[dict[str, Any]] = []
    peak_day = None
    peak_count = -1
    over_budget_days = 0
    total_due = 0

    for offset in range(days):
        day_dt = start + timedelta(days=offset)
        key = day_dt.isoformat()
        count = by_day.get(key, 0)
        total_due += count
        over = bool(daily_budget is not None and count > daily_budget)
        if over:
            over_budget_days += 1
        if count > peak_count:
            peak_count = count
            peak_day = key
        schedule.append({
            "date": key,
            "due_count": count,
            "over_budget": over,
        })

    return {
        "start_date": start.isoformat(),
        "days": days,
        "daily_budget": daily_budget,
        "overdue_backlog": overdue_backlog,
        "unscheduled_new": unscheduled_new,
        "total_forecast_reviews": total_due,
        "avg_daily_load": round(total_due / days, 2),
        "peak_day": peak_day,
        "peak_load": max(0, peak_count),
        "over_budget_days": over_budget_days,
        "daily": schedule,
    }


def deck_stats(
    cards: list[dict[str, Any]],
    as_of: str | None = None,
    target_retention: float = 0.9,
    risk_threshold: float = 0.75,
) -> dict[str, Any]:
    """Compute mastery, retention, status counts, and at-risk cards overall and by deck."""
    if not isinstance(cards, list):
        raise ValueError("cards must be a list")
    today = _parse_date(as_of)
    by_deck: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for idx, raw in enumerate(cards):
        card = _normalize_card(raw, idx)
        by_deck[card["deck"]].append(card)

    def summarize(group: list[dict[str, Any]]) -> dict[str, Any]:
        total = len(group)
        if total == 0:
            return {
                "total_cards": 0,
                "status_counts": {},
                "mastery_ratio": 0.0,
                "overdue_count": 0,
                "avg_ease_factor": 0.0,
                "avg_stability_days": 0.0,
                "avg_difficulty": 0.0,
                "estimated_retention": 0.0,
                "at_risk_cards": [],
            }
        statuses = Counter(c["status"] for c in group)
        mature = sum(1 for c in group if c["interval_days"] >= _MATURE_INTERVAL_DAYS)
        overdue = sum(1 for c in group if _overdue_days(c, today) > 0)
        retrs = [_current_retrievability(c, today) for c in group]
        at_risk = [
            {
                "card_id": c["card_id"],
                "deck": c["deck"],
                "retrievability": round(r, 4),
                "overdue_days": _overdue_days(c, today),
                "lapses": c["lapses"],
            }
            for c, r in zip(group, retrs)
            if r < risk_threshold and c["status"] != "new"
        ]
        at_risk.sort(key=lambda item: (item["retrievability"], -item["overdue_days"], item["card_id"]))
        return {
            "total_cards": total,
            "status_counts": dict(sorted(statuses.items())),
            "mastery_ratio": round(mature / total, 4),
            "overdue_count": overdue,
            "avg_ease_factor": round(sum(c["ease_factor"] for c in group) / total, 4),
            "avg_stability_days": round(sum(c["stability"] for c in group) / total, 4),
            "avg_difficulty": round(sum(c["difficulty"] for c in group) / total, 4),
            "estimated_retention": round(sum(retrs) / total, 4),
            "below_target_retention": (sum(retrs) / total) < target_retention,
            "at_risk_count": len(at_risk),
            "at_risk_cards": at_risk[:15],
        }

    all_cards = [c for grp in by_deck.values() for c in grp]
    return {
        "as_of": today.isoformat(),
        "target_retention": target_retention,
        "risk_threshold": risk_threshold,
        "overall": summarize(all_cards),
        "decks": {name: summarize(grp) for name, grp in sorted(by_deck.items())},
    }


def compute_retrievability(
    stability: float,
    elapsed_days: float = 0.0,
    target_retention: float = 0.9,
    horizon_days: int = 30,
) -> dict[str, Any]:
    """Compute current retrievability, optimal next interval, and decay curve samples."""
    if stability <= 0:
        raise ValueError("stability must be positive")
    if horizon_days < 1 or horizon_days > 365:
        raise ValueError("horizon_days must be between 1 and 365")
    current_r = _power_law_retrievability(elapsed_days, stability)
    optimal_days = _interval_for_retention(stability, target_retention, _MAX_INTERVAL)
    step = max(1, math.ceil(horizon_days / 10))
    samples = []
    for d in range(0, horizon_days + 1, step):
        samples.append({
            "day": d,
            "retrievability": round(_power_law_retrievability(float(d), stability), 4),
        })
    if samples[-1]["day"] != horizon_days:
        samples.append({
            "day": horizon_days,
            "retrievability": round(_power_law_retrievability(float(horizon_days), stability), 4),
        })
    return {
        "stability": round(float(stability), 4),
        "elapsed_days": round(float(elapsed_days), 2),
        "target_retention": target_retention,
        "current_retrievability": round(current_r, 4),
        "optimal_interval_days": optimal_days,
        "curve": samples,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "schedule_review":
            result = schedule_review(
                args["card"],
                int(args["rating"]),
                algorithm=str(args.get("algorithm", "sm2")),
                review_date=args.get("review_date"),
                target_retention=float(args.get("target_retention", 0.9)),
                max_interval=int(args.get("max_interval", _MAX_INTERVAL)),
            )
        elif tool_name == "build_due_queue":
            result = build_due_queue(
                args["cards"],
                as_of=args.get("as_of"),
                max_reviews=int(args.get("max_reviews", 50)),
                max_new=int(args.get("max_new", 10)),
                deck=args.get("deck"),
                tags=args.get("tags"),
            )
        elif tool_name == "forecast_load":
            result = forecast_load(
                args["cards"],
                days=int(args.get("days", 14)),
                start_date=args.get("start_date"),
                daily_budget=int(args["daily_budget"]) if args.get("daily_budget") is not None else None,
                deck=args.get("deck"),
            )
        elif tool_name == "deck_stats":
            result = deck_stats(
                args["cards"],
                as_of=args.get("as_of"),
                target_retention=float(args.get("target_retention", 0.9)),
                risk_threshold=float(args.get("risk_threshold", 0.75)),
            )
        elif tool_name == "compute_retrievability":
            result = compute_retrievability(
                float(args["stability"]),
                elapsed_days=float(args.get("elapsed_days", 0.0)),
                target_retention=float(args.get("target_retention", 0.9)),
                horizon_days=int(args.get("horizon_days", 30)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Spaced-repetition memory scheduler")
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
