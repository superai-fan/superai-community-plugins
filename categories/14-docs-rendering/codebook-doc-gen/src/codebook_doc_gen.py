"""Dataset Schema & Data Dictionary Compiler (数据集字典与字段说明书编译器).

Pure Python 3.12 standard-library plugin providing:
- CSV and JSONL sample loading with automatic field-type inference
- Null-rate, cardinality, and numeric quantile (min/p50/p90/max) profiling
- PII-risk heuristics with safe masking of displayed sample values
- Bilingual EN/ZH data dictionary rendering in Markdown and zero-CDN HTML
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-codebook-doc-gen"

_EMAIL_PAT = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
_PHONE_PAT = r"^\+?\d[\d\s()-]{6,18}\d$"
_DATE_PAT = r"^\d{4}-\d{2}-\d{2}$"
_DATETIME_PAT = r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$"
_IPV4_PAT = r"^(?:\d{1,3}\.){3}\d{1,3}$"

_NAME_HINTS: list[tuple[str, str, str]] = [
    ("email", "high", "Hash or mask email local-part before sharing."),
    ("e_mail", "high", "Hash or mask email local-part before sharing."),
    ("phone", "high", "Redact phone digits or tokenize with a vault."),
    ("mobile", "high", "Redact phone digits or tokenize with a vault."),
    ("tel", "medium", "Verify whether column contains personal telephone numbers."),
    ("ssn", "high", "Never expose government IDs in documentation samples."),
    ("passport", "high", "Restrict access and tokenize government identifiers."),
    ("id_card", "high", "Restrict access and tokenize government identifiers."),
    ("full_name", "medium", "Consider pseudonymizing personal names."),
    ("address", "medium", "Truncate street-level address details if sensitive."),
    ("ip_addr", "medium", "Mask last octet or hash client IP addresses."),
    ("client_ip", "medium", "Mask last octet or hash client IP addresses."),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "infer_codebook",
        "description": "Infer column types, null rates, cardinality, quantiles, and PII risks from CSV/JSONL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string", "description": "CSV or JSONL sample dataset text."},
                "source_format": {"type": "string", "enum": ["csv", "jsonl"], "default": "csv"},
                "descriptions": {"type": "object", "description": "Optional column -> description mapping."},
            },
            "required": ["data"],
        },
    },
    {
        "name": "detect_pii_risks",
        "description": "Audit dataset columns for potential PII exposure and masking actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "source_format": {"type": "string", "enum": ["csv", "jsonl"], "default": "csv"},
            },
            "required": ["data"],
        },
    },
    {
        "name": "render_codebook_markdown",
        "description": "Render a bilingual EN/ZH data dictionary as Markdown tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "source_format": {"type": "string", "enum": ["csv", "jsonl"], "default": "csv"},
                "title": {"type": "string", "default": "Dataset Codebook / 数据集字典"},
                "descriptions": {"type": "object"},
            },
            "required": ["data"],
        },
    },
    {
        "name": "render_codebook_html",
        "description": "Render a zero-CDN self-contained HTML data dictionary document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "source_format": {"type": "string", "enum": ["csv", "jsonl"], "default": "csv"},
                "title": {"type": "string", "default": "Dataset Codebook / 数据集字典"},
                "descriptions": {"type": "object"},
            },
            "required": ["data"],
        },
    },
]


def _load_samples(data: str, source_format: str) -> tuple[list[str], list[dict[str, Any]]]:
    if not isinstance(data, str) or not data.strip():
        raise ValueError("data must be a non-empty string")
    fmt = source_format.lower().strip()
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(data.strip()))
        cols = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader if any(str(v or "").strip() for v in r.values())]
        if not cols or not rows:
            raise ValueError("CSV must contain headers and at least one row")
        return cols, rows
    if fmt == "jsonl":
        rows = []
        cols: list[str] = []
        for line in data.splitlines():
            s = line.strip()
            if not s:
                continue
            obj = json.loads(s)
            if not isinstance(obj, dict):
                raise ValueError("Each JSONL line must be a JSON object")
            for k in obj.keys():
                ks = str(k)
                if ks not in cols:
                    cols.append(ks)
            rows.append({str(k): v for k, v in obj.items()})
        if not cols or not rows:
            raise ValueError("JSONL must contain at least one object")
        return cols, rows
    raise ValueError(f"Unsupported source_format: {source_format}")


def _is_null(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and val.strip().lower() in ("", "null", "none", "na", "n/a"):
        return True
    return False


def _infer_col_type(values: list[Any]) -> str:
    if not values:
        return "empty"
    if all(isinstance(v, bool) or str(v).strip().lower() in ("true", "false") for v in values):
        return "boolean"
    strs = [str(v).strip() for v in values]
    if all(re.fullmatch(r"-?\d+", s) for s in strs):
        return "integer"
    if all(re.fullmatch(r"-?\d+(?:\.\d+)?", s) for s in strs):
        return "float"
    if all(re.fullmatch(_DATE_PAT, s) for s in strs):
        return "date"
    if all(re.fullmatch(_DATETIME_PAT, s) for s in strs):
        return "datetime"
    if all(re.fullmatch(_EMAIL_PAT, s) for s in strs):
        return "email"
    return "string"


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _detect_col_pii(col_name: str, non_null_strs: list[str]) -> dict[str, Any]:
    low = col_name.lower()
    reasons: list[str] = []
    level = "none"
    advice = ""

    for hint, h_level, h_advice in _NAME_HINTS:
        if hint in low:
            reasons.append(f"name_hint:{hint}")
            if h_level == "high" or level == "none":
                level = h_level
                advice = h_advice

    if non_null_strs:
        if any(re.fullmatch(_EMAIL_PAT, s) for s in non_null_strs):
            reasons.append("value_pattern:email")
            level = "high"
            advice = advice or "Hash or mask email local-part before sharing."
        if any(
            not re.fullmatch(_DATE_PAT, s)
            and re.fullmatch(_PHONE_PAT, s)
            and sum(c.isdigit() for c in s) >= 7
            and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s)
            and (s.startswith("+") or "(" in s or sum(c.isdigit() for c in s) >= 9)
            for s in non_null_strs
        ):
            reasons.append("value_pattern:phone")
            level = "high"
            advice = advice or "Redact phone digits or tokenize with a vault."
        if any(re.fullmatch(_IPV4_PAT, s) for s in non_null_strs):
            reasons.append("value_pattern:ipv4")
            if level == "none":
                level = "medium"
            advice = advice or "Mask last octet or hash client IP addresses."

    return {
        "pii_risk": level,
        "reasons": sorted(set(reasons)),
        "recommendation": advice,
    }


def _mask_sample(val: str, pii_risk: str) -> str:
    if pii_risk == "none":
        return val[:32]
    if "@" in val:
        _, _, dom = val.partition("@")
        return f"***@{dom}"
    if len(val) <= 4:
        return "****"
    return f"{val[:2]}***{val[-2:]}"


def infer_codebook(
    data: str,
    source_format: str = "csv",
    descriptions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Infer types, null rates, cardinality, quantiles, and PII risks from samples."""
    cols, rows = _load_samples(data, source_format)
    n_rows = len(rows)
    desc_map = {str(k): str(v) for k, v in (descriptions or {}).items()}
    fields: list[dict[str, Any]] = []
    pii_count = 0

    for col in cols:
        raw_vals = [r.get(col) for r in rows]
        non_null = [v for v in raw_vals if not _is_null(v)]
        non_null_strs = [str(v).strip() for v in non_null]
        null_count = n_rows - len(non_null)
        unique_count = len(set(non_null_strs))
        col_type = _infer_col_type(non_null)
        pii_info = _detect_col_pii(col, non_null_strs)
        if pii_info["pii_risk"] != "none":
            pii_count += 1

        quantiles: dict[str, float] | None = None
        if col_type in ("integer", "float") and non_null_strs:
            nums = sorted(float(s) for s in non_null_strs)
            quantiles = {
                "min": round(nums[0], 4),
                "p50": round(_percentile(nums, 50), 4),
                "p90": round(_percentile(nums, 90), 4),
                "max": round(nums[-1], 4),
            }

        samples = [_mask_sample(s, pii_info["pii_risk"]) for s in list(dict.fromkeys(non_null_strs))[:3]]
        fields.append(
            {
                "name": col,
                "type": col_type,
                "null_count": null_count,
                "null_rate_pct": round(null_count / n_rows * 100.0, 2),
                "unique_count": unique_count,
                "quantiles": quantiles,
                "pii_risk": pii_info["pii_risk"],
                "pii_reasons": pii_info["reasons"],
                "pii_recommendation": pii_info["recommendation"],
                "samples": samples,
                "description": desc_map.get(col, ""),
            }
        )

    return {
        "row_count": n_rows,
        "column_count": len(cols),
        "pii_flagged_count": pii_count,
        "source_format": source_format.lower().strip(),
        "fields": fields,
    }


