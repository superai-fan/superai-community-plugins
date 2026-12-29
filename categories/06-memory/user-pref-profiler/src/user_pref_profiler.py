"""Pure-Python 3.12 stdlib user preference extractor, decay scorer, and profile synthesizer."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
import re
from typing import Any

PLUGIN_ID = "superai-user-pref-profiler"
DEFAULT_HALF_LIFE_DAYS = 30.0

_LANG_MAP = {
    "english": "en",
    "chinese": "zh",
    "mandarin": "zh",
    "japanese": "ja",
    "french": "fr",
    "spanish": "es",
    "german": "de",
    "中文": "zh",
    "汉语": "zh",
    "英文": "en",
    "英语": "en",
    "日文": "ja",
    "日语": "ja",
}

_RULES: list[tuple[str, str, str, str, float, re.Pattern[str]]] = [
    ("language", "response_language", "zh", "prefer", 0.95, re.compile(r"\b(chinese|mandarin)\b|中文|汉语", re.I)),
    ("language", "response_language", "en", "prefer", 0.95, re.compile(r"\benglish\b|英文|英语", re.I)),
    ("language", "response_language", "ja", "prefer", 0.95, re.compile(r"\bjapanese\b|日文|日语", re.I)),
    ("verbosity", "length", "concise", "prefer", 0.9, re.compile(r"\b(concise|brief|short|terse|succinct)\b|简洁|简短|精简", re.I)),
    ("verbosity", "length", "detailed", "prefer", 0.9, re.compile(r"\b(detailed|thorough|in-depth|comprehensive)\b|详细|深入|完整", re.I)),
    ("format", "structure", "bullets", "prefer", 0.85, re.compile(r"\b(bullet|bullets|bullet points|list)\b|列表|要点", re.I)),
    ("format", "structure", "table", "prefer", 0.85, re.compile(r"\btable|tables\b|表格", re.I)),
    ("format", "structure", "json", "prefer", 0.9, re.compile(r"\bjson\b", re.I)),
    ("format", "emojis", "emojis", "avoid", 0.9, re.compile(r"(never|no|avoid|without|don't)\s*(?:use\s*)?emoji|不要.{0,4}(?:表情|emoji)|禁用.{0,4}(?:表情|emoji)|不用.{0,4}(?:表情|emoji)", re.I)),
    ("format", "emojis", "emojis", "prefer", 0.75, re.compile(r"\b(?:use|add|include)\s+emoji|(?<!不要)(?<!不用)(?<!禁用)(?:使用|加上).{0,2}(?:表情|emoji)", re.I)),
    ("tone", "style", "formal", "prefer", 0.85, re.compile(r"\b(formal|professional)\b|正式|专业", re.I)),
    ("tone", "style", "casual", "prefer", 0.85, re.compile(r"\b(casual|friendly|relaxed)\b|轻松|口语|友好", re.I)),
    ("code_style", "comments", "minimal_comments", "prefer", 0.85, re.compile(r"(minimal|few|less|no)\s+comments|少写注释|不要太多注释|简洁注释", re.I)),
    ("code_style", "type_hints", "typed", "prefer", 0.85, re.compile(r"\btype\s*hints?|strict\s+typing\b|类型注解|类型提示", re.I)),
]

_NEG_PREFIX_RE = re.compile(r"\b(never|avoid|don't|do not|stop|dislike|hate|no)\b|不要|避免|别用|不喜欢|禁止|不用", re.I)
_CUSTOM_EN_RE = re.compile(
    r"\b(?:i\s+prefer|always\s+use|please\s+use|keep\s+using|i\s+like)\s+([a-z0-9][a-z0-9 _-]{1,36})",
    re.I,
)
_CUSTOM_EN_AVOID_RE = re.compile(
    r"\b(?:never\s+use|avoid|don't\s+use|do\s+not\s+use|i\s+dislike)\s+([a-z0-9][a-z0-9 _-]{1,36})",
    re.I,
)
_CUSTOM_ZH_RE = re.compile(r"(?:我喜欢|请使用|偏好|总是使用)([^\s，。；！？]{2,18})")
_CUSTOM_ZH_AVOID_RE = re.compile(r"(?:不要使用|不要用|避免|不喜欢|禁止使用)([^\s，。；！？]{2,18})")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pref_extract",
        "description": "Extract typed user preference signals from bilingual text messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "timestamp": {"type": "string"},
                            "source": {"type": "string"},
                            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                        },
                        "required": ["text"],
                    },
                }
            },
            "required": ["messages"],
        },
    },
    {
        "name": "pref_resolve",
        "description": "Apply exponential recency decay scoring and resolve conflicts across preference signals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "signals": {"type": "array", "items": {"type": "object"}},
                "reference_time": {"type": "string"},
                "half_life_days": {"type": "number", "minimum": 0.1, "default": DEFAULT_HALF_LIFE_DAYS},
                "min_score": {"type": "number", "minimum": 0, "default": 0.05},
            },
            "required": ["signals"],
        },
    },
    {
        "name": "pref_synthesize_profile",
        "description": "Extract preferences from messages, apply decay, resolve conflicts, and build a structured profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "reference_time": {"type": "string"},
                "half_life_days": {"type": "number", "minimum": 0.1, "default": DEFAULT_HALF_LIFE_DAYS},
                "min_score": {"type": "number", "minimum": 0, "default": 0.05},
            },
            "required": ["messages"],
        },
    },
]


def _parse_ts(value: str | None) -> datetime:
    if not value:
        return datetime.now(tz=timezone.utc)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _decay_factor(signal_ts: str | None, ref_dt: datetime, half_life_days: float) -> float:
    if not signal_ts:
        return 1.0
    sig_dt = _parse_ts(signal_ts)
    age_days = max(0.0, (ref_dt - sig_dt).total_seconds() / 86400.0)
    return math.exp(-math.log(2.0) * age_days / half_life_days)


def _extract_from_message(msg: dict[str, Any], index: int) -> list[dict[str, Any]]:
    text = str(msg.get("text") or "").strip()
    if not text:
        return []
    ts = str(msg["timestamp"]).strip() if msg.get("timestamp") else None
    source = str(msg.get("source") or f"msg_{index}")
    override_conf = msg.get("confidence")
    found: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str]] = set()

    for category, key, value, default_polarity, base_conf, pattern in _RULES:
        m = pattern.search(text)
        if not m:
            continue
        polarity = default_polarity
        if key != "emojis":
            window_start = max(0, m.start() - 18)
            raw_prefix = text[window_start : m.start()]
            # Stop negation lookback at clause boundaries so earlier clauses don't flip later ones.
            clause_parts = re.split(r"[,;，。；！？]", raw_prefix)
            prefix = clause_parts[-1]
            if _NEG_PREFIX_RE.search(prefix):
                polarity = "avoid" if default_polarity == "prefer" else "prefer"
        elif any(item["key"] == "emojis" and item["polarity"] == "avoid" for item in found):
            continue
        sig_key = (category, key, value)
        if sig_key in seen_pairs:
            continue
        seen_pairs.add(sig_key)
        conf = float(override_conf) if override_conf is not None else base_conf
        found.append(
            {
                "category": category,
                "key": key,
                "value": value,
                "polarity": polarity,
                "confidence": round(max(0.0, min(1.0, conf)), 4),
                "timestamp": ts,
                "source": source,
                "evidence": text[:120],
            }
        )

    if not found:
        for pat, pol in (
            (_CUSTOM_EN_AVOID_RE, "avoid"),
            (_CUSTOM_EN_RE, "prefer"),
            (_CUSTOM_ZH_AVOID_RE, "avoid"),
            (_CUSTOM_ZH_RE, "prefer"),
        ):
            m = pat.search(text)
            if m:
                val = m.group(1).strip(" .!?,;:")
                norm_key = re.sub(r"\s+", "_", val.lower())[:32]
                conf = float(override_conf) if override_conf is not None else 0.7
                found.append(
                    {
                        "category": "custom",
                        "key": norm_key,
                        "value": val,
                        "polarity": pol,
                        "confidence": round(max(0.0, min(1.0, conf)), 4),
                        "timestamp": ts,
                        "source": source,
                        "evidence": text[:120],
                    }
                )
                break
    return found


def _pref_extract(args: dict[str, Any]) -> dict[str, Any]:
    messages = args.get("messages")
    if not isinstance(messages, list):
        raise ValueError("messages must be a list of objects")
    signals: list[dict[str, Any]] = []
    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            raise ValueError("each message must be an object with a text field")
        signals.extend(_extract_from_message(msg, idx))
    return {"signal_count": len(signals), "signals": signals}


def _pref_resolve(args: dict[str, Any]) -> dict[str, Any]:
    signals = args.get("signals")
    if not isinstance(signals, list):
        raise ValueError("signals must be a list of signal objects")
    half_life = float(args.get("half_life_days", DEFAULT_HALF_LIFE_DAYS))
    if half_life <= 0:
        raise ValueError("half_life_days must be positive")
    min_score = float(args.get("min_score", 0.05))
    ref_dt = _parse_ts(args.get("reference_time"))

    grouped: dict[tuple[str, str], dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
    for sig in signals:
        if not isinstance(sig, dict):
            raise ValueError("each signal must be an object")
        cat = str(sig.get("category") or "general").strip()
        key = str(sig.get("key") or "unspecified").strip()
        val = str(sig.get("value") or "").strip()
        pol = str(sig.get("polarity") or "prefer").strip().lower()
        if pol not in ("prefer", "avoid"):
            raise ValueError(f"invalid polarity: {pol}")
        if not val:
            continue
        conf = max(0.0, min(1.0, float(sig.get("confidence", 0.8))))
        decay = _decay_factor(sig.get("timestamp"), ref_dt, half_life)
        weighted = conf * decay
        slot = grouped[(cat, key)].setdefault(
            (val, pol),
            {"value": val, "polarity": pol, "score": 0.0, "count": 0, "latest_ts": None, "sources": []},
        )
        slot["score"] += weighted
        slot["count"] += 1
        ts_str = sig.get("timestamp")
        if ts_str and (slot["latest_ts"] is None or _parse_ts(ts_str) > _parse_ts(slot["latest_ts"])):
            slot["latest_ts"] = ts_str
        src = sig.get("source")
        if src and src not in slot["sources"]:
            slot["sources"].append(src)

    resolved: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    for (cat, key), candidates in sorted(grouped.items()):
        ranked = sorted(
            (c for c in candidates.values() if c["score"] >= min_score),
            key=lambda c: (-c["score"], _parse_ts(c["latest_ts"]).timestamp() * -1 if c["latest_ts"] else 0.0, c["value"]),
        )
        if not ranked:
            continue
        winner = dict(ranked[0])
        winner["score"] = round(winner["score"], 4)
        winner["category"] = cat
        winner["key"] = key
        resolved.append(winner)
        if len(ranked) > 1:
            conflicts.append(
                {
                    "category": cat,
                    "key": key,
                    "winner": {"value": winner["value"], "polarity": winner["polarity"], "score": winner["score"]},
                    "overridden": [
                        {"value": item["value"], "polarity": item["polarity"], "score": round(item["score"], 4)}
                        for item in ranked[1:]
                    ],
                    "reason": "highest_recency_decayed_support",
                }
            )

    return {
        "reference_time": ref_dt.isoformat(),
        "half_life_days": half_life,
        "resolved": resolved,
        "conflicts": conflicts,
    }


def _pref_synthesize_profile(args: dict[str, Any]) -> dict[str, Any]:
    extracted = _pref_extract({"messages": args.get("messages")})
    res = _pref_resolve(
        {
            "signals": extracted["signals"],
            "reference_time": args.get("reference_time"),
            "half_life_days": args.get("half_life_days", DEFAULT_HALF_LIFE_DAYS),
            "min_score": args.get("min_score", 0.05),
        }
    )
    preferences: dict[str, dict[str, Any]] = {}
    avoid: list[dict[str, Any]] = []
    instructions: list[str] = []

    for item in res["resolved"]:
        if item["polarity"] == "avoid":
            avoid.append({"category": item["category"], "key": item["key"], "value": item["value"], "score": item["score"]})
            instructions.append(f"Avoid {item['value']}.")
        else:
            preferences.setdefault(item["category"], {})[item["key"]] = {
                "value": item["value"],
                "score": item["score"],
                "latest_ts": item["latest_ts"],
            }
            if item["key"] == "response_language":
                instructions.append(f"Respond in {item['value']}.")
            else:
                instructions.append(f"Prefer {item['key']}={item['value']}.")

    summary_parts = [f"{cat}: " + ", ".join(f"{k}={v['value']}" for k, v in kv.items()) for cat, kv in sorted(preferences.items())]
    if avoid:
        summary_parts.append("avoid: " + ", ".join(a["value"] for a in avoid))

    return {
        "reference_time": res["reference_time"],
        "signal_count": extracted["signal_count"],
        "preferences": preferences,
        "avoid": avoid,
        "conflicts": res["conflicts"],
        "style_summary": "; ".join(summary_parts) if summary_parts else "No strong preferences detected.",
        "prompt_instructions": " ".join(instructions),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    if arguments is not None and not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    handlers = {
        "pref_extract": _pref_extract,
        "pref_resolve": _pref_resolve,
        "pref_synthesize_profile": _pref_synthesize_profile,
    }
    fn = handlers.get(tool_name)
    if fn is None:
        return {"ok": False, "error": f"unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": fn(args)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="User Preference Profiler CLI.")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2

    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
