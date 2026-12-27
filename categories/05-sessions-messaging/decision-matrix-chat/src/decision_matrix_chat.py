"""Decision Matrix Chat: trade-off extractor, weighted scorer, consensus & sensitivity flips."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-decision-matrix-chat"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_tradeoff_elements",
        "description": "Extract options, pros, cons, and stakeholder stances from bilingual team chat lines.",
        "parameters": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "description": "List of message objects (speaker, text) or raw lines."},
            },
            "required": ["messages"],
        },
    },
    {
        "name": "score_decision_matrix",
        "description": "Compute weighted normalized scores, ranking, winner, and runner-up margin across options and criteria.",
        "parameters": {
            "type": "object",
            "properties": {
                "criteria": {"type": "object", "description": "Map of criterion name to positive numeric weight."},
                "scores": {"type": "object", "description": "Map of option name to dict of criterion scores."},
                "scale_max": {"type": "number", "description": "Maximum raw score value (auto-detected if omitted)."},
            },
            "required": ["criteria", "scores"],
        },
    },
    {
        "name": "compute_consensus_index",
        "description": "Measure team consensus, polarization, and dissenting voters from per-option stances.",
        "parameters": {
            "type": "object",
            "properties": {
                "stances": {"type": "array", "description": "List of objects with speaker, option, stance (support/oppose/neutral or +1/-1/0)."},
            },
            "required": ["stances"],
        },
    },
    {
        "name": "analyze_weight_sensitivity",
        "description": "Perturb criterion weights by +/-delta to detect winner rank flips and identify the most pivotal criterion.",
        "parameters": {
            "type": "object",
            "properties": {
                "criteria": {"type": "object", "description": "Criterion weights map."},
                "scores": {"type": "object", "description": "Option -> criterion scores map."},
                "delta": {"type": "number", "description": "Relative perturbation ratio (default 0.35)."},
            },
            "required": ["criteria", "scores"],
        },
    },
    {
        "name": "render_decision_matrix_report",
        "description": "Render Markdown or JSON decision matrix report combining scoring, sensitivity, and optional consensus.",
        "parameters": {
            "type": "object",
            "properties": {
                "criteria": {"type": "object", "description": "Criterion weights map."},
                "scores": {"type": "object", "description": "Option -> criterion scores map."},
                "stances": {"type": "array", "description": "Optional stakeholder stances."},
                "delta": {"type": "number", "description": "Sensitivity perturbation ratio (default 0.35)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["criteria", "scores"],
        },
    },
]

_OPT_RE = re.compile(r"^\s*(?:option|choice|proposal|方案|选项)\s+([A-Za-z0-9\u4e00-\u9fff_-]+)\s*[:：-]\s*(.+)$", re.IGNORECASE)
_PRO_RE = re.compile(r"(?:\b(?:pro|pros|advantage|benefit|fast|cheap|simple|scalable|safe)\b|优点|优势|省钱|简单|快|稳定|易维护)", re.IGNORECASE)
_CON_RE = re.compile(r"(?:\b(?:con|cons|risk|drawback|costly|complex|slow|lock[\s-]?in|migration\s+cost)\b|缺点|风险|成本高|复杂|慢|迁移难|隐患)", re.IGNORECASE)
_SUPPORT_RE = re.compile(r"(?:\b(?:support|vote|prefer|approve|recommend|agree)\b|\+1|赞成|支持|推荐|倾向|同意)", re.IGNORECASE)
_OPPOSE_RE = re.compile(r"(?:\b(?:oppose|against|reject|veto|concern\s+with)\b|-1|反对|不赞成|否决|不建议)", re.IGNORECASE)
_CRITERIA_HINTS = {
    "cost": ("cost", "price", "budget", "cheap", "成本", "价格", "预算"),
    "speed": ("speed", "latency", "fast", "slow", "perf", "性能", "延迟", "速度"),
    "reliability": ("reliable", "uptime", "stable", "risk", "稳定", "可靠", "风险"),
    "complexity": ("simple", "complex", "maintain", "effort", "复杂", "维护", "简单"),
    "security": ("security", "auth", "compliance", "audit", "安全", "合规", "审计"),
}


def _normalize_weights(criteria: dict[str, Any]) -> dict[str, float]:
    if not isinstance(criteria, dict) or not criteria:
        raise ValueError("criteria must be a non-empty object of criterion -> weight.")
    clean: dict[str, float] = {}
    for k, v in criteria.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"Weight for '{k}' must be numeric.")
        if float(v) <= 0:
            raise ValueError(f"Weight for '{k}' must be > 0.")
        clean[str(k)] = float(v)
    total = sum(clean.values())
    return {k: v / total for k, v in clean.items()}


def _detect_scale(scores: dict[str, dict[str, Any]], explicit: float | None) -> float:
    if explicit is not None and explicit > 0:
        return float(explicit)
    vals = [
        float(v)
        for row in scores.values()
        if isinstance(row, dict)
        for v in row.values()
        if not isinstance(v, bool) and isinstance(v, (int, float))
    ]
    if not vals:
        return 100.0
    max_val = max(vals)
    if max_val <= 1.0:
        return 1.0
    if max_val <= 5.0:
        return 5.0
    if max_val <= 10.0:
        return 10.0
    return max(100.0, max_val)


def extract_tradeoff_elements(messages: list[Any]) -> dict[str, Any]:
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list.")
    options: dict[str, dict[str, Any]] = {}
    criteria_seen: set[str] = set()
    stances: list[dict[str, str]] = []
    current_opt: str | None = None

    for idx, entry in enumerate(messages, start=1):
        if isinstance(entry, dict):
            speaker = str(entry.get("speaker") or entry.get("role") or f"Speaker{idx}").strip()
            text = str(entry.get("text") or entry.get("content") or "").strip()
        else:
            speaker = f"Speaker{idx}"
            text = str(entry).strip()
        if not text:
            continue

        lowered = text.lower()
        for cname, hints in _CRITERIA_HINTS.items():
            if any(h in lowered for h in hints):
                criteria_seen.add(cname)

        opt_match = _OPT_RE.match(text)
        if opt_match:
            opt_name = opt_match.group(1).strip()
            body = opt_match.group(2).strip()
            current_opt = opt_name
            options.setdefault(opt_name, {"option": opt_name, "summary": body, "pros": [], "cons": []})
        else:
            opt_name = current_opt
            for candidate in options:
                if candidate.lower() in lowered:
                    opt_name = candidate
                    break
            body = text

        if opt_name and opt_name in options:
            if _PRO_RE.search(body):
                options[opt_name]["pros"].append(body[:120])
            if _CON_RE.search(body):
                options[opt_name]["cons"].append(body[:120])
            if _SUPPORT_RE.search(text):
                stances.append({"speaker": speaker, "option": opt_name, "stance": "support"})
            elif _OPPOSE_RE.search(text):
                stances.append({"speaker": speaker, "option": opt_name, "stance": "oppose"})

    return {
        "option_count": len(options),
        "options": list(options.values()),
        "detected_criteria": sorted(criteria_seen),
        "stance_count": len(stances),
        "stances": stances,
    }


def score_decision_matrix(
    criteria: dict[str, Any],
    scores: dict[str, dict[str, Any]],
    scale_max: float | None = None,
) -> dict[str, Any]:
    weights = _normalize_weights(criteria)
    if not isinstance(scores, dict) or len(scores) < 2:
        raise ValueError("scores must contain at least 2 options.")
    scale = _detect_scale(scores, scale_max)
    ranked: list[dict[str, Any]] = []
    for opt, row in scores.items():
        if not isinstance(row, dict):
            raise ValueError(f"scores['{opt}'] must be an object.")
        total = 0.0
        breakdown: dict[str, float] = {}
        for cname, w in weights.items():
            raw = row.get(cname, 0.0)
            num = 0.0 if (isinstance(raw, bool) or not isinstance(raw, (int, float))) else float(raw)
            norm = max(0.0, min(100.0, (num / scale) * 100.0))
            contrib = norm * w
            breakdown[cname] = round(contrib, 2)
            total += contrib
        ranked.append({"option": str(opt), "weighted_score": round(total, 2), "contributions": breakdown})

    ranked.sort(key=lambda r: (-r["weighted_score"], r["option"]))
    margin = round(ranked[0]["weighted_score"] - ranked[1]["weighted_score"], 2)
    return {
        "scale_max": scale,
        "normalized_weights": {k: round(v, 4) for k, v in weights.items()},
        "winner": ranked[0]["option"],
        "runner_up": ranked[1]["option"],
        "margin": margin,
        "is_tie": margin == 0.0,
        "ranking": ranked,
    }


def compute_consensus_index(stances: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(stances, list) or not stances:
        raise ValueError("stances must be a non-empty list.")
    by_opt: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"support": [], "oppose": [], "neutral": []})
    for idx, raw in enumerate(stances, start=1):
        if not isinstance(raw, dict):
            continue
        speaker = str(raw.get("speaker") or f"Voter{idx}").strip()
        option = str(raw.get("option") or "").strip()
        val = raw.get("stance")
        if not option:
            continue
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            label = "support" if val > 0 else ("oppose" if val < 0 else "neutral")
        else:
            s = str(val or "").strip().lower()
            label = "support" if s in {"support", "yes", "pro", "+1", "支持"} else ("oppose" if s in {"oppose", "no", "con", "-1", "反对"} else "neutral")
        by_opt[option][label].append(speaker)

    if not by_opt:
        raise ValueError("No valid option stances found.")
    summaries: list[dict[str, Any]] = []
    for opt, buckets in by_opt.items():
        sup, opp, neu = len(buckets["support"]), len(buckets["oppose"]), len(buckets["neutral"])
        total = sup + opp + neu
        net = sup - opp
        agreement = abs(net) / total if total else 0.0
        polarization = (min(sup, opp) * 2.0 / total) if total else 0.0
        summaries.append({
            "option": opt, "support": sup, "oppose": opp, "neutral": neu, "net_votes": net,
            "agreement_ratio": round(agreement, 4), "polarization": round(polarization, 4),
            "dissenters": sorted(buckets["oppose"]),
        })
    summaries.sort(key=lambda s: (-s["net_votes"], -s["agreement_ratio"], s["option"]))
    top = summaries[0]
    status = "strong_consensus" if top["agreement_ratio"] >= 0.75 and top["oppose"] == 0 else ("moderate_consensus" if top["agreement_ratio"] >= 0.5 else "contested")
    return {"top_option": top["option"], "consensus_index": top["agreement_ratio"], "status": status, "options": summaries}


def analyze_weight_sensitivity(
    criteria: dict[str, Any],
    scores: dict[str, dict[str, Any]],
    delta: float = 0.35,
) -> dict[str, Any]:
    base = score_decision_matrix(criteria, scores)
    base_weights = _normalize_weights(criteria)
    base_winner = base["winner"]
    step = max(0.05, min(0.9, float(delta)))
    flips: list[dict[str, Any]] = []
    tested = 0

    for cname in base_weights:
        for direction, factor in (("up", 1.0 + step), ("down", max(0.05, 1.0 - step))):
            perturbed = dict(base_weights)
            perturbed[cname] = base_weights[cname] * factor
            res = score_decision_matrix(perturbed, scores, scale_max=base["scale_max"])
            tested += 1
            if res["winner"] != base_winner:
                flips.append({
                    "criterion": cname, "direction": direction, "delta": step,
                    "new_winner": res["winner"], "new_margin": res["margin"],
                    "perturbed_weight": res["normalized_weights"][cname],
                })

    pivotal = flips[0]["criterion"] if flips else None
    return {
        "base_winner": base_winner,
        "base_margin": base["margin"],
        "scenarios_tested": tested,
        "flip_count": len(flips),
        "is_robust": len(flips) == 0,
        "pivotal_criterion": pivotal,
        "flips": flips,
    }


def render_decision_matrix_report(
    criteria: dict[str, Any],
    scores: dict[str, dict[str, Any]],
    stances: list[dict[str, Any]] | None = None,
    delta: float = 0.35,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    matrix = score_decision_matrix(criteria, scores)
    sens = analyze_weight_sensitivity(criteria, scores, delta=delta)
    cons = compute_consensus_index(stances) if stances else None
    payload = {"matrix": matrix, "sensitivity": sens, "consensus": cons}
    if fmt == "json":
        return {"format": "json", "report": payload}

    lines = [
        "# Decision Matrix Report",
        "",
        f"- **Winner**: {matrix['winner']} (margin {matrix['margin']} pts over {matrix['runner_up']})",
        f"- **Robustness**: {'robust' if sens['is_robust'] else 'sensitive'} ({sens['flip_count']} rank flips tested across {sens['scenarios_tested']} scenarios)",
        "",
        "## Weighted Ranking",
        "",
        "| Rank | Option | Score |",
        "| --- | --- | --- |",
    ]
    for i, r in enumerate(matrix["ranking"], start=1):
        lines.append(f"| {i} | {r['option']} | {r['weighted_score']} |")
    if cons:
        lines.extend(["", "## Consensus", "", f"- **Top Option**: {cons['top_option']} (index {cons['consensus_index']}, {cons['status']})"])
    if sens["flips"]:
        lines.extend(["", "## Sensitivity Flips", ""])
        for f in sens["flips"]:
            lines.append(f"- `{f['criterion']}` ({f['direction']}): flips winner to **{f['new_winner']}**")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_tradeoff_elements":
            res = extract_tradeoff_elements(params.get("messages", []))
        elif name == "score_decision_matrix":
            res = score_decision_matrix(params.get("criteria", {}), params.get("scores", {}), params.get("scale_max"))
        elif name == "compute_consensus_index":
            res = compute_consensus_index(params.get("stances", []))
        elif name == "analyze_weight_sensitivity":
            res = analyze_weight_sensitivity(params.get("criteria", {}), params.get("scores", {}), float(params.get("delta", 0.35)))
        elif name == "render_decision_matrix_report":
            res = render_decision_matrix_report(
                params.get("criteria", {}), params.get("scores", {}), params.get("stances"),
                float(params.get("delta", 0.35)), params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Decision Matrix Chat CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
