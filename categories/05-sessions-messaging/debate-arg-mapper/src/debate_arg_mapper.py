"""Pure-stdlib argument-map extractor, fallacy detector, and balanced discussion synthesizer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-debate-arg-mapper"

_SPEAKER_RE = re.compile(
    r"^\s*(?:\[[^\]]+\]\s*)?(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(?P<text>.+?)\s*$"
)
_CLAIM_CUES = (
    "i think", "we should", "i propose", "my position", "clearly", "therefore", "recommend",
    "we must", "best option", "i argue", "claim:", "proposal:",
    "我认为", "建议", "我们应该", "主张", "结论是", "最好选择",
)
_EVIDENCE_CUES = (
    "data shows", "benchmark", "benchmarks", "metric", "evidence", "measured", "study",
    "survey", "logs show", "according to", "for example", "because", "%",
    "数据显示", "基准测试", "指标", "证明", "例如", "调查显示", "日志显示", "因为",
)
_COUNTER_CUES = (
    "however", "but ", "on the other hand", "counterargument", "disagree", "risk is",
    "drawback", "downside", "in contrast", "yet ", "although", "push back",
    "但是", "然而", "相反", "不同意", "风险在于", "缺点", "代价", "反驳",
)
_ASSUMPTION_CUES = (
    "assumes", "assuming", "assumption", "presumes", "depends on", "only if", "provided that",
    "if we assume", "takes for granted",
    "假设", "前提是", "取决于", "默认", "只有在",
)
_FALLACY_RULES: tuple[tuple[str, str], ...] = (
    ("false_dilemma", r"\b(?:either\b.*\bor\b|only two choices|black and white)\b|非黑即白|只有两种选择"),
    ("hasty_generalization", r"\b(?:always|never|everyone knows|all users|every single time|nobody ever)\b|所有人都会|从来不|绝对会"),
    ("slippery_slope", r"\b(?:next thing you know|will inevitably lead to|spiral out of control|end of the project)\b|必然导致|迟早崩溃"),
    ("ad_hominem", r"\b(?:you just don't understand|incompetent|clueless|typical of you|lazy thinking)\b|你根本不懂|水平太差"),
    ("appeal_to_authority", r"\b(?:experts agree|everyone famous says|industry standard says)\b|专家都说|权威人士表示"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_argument_map",
        "description": "Extract claims, supporting evidence, counterarguments, and implicit assumptions from a discussion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "detect_rhetorical_fallacies",
        "description": "Scan discussion text for common rhetorical fallacy hint patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "score_debate_balance",
        "description": "Score evidence support ratio, counterargument coverage, and speaker balance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arg_map": {"type": "object"},
            },
            "required": ["arg_map"],
        },
    },
    {
        "name": "synthesize_discussion",
        "description": "Produce a balanced discussion synthesis combining argument map, fallacies, and balance score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "render_argument_report",
        "description": "Render an argument map or synthesis as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
]


def _parse_entries(transcript: str) -> list[dict[str, Any]]:
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string")
    entries: list[dict[str, Any]] = []
    current_speaker = "Participant"
    for line_no, raw in enumerate(transcript.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        m = _SPEAKER_RE.match(line)
        if m:
            current_speaker = m.group("speaker").strip()
            body = m.group("text").strip()
        else:
            body = line
        entries.append({"line": line_no, "speaker": current_speaker, "text": body})
    if not entries:
        raise ValueError("transcript contained no readable entries")
    return entries


def extract_argument_map(transcript: str) -> dict[str, Any]:
    """Classify discussion entries into claims, evidence, counterarguments, and assumptions."""
    entries = _parse_entries(transcript)
    claims: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    counterarguments: list[dict[str, Any]] = []
    assumptions: list[dict[str, Any]] = []
    speaker_counts: dict[str, int] = {}

    for entry in entries:
        text = entry["text"]
        low = text.lower()
        spk = entry["speaker"]
        speaker_counts[spk] = speaker_counts.get(spk, 0) + 1
        rec = {"id": f"L{entry['line']}", "speaker": spk, "line": entry["line"], "text": text}

        if any(c in low or c in text for c in _COUNTER_CUES):
            counterarguments.append(rec)
        if any(c in low or c in text for c in _ASSUMPTION_CUES):
            assumptions.append(rec)
        if any(c in low or c in text for c in _EVIDENCE_CUES):
            evidence.append(rec)
        if any(c in low or c in text for c in _CLAIM_CUES):
            claims.append(rec)

    return {
        "entry_count": len(entries),
        "participants": speaker_counts,
        "counts": {
            "claims": len(claims),
            "evidence": len(evidence),
            "counterarguments": len(counterarguments),
            "assumptions": len(assumptions),
        },
        "claims": claims,
        "evidence": evidence,
        "counterarguments": counterarguments,
        "assumptions": assumptions,
    }


def detect_rhetorical_fallacies(transcript: str) -> dict[str, Any]:
    """Scan discussion entries for rhetorical fallacy cues."""
    entries = _parse_entries(transcript)
    hits: list[dict[str, Any]] = []
    for entry in entries:
        text = entry["text"]
        for fallacy_name, pattern in _FALLACY_RULES:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                hits.append({
                    "line": entry["line"],
                    "speaker": entry["speaker"],
                    "fallacy": fallacy_name,
                    "matched": match.group(0),
                    "excerpt": text[:140],
                })
    return {
        "fallacy_count": len(hits),
        "fallacy_types": sorted({h["fallacy"] for h in hits}),
        "hits": hits,
    }


def score_debate_balance(arg_map: dict[str, Any]) -> dict[str, Any]:
    """Score evidence support, counterargument coverage, and speaker balance (0-100)."""
    if not isinstance(arg_map, dict):
        raise ValueError("arg_map must be an object")
    counts = arg_map.get("counts", {})
    claims = int(counts.get("claims", 0))
    evidence = int(counts.get("evidence", 0))
    counters = int(counts.get("counterarguments", 0))
    assumptions = int(counts.get("assumptions", 0))
    participants: dict[str, int] = arg_map.get("participants", {})

    ev_ratio = round(evidence / max(1, claims), 2) if claims > 0 else float(evidence > 0)
    counter_ratio = round(counters / max(1, claims), 2) if claims > 0 else float(counters > 0)

    score = 35.0
    if evidence > 0:
        score += min(25.0, ev_ratio * 20.0)
    if counters > 0:
        score += min(22.0, counter_ratio * 20.0)
    if assumptions > 0:
        score += 8.0
    if len(participants) >= 2:
        total_turns = sum(participants.values())
        max_share = max(participants.values()) / max(1, total_turns)
        score += 10.0 if max_share <= 0.7 else 4.0

    final = round(min(100.0, score), 1)
    quality = "well_balanced" if final >= 75 else "partial" if final >= 55 else "one_sided"
    return {
        "balance_score": final,
        "quality": quality,
        "evidence_to_claim_ratio": ev_ratio,
        "counter_to_claim_ratio": counter_ratio,
        "participant_count": len(participants),
    }


def synthesize_discussion(transcript: str) -> dict[str, Any]:
    """Build a balanced discussion synthesis with claims, evidence, counters, assumptions, and fallacy hints."""
    arg_map = extract_argument_map(transcript)
    fallacies = detect_rhetorical_fallacies(transcript)
    balance = score_debate_balance(arg_map)
    return {
        "balance": balance,
        "fallacies": fallacies,
        "argument_map": arg_map,
        "synthesis_points": {
            "core_claims": [c["text"] for c in arg_map["claims"][:5]],
            "supporting_evidence": [e["text"] for e in arg_map["evidence"][:5]],
            "key_counterarguments": [c["text"] for c in arg_map["counterarguments"][:5]],
            "implicit_assumptions": [a["text"] for a in arg_map["assumptions"][:5]],
        },
    }


def render_argument_report(
    payload: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Debate Argument Map",
) -> dict[str, Any]:
    """Render an argument map or synthesis payload as Markdown or JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **payload}, ensure_ascii=False, indent=2)}

    amap = payload.get("argument_map", payload)
    bal = payload.get("balance")
    lines = [f"# {title}", ""]
    if isinstance(bal, dict):
        lines.append(f"- **Balance Score**: {bal.get('balance_score', 0)}/100 (`{bal.get('quality', '')}`) | **Evidence/Claim**: {bal.get('evidence_to_claim_ratio', 0)}")
    for heading, key in (
        ("Claims", "claims"),
        ("Supporting Evidence", "evidence"),
        ("Counterarguments", "counterarguments"),
        ("Assumptions", "assumptions"),
    ):
        items = amap.get(key, [])
        lines.extend(["", f"## {heading}"])
        if not items:
            lines.append("- _None detected._")
        else:
            for item in items:
                lines.append(f"- **{item['speaker']}** ({item['id']}): {item['text']}")
    fall = payload.get("fallacies", {})
    if fall.get("hits"):
        lines.extend(["", "## Rhetorical Fallacy Hints"])
        for h in fall["hits"]:
            lines.append(f"- `{h['fallacy']}` ({h['speaker']}): {h['matched']}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "extract_argument_map":
            result = extract_argument_map(payload["transcript"])
        elif name == "detect_rhetorical_fallacies":
            result = detect_rhetorical_fallacies(payload["transcript"])
        elif name == "score_debate_balance":
            result = score_debate_balance(payload["arg_map"])
        elif name == "synthesize_discussion":
            result = synthesize_discussion(payload["transcript"])
        elif name == "render_argument_report":
            result = render_argument_report(
                payload["payload"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Debate Argument Map")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Discussion argument-map extractor and fallacy checker")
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
