"""Weighted Trade-off & RFC Decision Matrix (加权技术选型与决策矩阵渲染器).

Pure Python 3.12 standard-library plugin providing:
- Weight normalization and multi-option weighted scoring
- Margin-of-victory / tie diagnostics
- Weight-perturbation sensitivity analysis for rank stability
- RFC-ready Markdown and zero-CDN self-contained HTML decision scorecards
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-decision-matrix-md"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_decision_matrix",
        "description": "Compute normalized weighted scores, rankings, and margins for competing options.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "criteria": {"type": "array", "items": {"type": "object"}},
                "options": {"type": "array", "items": {"type": "object"}},
                "max_score": {"type": "number", "default": 5.0},
            },
            "required": ["criteria", "options"],
        },
    },
    {
        "name": "run_sensitivity_check",
        "description": "Perturb criterion weights to assess winner stability and rank-flip triggers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "criteria": {"type": "array", "items": {"type": "object"}},
                "options": {"type": "array", "items": {"type": "object"}},
                "perturbation": {"type": "number", "default": 0.25},
                "max_score": {"type": "number", "default": 5.0},
            },
            "required": ["criteria", "options"],
        },
    },
    {
        "name": "render_decision_markdown",
        "description": "Render a weighted trade-off matrix and sensitivity summary as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "criteria": {"type": "array", "items": {"type": "object"}},
                "options": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Decision Matrix"},
                "max_score": {"type": "number", "default": 5.0},
            },
            "required": ["criteria", "options"],
        },
    },
    {
        "name": "render_decision_html",
        "description": "Render a zero-CDN self-contained HTML decision matrix scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "criteria": {"type": "array", "items": {"type": "object"}},
                "options": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Decision Matrix"},
                "max_score": {"type": "number", "default": 5.0},
            },
            "required": ["criteria", "options"],
        },
    },
]


def _normalize_criteria(criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("criteria must be a non-empty list")
    raw_weights: list[float] = []
    parsed: list[dict[str, Any]] = []
    for c in criteria:
        name = str(c.get("name", "")).strip()
        if not name:
            raise ValueError("Each criterion must have a non-empty 'name'")
        w = float(c.get("weight", 1.0))
        if w < 0:
            raise ValueError(f"Negative weight not allowed for '{name}'")
        raw_weights.append(w)
        parsed.append({"name": name, "raw_weight": w})
    total = sum(raw_weights)
    if total <= 0:
        raise ValueError("Sum of criterion weights must be positive")
    for item in parsed:
        item["norm_weight"] = item["raw_weight"] / total
        item["weight_pct"] = round(item["norm_weight"] * 100.0, 2)
    return parsed


def _evaluate_with_weights(
    crit_names: list[str],
    norm_weights: list[float],
    options: list[dict[str, Any]],
    max_score: float,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for opt in options:
        oname = str(opt.get("name", "")).strip()
        if not oname:
            raise ValueError("Each option must have a non-empty 'name'")
        score_map = opt.get("scores") or {}
        weighted_sum = 0.0
        breakdown: dict[str, float] = {}
        raw_scores: dict[str, float] = {}
        for cname, nw in zip(crit_names, norm_weights):
            sv = float(score_map.get(cname, 0.0))
            if sv < 0 or sv > max_score:
                raise ValueError(f"Score {sv} for '{oname}/{cname}' out of range [0, {max_score}]")
            contrib = (sv / max_score) * 100.0 * nw
            weighted_sum += contrib
            raw_scores[cname] = sv
            breakdown[cname] = round(contrib, 2)
        results.append(
            {
                "name": oname,
                "total_score": round(weighted_sum, 2),
                "raw_scores": raw_scores,
                "contributions": breakdown,
            }
        )
    results.sort(key=lambda r: r["total_score"], reverse=True)
    for idx, row in enumerate(results, start=1):
        row["rank"] = idx
    return results


def score_decision_matrix(
    criteria: list[dict[str, Any]],
    options: list[dict[str, Any]],
    max_score: float = 5.0,
) -> dict[str, Any]:
    """Normalize criterion weights, score options, and compute winning margins."""
    if not isinstance(options, list) or not options:
        raise ValueError("options must be a non-empty list")
    if max_score <= 0:
        raise ValueError("max_score must be positive")

    norm_crit = _normalize_criteria(criteria)
    crit_names = [c["name"] for c in norm_crit]
    norm_weights = [c["norm_weight"] for c in norm_crit]
    ranked = _evaluate_with_weights(crit_names, norm_weights, options, max_score)

    winner = ranked[0]["name"]
    margin = round(ranked[0]["total_score"] - ranked[1]["total_score"], 2) if len(ranked) > 1 else ranked[0]["total_score"]
    is_close = len(ranked) > 1 and margin < 5.0

    return {
        "winner": winner,
        "margin": margin,
        "close_decision": is_close,
        "max_score": max_score,
        "criteria": norm_crit,
        "ranked_options": ranked,
    }


def run_sensitivity_check(
    criteria: list[dict[str, Any]],
    options: list[dict[str, Any]],
    perturbation: float = 0.25,
    max_score: float = 5.0,
) -> dict[str, Any]:
    """Perturb each criterion weight by +/- perturbation to test winner stability."""
    if not (0.0 < perturbation < 1.0):
        raise ValueError("perturbation must be between 0.0 and 1.0")
    base = score_decision_matrix(criteria, options, max_score=max_score)
    base_winner = base["winner"]
    crit_names = [c["name"] for c in base["criteria"]]
    base_weights = [c["norm_weight"] for c in base["criteria"]]

    trials = 0
    winner_kept = 0
    flips: list[dict[str, Any]] = []

    for i, cname in enumerate(crit_names):
        for direction, factor in (("down", 1.0 - perturbation), ("up", 1.0 + perturbation)):
            mod_w = list(base_weights)
            mod_w[i] = max(0.0, mod_w[i] * factor)
            tot = sum(mod_w)
            if tot <= 0:
                continue
            mod_norm = [w / tot for w in mod_w]
            ranked = _evaluate_with_weights(crit_names, mod_norm, options, max_score)
            trials += 1
            if ranked[0]["name"] == base_winner:
                winner_kept += 1
            else:
                flips.append(
                    {
                        "criterion": cname,
                        "direction": direction,
                        "new_winner": ranked[0]["name"],
                        "new_score": ranked[0]["total_score"],
                        "baseline_winner_score": next(r["total_score"] for r in ranked if r["name"] == base_winner),
                    }
                )

    stability_pct = round((winner_kept / trials) * 100.0, 1) if trials else 100.0
    fragile_criteria = sorted({f["criterion"] for f in flips})
    return {
        "baseline_winner": base_winner,
        "trials": trials,
        "winner_kept": winner_kept,
        "stability_pct": stability_pct,
        "stable": len(flips) == 0,
        "fragile_criteria": fragile_criteria,
        "flips": flips,
    }


def render_decision_markdown(
    criteria: list[dict[str, Any]],
    options: list[dict[str, Any]],
    title: str = "Decision Matrix",
    max_score: float = 5.0,
) -> dict[str, Any]:
    """Render an RFC-ready Markdown weighted decision matrix and sensitivity note."""
    scored = score_decision_matrix(criteria, options, max_score=max_score)
    sens = run_sensitivity_check(criteria, options, max_score=max_score)
    crit_list = scored["criteria"]

    header = "| Option | " + " | ".join(f"{c['name']} ({c['weight_pct']}%)" for c in crit_list) + " | Total | Rank |"
    sep = "| --- | " + " | ".join("---:" for _ in crit_list) + " | ---: | ---: |"
    lines = [
        f"# {title}",
        "",
        f"- **Winner:** `{scored['winner']}` (margin: `{scored['margin']}` pts)",
        f"- **Sensitivity Stability:** `{sens['stability_pct']}%` ({'STABLE' if sens['stable'] else 'FRAGILE'})",
        "",
        header,
        sep,
    ]
    for opt in scored["ranked_options"]:
        vals = " | ".join(f"{opt['raw_scores'][c['name']]:g}" for c in crit_list)
        lines.append(f"| **{opt['name']}** | {vals} | **{opt['total_score']:.2f}** | #{opt['rank']} |")

    if sens["flips"]:
        lines.extend(["", "## Sensitivity Flips", ""])
        for f in sens["flips"]:
            lines.append(f"- `{f['criterion']}` ({f['direction']}) -> winner shifts to **{f['new_winner']}**")

    return {"winner": scored["winner"], "stability_pct": sens["stability_pct"], "markdown": "\n".join(lines)}


def _cell_bg(score: float, max_score: float) -> str:
    ratio = score / max_score if max_score > 0 else 0.0
    if ratio >= 0.8:
        return "#dcfce7"
    if ratio >= 0.5:
        return "#fef9c3"
    return "#fee2e2"


def render_decision_html(
    criteria: list[dict[str, Any]],
    options: list[dict[str, Any]],
    title: str = "Decision Matrix",
    max_score: float = 5.0,
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML decision matrix scorecard."""
    scored = score_decision_matrix(criteria, options, max_score=max_score)
    sens = run_sensitivity_check(criteria, options, max_score=max_score)
    crit_list = scored["criteria"]
    safe_title = html.escape(title)

    head = "<th>Option</th>" + "".join(
        f"<th class=\"num\">{html.escape(c['name'])}<div class=\"wt\">{c['weight_pct']}%</div></th>" for c in crit_list
    ) + "<th class=\"num\">Total</th><th>Rank</th>"

    rows_html: list[str] = []
    for opt in scored["ranked_options"]:
        score_tds = "".join(
            f'<td class="num" style="background:{_cell_bg(opt["raw_scores"][c["name"]], max_score)}">{opt["raw_scores"][c["name"]]:g}</td>'
            for c in crit_list
        )
        rows_html.append(
            "<tr>"
            f"<td><strong>{html.escape(opt['name'])}</strong></td>"
            f"{score_tds}"
            f'<td class="num"><strong>{opt["total_score"]:.2f}</strong></td>'
            f'<td><span class="rank">#{opt["rank"]}</span></td>'
            "</tr>"
        )

    bars_html = "".join(
        f'<div class="bar-row"><div>{html.escape(opt["name"])}</div>'
        f'<div class="track"><div class="fill" style="width:{max(2.0, opt["total_score"]):.1f}%"></div></div>'
        f'<div class="num">{opt["total_score"]:.2f}</div></div>'
        for opt in scored["ranked_options"]
    )
    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 920px; margin: 0 auto; }
    h1 { margin: 0 0 10px 0; font-size: 1.6rem; }
    .meta { display: flex; gap: 12px; margin-bottom: 18px; font-size: 0.9rem; }
    .pill { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.9rem; margin-bottom: 20px; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
    th { background: #163a5f; color: #ffffff; }
    th .wt { font-size: 0.74rem; color: #cbd5e1; font-weight: 400; }
    .num { text-align: right; font-variant-numeric: tabular-nums; }
    .rank { background: #163a5f; color: #ffffff; padding: 2px 7px; border-radius: 4px; font-size: 0.76rem; font-weight: 700; }
    .bar-row { display: grid; grid-template-columns: 160px 1fr 70px; gap: 10px; align-items: center; margin: 8px 0; font-size: 0.9rem; }
    .track { background: #e2e8f0; border-radius: 4px; height: 14px; overflow: hidden; }
    .fill { background: #2563eb; height: 100%; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        f'<div class="meta"><div class="pill">Winner: <strong>{html.escape(scored["winner"])}</strong></div>'
        f'<div class="pill">Margin: <strong>{scored["margin"]}</strong> pts</div>'
        f'<div class="pill">Stability: <strong>{sens["stability_pct"]}%</strong></div></div>'
        f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows_html)}</tbody></table>"
        f"<h2>Weighted Ranking</h2>{bars_html}</div></body></html>"
    )
    return {"winner": scored["winner"], "stability_pct": sens["stability_pct"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "score_decision_matrix":
        return score_decision_matrix(
            criteria=args.get("criteria", []),
            options=args.get("options", []),
            max_score=float(args.get("max_score", 5.0)),
        )
    if name == "run_sensitivity_check":
        return run_sensitivity_check(
            criteria=args.get("criteria", []),
            options=args.get("options", []),
            perturbation=float(args.get("perturbation", 0.25)),
            max_score=float(args.get("max_score", 5.0)),
        )
    if name == "render_decision_markdown":
        return render_decision_markdown(
            criteria=args.get("criteria", []),
            options=args.get("options", []),
            title=args.get("title", "Decision Matrix"),
            max_score=float(args.get("max_score", 5.0)),
        )
    if name == "render_decision_html":
        return render_decision_html(
            criteria=args.get("criteria", []),
            options=args.get("options", []),
            title=args.get("title", "Decision Matrix"),
            max_score=float(args.get("max_score", 5.0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Weighted Trade-off & RFC Decision Matrix CLI")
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