def detect_pii_risks(data: str, source_format: str = "csv") -> dict[str, Any]:
    """Audit dataset columns for potential PII exposure and masking actions."""
    book = infer_codebook(data, source_format=source_format)
    flagged = [
        {
            "column": f["name"],
            "risk_level": f["pii_risk"],
            "reasons": f["pii_reasons"],
            "recommendation": f["pii_recommendation"],
        }
        for f in book["fields"]
        if f["pii_risk"] != "none"
    ]
    return {
        "column_count": book["column_count"],
        "flagged_count": len(flagged),
        "has_high_risk": any(x["risk_level"] == "high" for x in flagged),
        "flagged": flagged,
    }


def render_codebook_markdown(
    data: str,
    source_format: str = "csv",
    title: str = "Dataset Codebook / 数据集字典",
    descriptions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Render a bilingual EN/ZH data dictionary as Markdown tables."""
    book = infer_codebook(data, source_format=source_format, descriptions=descriptions)
    lines = [
        f"# {title}",
        "",
        f"- **Rows / 样本行数:** `{book['row_count']}` | **Columns / 字段数:** `{book['column_count']}` | **PII Flagged / 隐私提示:** `{book['pii_flagged_count']}`",
        "",
        "| Field / 字段 | Type / 类型 | Null % | Unique | Quantiles (min/p50/p90/max) | PII Risk | Samples | Description / 说明 |",
        "| --- | --- | ---: | ---: | --- | --- | --- | --- |",
    ]
    for f in book["fields"]:
        q = f["quantiles"]
        q_str = f"{q['min']:g} / {q['p50']:g} / {q['p90']:g} / {q['max']:g}" if q else "-"
        smp = ", ".join(f"`{s}`" for s in f["samples"]) or "-"
        desc = f["description"].replace("|", "/") or "-"
        lines.append(
            f"| `{f['name']}` | `{f['type']}` | {f['null_rate_pct']:.1f}% | {f['unique_count']} | {q_str} | `{f['pii_risk'].upper()}` | {smp} | {desc} |"
        )
    return {"column_count": book["column_count"], "pii_flagged_count": book["pii_flagged_count"], "markdown": "\n".join(lines)}


def render_codebook_html(
    data: str,
    source_format: str = "csv",
    title: str = "Dataset Codebook / 数据集字典",
    descriptions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML data dictionary document."""
    book = infer_codebook(data, source_format=source_format, descriptions=descriptions)
    safe_title = html.escape(title)
    rows_html: list[str] = []
    for f in book["fields"]:
        q = f["quantiles"]
        q_str = f"{q['min']:g} / {q['p50']:g} / {q['p90']:g} / {q['max']:g}" if q else "-"
        smp = ", ".join(f"<code>{html.escape(s)}</code>" for s in f["samples"]) or "-"
        rows_html.append(
            "<tr>"
            f"<td><code>{html.escape(f['name'])}</code></td>"
            f'<td><span class="tbadge">{html.escape(f["type"])}</span></td>'
            f'<td class="num">{f["null_rate_pct"]:.1f}%</td>'
            f'<td class="num">{f["unique_count"]}</td>'
            f"<td>{html.escape(q_str)}</td>"
            f'<td><span class="pbadge p-{html.escape(f["pii_risk"])}">{html.escape(f["pii_risk"].upper())}</span></td>'
            f"<td>{smp}</td>"
            f"<td>{html.escape(f['description'] or '-')}</td>"
            "</tr>"
        )

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 26px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 1080px; margin: 0 auto; }
    h1 { margin: 0 0 12px 0; font-size: 1.55rem; }
    .kpis { display: flex; gap: 12px; margin-bottom: 16px; }
    .kpi { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 14px; font-size: 0.9rem; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.86rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }
    th { background: #163a5f; color: #ffffff; }
    .num { text-align: right; font-variant-numeric: tabular-nums; }
    .tbadge { background: #e0f2fe; color: #075985; padding: 2px 6px; border-radius: 4px; font-size: 0.74rem; font-weight: 700; }
    .pbadge { padding: 2px 6px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; color: #ffffff; }
    .p-high { background: #b91c1c; }
    .p-medium { background: #b45309; }
    .p-none { background: #15803d; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        '<div class="kpis">'
        f'<div class="kpi">Rows: <strong>{book["row_count"]}</strong></div>'
        f'<div class="kpi">Columns: <strong>{book["column_count"]}</strong></div>'
        f'<div class="kpi">PII Flagged: <strong>{book["pii_flagged_count"]}</strong></div>'
        "</div>"
        "<table><thead><tr><th>Field</th><th>Type</th><th class=\"num\">Null %</th><th class=\"num\">Unique</th><th>Quantiles</th><th>PII</th><th>Samples</th><th>Description</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></div></body></html>"
    )
    return {"column_count": book["column_count"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "infer_codebook":
        return infer_codebook(
            data=args.get("data", ""),
            source_format=args.get("source_format", "csv"),
            descriptions=args.get("descriptions"),
        )
    if name == "detect_pii_risks":
        return detect_pii_risks(data=args.get("data", ""), source_format=args.get("source_format", "csv"))
    if name == "render_codebook_markdown":
        return render_codebook_markdown(
            data=args.get("data", ""),
            source_format=args.get("source_format", "csv"),
            title=args.get("title", "Dataset Codebook / 数据集字典"),
            descriptions=args.get("descriptions"),
        )
    if name == "render_codebook_html":
        return render_codebook_html(
            data=args.get("data", ""),
            source_format=args.get("source_format", "csv"),
            title=args.get("title", "Dataset Codebook / 数据集字典"),
            descriptions=args.get("descriptions"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Dataset Schema & Data Dictionary Compiler CLI")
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
