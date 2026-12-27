"""API rate-limit tier policy validator, bilingual doc forge, and 429 backoff planner."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-api-rate-doc-gen"

_DEFAULT_HEADERS = [
    {"name": "RateLimit-Limit", "description_en": "Maximum quota in the current window.", "description_zh": "当前窗口最大配额。"},
    {"name": "RateLimit-Remaining", "description_en": "Remaining quota before throttling.", "description_zh": "触发限流前的剩余配额。"},
    {"name": "RateLimit-Reset", "description_en": "Seconds until the quota resets.", "description_zh": "配额重置倒计时（秒）。"},
    {"name": "Retry-After", "description_en": "Recommended wait seconds on HTTP 429.", "description_zh": "HTTP 429 建议等待秒数。"},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_rate_policy",
        "description": "Validate API rate-limit tier monotonicity, burst caps, and endpoint override rules.",
        "inputSchema": {
            "type": "object",
            "properties": {"policy": {"type": "object"}},
            "required": ["policy"],
        },
    },
    {
        "name": "render_rate_docs_markdown",
        "description": "Render bilingual EN/ZH Markdown rate-limit tier tables, headers, and 429 guidance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "lang": {"type": "string", "enum": ["en", "zh", "bilingual"]},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "render_rate_docs_html",
        "description": "Render a zero-CDN self-contained HTML rate-limit tier table with inline styles.",
        "inputSchema": {
            "type": "object",
            "properties": {"policy": {"type": "object"}},
            "required": ["policy"],
        },
    },
    {
        "name": "simulate_retry_schedule",
        "description": "Compute deterministic exponential backoff schedule for HTTP 429 retry handling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_retries": {"type": "integer"},
                "base_seconds": {"type": "number"},
                "max_seconds": {"type": "number"},
                "retry_after_sec": {"type": "number"},
            },
        },
    },
]


def _normalize_policy(policy: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be a dict")
    raw_tiers = policy.get("tiers")
    if not isinstance(raw_tiers, list) or not raw_tiers:
        raise ValueError("policy.tiers must be a non-empty list")
    tiers: list[dict[str, Any]] = []
    for idx, t in enumerate(raw_tiers):
        if not isinstance(t, dict):
            raise ValueError(f"tier at index {idx} must be a dict")
        tiers.append(
            {
                "name": str(t.get("name") or f"Tier {idx + 1}").strip(),
                "rpm": int(t.get("rpm", 0)),
                "tpm": int(t.get("tpm", 0)),
                "burst": int(t.get("burst", t.get("rpm", 0))),
                "concurrency": int(t.get("concurrency", 1)),
            }
        )
    overrides = policy.get("endpoints") or []
    headers = policy.get("headers") or _DEFAULT_HEADERS
    return {
        "title": str(policy.get("title") or "API Rate Limits").strip(),
        "tiers": tiers,
        "endpoints": overrides if isinstance(overrides, list) else [],
        "headers": headers if isinstance(headers, list) else _DEFAULT_HEADERS,
    }


def validate_rate_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Check tier monotonicity, non-negative values, and burst sanity."""
    norm = _normalize_policy(policy)
    issues: list[dict[str, str]] = []
    seen_names: set[str] = set()
    prev_rpm = -1
    prev_tpm = -1

    for t in norm["tiers"]:
        name = t["name"]
        if name.lower() in seen_names:
            issues.append({"severity": "error", "code": "duplicate_tier", "message": f"Duplicate tier '{name}'"})
        seen_names.add(name.lower())
        if t["rpm"] <= 0:
            issues.append({"severity": "error", "code": "invalid_rpm", "message": f"Tier '{name}' rpm must be > 0"})
        if t["tpm"] < 0:
            issues.append({"severity": "error", "code": "invalid_tpm", "message": f"Tier '{name}' tpm must be >= 0"})
        if t["burst"] < t["concurrency"]:
            issues.append({"severity": "warning", "code": "burst_lt_concurrency", "message": f"Tier '{name}' burst ({t['burst']}) < concurrency ({t['concurrency']})"})
        if t["rpm"] < prev_rpm:
            issues.append({"severity": "warning", "code": "non_monotonic_rpm", "message": f"Tier '{name}' rpm ({t['rpm']}) < previous tier ({prev_rpm})"})
        if t["tpm"] < prev_tpm:
            issues.append({"severity": "warning", "code": "non_monotonic_tpm", "message": f"Tier '{name}' tpm ({t['tpm']}) < previous tier ({prev_tpm})"})
        prev_rpm = max(prev_rpm, t["rpm"])
        prev_tpm = max(prev_tpm, t["tpm"])

    header_names = {str(h.get("name") or "").lower() for h in norm["headers"] if isinstance(h, dict)}
    if "retry-after" not in header_names:
        issues.append({"severity": "warning", "code": "missing_retry_after", "message": "Headers list omits 'Retry-After' for HTTP 429"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "tier_count": len(norm["tiers"]),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def render_rate_docs_markdown(policy: dict[str, Any], lang: str = "bilingual") -> dict[str, Any]:
    """Compile a declarative rate-limit policy into EN, ZH, or bilingual Markdown docs."""
    if lang not in ("en", "zh", "bilingual"):
        raise ValueError(f"Unsupported lang: {lang}")
    norm = _normalize_policy(policy)
    title = norm["title"] if lang != "zh" else f"{norm['title']}（限流与配额说明）"
    lines = [f"# {title}", ""]

    if lang == "zh":
        lines.extend(["| 档位 | RPM | TPM | 突发上限 | 并发 |", "| --- | ---: | ---: | ---: | ---: |"])
    elif lang == "en":
        lines.extend(["| Tier | RPM | TPM | Burst | Concurrency |", "| --- | ---: | ---: | ---: | ---: |"])
    else:
        lines.extend(["| Tier / 档位 | RPM | TPM | Burst / 突发 | Concurrency / 并发 |", "| --- | ---: | ---: | ---: | ---: |"])

    for t in norm["tiers"]:
        lines.append(f"| **{t['name']}** | {t['rpm']:,} | {t['tpm']:,} | {t['burst']:,} | {t['concurrency']} |")

    if norm["endpoints"]:
        lines.extend(["", "## Endpoint Overrides" if lang != "zh" else "## 端点覆写规则", ""])
        lines.extend(["| Endpoint | Method | Multiplier | Notes |", "| --- | :---: | ---: | --- |"])
        for ep in norm["endpoints"]:
            lines.append(
                f"| `{ep.get('path', '/')}` | `{ep.get('method', 'POST')}` | "
                f"{ep.get('cost_multiplier', 1)}x | {ep.get('notes', '-')} |"
            )

    lines.extend(["", "## Response Headers" if lang != "zh" else "## 限流响应头", ""])
    for h in norm["headers"]:
        if not isinstance(h, dict):
            continue
        desc_en = str(h.get("description_en") or h.get("description") or "")
        desc_zh = str(h.get("description_zh") or desc_en)
        desc = desc_zh if lang == "zh" else (desc_en if lang == "en" else f"{desc_en} / {desc_zh}")
        lines.append(f"- `{h.get('name', '')}`: {desc}")

    lines.extend(
        [
            "",
            "## HTTP 429 Handling" if lang != "zh" else "## HTTP 429 重试建议",
            "",
            "```json",
            json.dumps(
                {
                    "status": 429,
                    "error": {"code": "rate_limit_exceeded", "retryable": True},
                    "retry_after_seconds": 2,
                    "endpoint": "https://api.example.com/v1/resource",
                },
                indent=2,
            ),
            "```",
        ]
    )
    return {"lang": lang, "tier_count": len(norm["tiers"]), "markdown": "\n".join(lines) + "\n"}


def render_rate_docs_html(policy: dict[str, Any]) -> dict[str, Any]:
    """Emit a self-contained zero-CDN HTML rate-limit tier reference table."""
    norm = _normalize_policy(policy)
    esc = html.escape
    rows = []
    for t in norm["tiers"]:
        rows.append(
            f'<tr><th scope="row" style="text-align:left;padding:8px 12px;border-bottom:1px solid #e2e8f0">{esc(t["name"])}</th>'
            f'<td style="text-align:right;padding:8px 12px;border-bottom:1px solid #e2e8f0">{t["rpm"]:,}</td>'
            f'<td style="text-align:right;padding:8px 12px;border-bottom:1px solid #e2e8f0">{t["tpm"]:,}</td>'
            f'<td style="text-align:right;padding:8px 12px;border-bottom:1px solid #e2e8f0">{t["burst"]:,}</td>'
            f'<td style="text-align:right;padding:8px 12px;border-bottom:1px solid #e2e8f0">{t["concurrency"]}</td></tr>'
        )
    doc = (
        '<section style="font-family:system-ui,sans-serif;max-width:760px">'
        f'<h2 style="margin:0 0 10px 0;font-size:18px">{esc(norm["title"])}</h2>'
        '<table style="border-collapse:collapse;width:100%;font-size:13px">'
        '<thead><tr style="background:#f8fafc">'
        '<th scope="col" style="text-align:left;padding:8px 12px;border-bottom:2px solid #cbd5e1">Tier</th>'
        '<th scope="col" style="text-align:right;padding:8px 12px;border-bottom:2px solid #cbd5e1">RPM</th>'
        '<th scope="col" style="text-align:right;padding:8px 12px;border-bottom:2px solid #cbd5e1">TPM</th>'
        '<th scope="col" style="text-align:right;padding:8px 12px;border-bottom:2px solid #cbd5e1">Burst</th>'
        '<th scope="col" style="text-align:right;padding:8px 12px;border-bottom:2px solid #cbd5e1">Concurrency</th>'
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></section>"
    )
    return {"tier_count": len(norm["tiers"]), "html": doc}


def simulate_retry_schedule(
    max_retries: int = 4,
    base_seconds: float = 1.0,
    max_seconds: float = 30.0,
    retry_after_sec: float | None = None,
) -> dict[str, Any]:
    """Compute exponential backoff schedule honoring an optional Retry-After floor."""
    if max_retries < 0 or base_seconds <= 0 or max_seconds < base_seconds:
        raise ValueError("Invalid retry schedule parameters")
    attempts: list[dict[str, Any]] = []
    cumulative = 0.0
    for i in range(1, max_retries + 1):
        delay = min(max_seconds, base_seconds * (2 ** (i - 1)))
        if i == 1 and retry_after_sec is not None:
            delay = max(delay, float(retry_after_sec))
        cumulative += delay
        attempts.append(
            {
                "attempt": i,
                "wait_seconds": round(delay, 2),
                "cumulative_seconds": round(cumulative, 2),
            }
        )
    return {
        "max_retries": max_retries,
        "total_wait_seconds": round(cumulative, 2),
        "attempts": attempts,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "validate_rate_policy":
        return validate_rate_policy(args.get("policy"))
    if name == "render_rate_docs_markdown":
        return render_rate_docs_markdown(args.get("policy"), lang=str(args.get("lang", "bilingual")))
    if name == "render_rate_docs_html":
        return render_rate_docs_html(args.get("policy"))
    if name == "simulate_retry_schedule":
        return simulate_retry_schedule(
            max_retries=int(args.get("max_retries", 4)),
            base_seconds=float(args.get("base_seconds", 1.0)),
            max_seconds=float(args.get("max_seconds", 30.0)),
            retry_after_sec=args.get("retry_after_sec"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="API rate-limit docs generator CLI")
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
