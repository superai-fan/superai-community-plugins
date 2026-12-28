"""Pure-stdlib correlation and confusion matrix SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-matrix-plot"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "grid": "#e2e8f0",
        "diag": "#0f172a",
        "neg": (234, 88, 12),
        "mid": (248, 250, 252),
        "pos": (37, 99, 235),
        "seq_lo": (239, 246, 255),
        "seq_hi": (29, 78, 216),
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "grid": "#334155",
        "diag": "#fbbf24",
        "neg": (251, 146, 60),
        "mid": (30, 41, 59),
        "pos": (96, 165, 250),
        "seq_lo": (30, 41, 59),
        "seq_hi": (56, 189, 248),
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_confusion_metrics",
        "description": "Compute accuracy, macro/weighted precision, recall, F1, and per-class metrics from a square confusion matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array"},
                "matrix": {"type": "array"},
            },
            "required": ["labels", "matrix"],
        },
    },
    {
        "name": "compute_correlation_matrix",
        "description": "Compute pairwise Pearson correlation matrix from named numeric columns.",
        "inputSchema": {
            "type": "object",
            "properties": {"columns": {"type": "object"}},
            "required": ["columns"],
        },
    },
    {
        "name": "find_matrix_extremes",
        "description": "Return top-K off-diagonal cells ranked by absolute value or count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array"},
                "matrix": {"type": "array"},
                "top_k": {"type": "integer"},
                "by_abs": {"type": "boolean"},
            },
            "required": ["labels", "matrix"],
        },
    },
    {
        "name": "render_matrix_svg",
        "description": "Render an accessible dark/light correlation or confusion matrix SVG with marginals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array"},
                "matrix": {"type": "array"},
                "mode": {"type": "string", "enum": ["correlation", "confusion"]},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["labels", "matrix"],
        },
    },
    {
        "name": "export_matrix_markdown",
        "description": "Export a labeled square matrix as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array"},
                "matrix": {"type": "array"},
                "precision": {"type": "integer"},
            },
            "required": ["labels", "matrix"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    u = max(0.0, min(1.0, t))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * u)),
        int(round(c1[1] + (c2[1] - c1[1]) * u)),
        int(round(c1[2] + (c2[2] - c1[2]) * u)),
    )


def _rgb_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _contrast_text(rgb: tuple[int, int, int]) -> str:
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return "#0f172a" if lum > 142 else "#f8fafc"


def _validate_matrix(labels: list[Any], matrix: list[Any]) -> tuple[list[str], list[list[float]]]:
    if not isinstance(labels, list) or len(labels) < 2:
        raise ValueError("labels must contain at least 2 entries")
    norm_l = [str(x).strip() or f"C{i + 1}" for i, x in enumerate(labels)]
    n = len(norm_l)
    if not isinstance(matrix, list) or len(matrix) != n:
        raise ValueError(f"matrix must be a {n}x{n} square array")
    norm_m: list[list[float]] = []
    for i, row in enumerate(matrix):
        if not isinstance(row, list) or len(row) != n:
            raise ValueError(f"matrix[{i}] must have length {n}")
        vals = [float(v) for v in row]
        if not all(math.isfinite(x) for x in vals):
            raise ValueError(f"matrix[{i}] contains non-finite values")
        norm_m.append(vals)
    return norm_l, norm_m


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return 0.0
    return num / (dx * dy)


def compute_correlation_matrix(columns: dict[str, Any]) -> dict[str, Any]:
    """Compute pairwise Pearson correlation matrix from named numeric columns."""
    if not isinstance(columns, dict) or len(columns) < 2:
        raise ValueError("columns must be an object with at least 2 numeric series")
    labels = list(columns.keys())
    series: list[list[float]] = []
    length: int | None = None
    for k in labels:
        raw = columns[k]
        if not isinstance(raw, list) or len(raw) < 2:
            raise ValueError(f"columns[{k!r}] must have at least 2 values")
        if length is None:
            length = len(raw)
        elif len(raw) != length:
            raise ValueError("All columns must have the same length")
        series.append([float(v) for v in raw])

    n = len(labels)
    mat: list[list[float]] = []
    for i in range(n):
        row = []
        for j in range(n):
            row.append(1.0 if i == j else round(_pearson(series[i], series[j]), 4))
        mat.append(row)
    return {"labels": labels, "sample_count": length, "matrix": mat}


def compute_confusion_metrics(labels: list[Any], matrix: list[Any]) -> dict[str, Any]:
    """Compute accuracy, precision, recall, F1, and per-class stats from a confusion matrix."""
    norm_l, mat = _validate_matrix(labels, matrix)
    n = len(norm_l)
    if any(v < 0 for row in mat for v in row):
        raise ValueError("Confusion matrix counts must be non-negative")
    total = sum(sum(row) for row in mat)
    if total <= 0:
        raise ValueError("Confusion matrix total must be greater than zero")

    correct = sum(mat[i][i] for i in range(n))
    per_class: list[dict[str, Any]] = []
    for i in range(n):
        tp = mat[i][i]
        row_sum = sum(mat[i])  # actual count (support)
        col_sum = sum(mat[r][i] for r in range(n))  # predicted count
        prec = (tp / col_sum) if col_sum > 0 else 0.0
        rec = (tp / row_sum) if row_sum > 0 else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_class.append({
            "label": norm_l[i],
            "tp": round(tp, 2),
            "support": round(row_sum, 2),
            "predicted": round(col_sum, 2),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        })

    macro_p = sum(c["precision"] for c in per_class) / n
    macro_r = sum(c["recall"] for c in per_class) / n
    macro_f1 = sum(c["f1"] for c in per_class) / n
    weighted_f1 = sum(c["f1"] * c["support"] for c in per_class) / total
    return {
        "labels": norm_l,
        "total": round(total, 2),
        "accuracy": round(correct / total, 4),
        "macro_precision": round(macro_p, 4),
        "macro_recall": round(macro_r, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "per_class": per_class,
    }


def find_matrix_extremes(
    labels: list[Any],
    matrix: list[Any],
    top_k: int = 5,
    by_abs: bool = True,
) -> dict[str, Any]:
    """Rank top-K off-diagonal cells."""
    norm_l, mat = _validate_matrix(labels, matrix)
    n = len(norm_l)
    pairs = []
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            pairs.append({"row": norm_l[i], "col": norm_l[j], "value": round(mat[i][j], 4)})
    pairs.sort(key=lambda p: (-(abs(p["value"]) if by_abs else p["value"]), p["row"], p["col"]))
    k = max(1, min(len(pairs), int(top_k)))
    return {"top_k": k, "by_abs": bool(by_abs), "pairs": pairs[:k]}


def export_matrix_markdown(labels: list[Any], matrix: list[Any], precision: int = 2) -> dict[str, Any]:
    """Export square matrix as a Markdown table."""
    norm_l, mat = _validate_matrix(labels, matrix)
    p = max(0, min(4, int(precision)))
    lines = ["|  | " + " | ".join(norm_l) + " |", "| --- | " + " | ".join("---:" for _ in norm_l) + " |"]
    for i, lbl in enumerate(norm_l):
        vals = " | ".join(f"{mat[i][j]:.{p}f}" for j in range(len(norm_l)))
        lines.append(f"| {lbl} | {vals} |")
    return {"size": len(norm_l), "markdown": "\n".join(lines)}


def render_matrix_svg(
    labels: list[Any],
    matrix: list[Any],
    mode: str = "confusion",
    title: str = "Matrix Plot",
    theme: str = "light",
    width: int = 640,
    height: int = 480,
) -> dict[str, Any]:
    """Render an accessible dark/light correlation or confusion matrix SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    m_key = (mode or "confusion").strip().lower()
    if m_key not in {"confusion", "correlation"}:
        raise ValueError("mode must be 'confusion' or 'correlation'")
    th = _THEMES[t_key]
    norm_l, mat = _validate_matrix(labels, matrix)
    n = len(norm_l)

    cm = compute_confusion_metrics(norm_l, mat) if m_key == "confusion" else None
    w, h = max(440, int(width)), max(340, int(height))
    left = 96.0
    right = 92.0 if m_key == "confusion" else 42.0
    top = 92.0
    bottom = 78.0 if m_key == "confusion" else 48.0
    grid_sz = min(w - left - right, h - top - bottom)
    cell = grid_sz / n
    gx0 = left + ((w - left - right) - grid_sz) * 0.5
    gy0 = top

    max_abs = max((abs(v) for row in mat for v in row), default=1.0) or 1.0
    max_val = max((v for row in mat for v in row), default=1.0) or 1.0
    subtitle = (
        f"accuracy: {cm['accuracy']*100:.1f}% | macro F1: {cm['macro_f1']:.3f} | total: {cm['total']:g}"
        if cm
        else f"{n}x{n} pairwise correlation matrix (-1 to +1)"
    )

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="mx-title mx-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="mx-title">{_esc(title)}</title>',
        f'<desc id="mx-desc">{_esc(subtitle)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(subtitle)}</text>',
    ]

    # Axis labels
    for i, lbl in enumerate(norm_l):
        short = lbl if len(lbl) <= 11 else lbl[:10] + "…"
        cx = gx0 + (i + 0.5) * cell
        cy = gy0 + (i + 0.5) * cell
        parts.append(f'<text x="{cx:.1f}" y="{gy0 - 10:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10" font-weight="600">{_esc(short)}</text>')
        parts.append(f'<text x="{gx0 - 10:.1f}" y="{cy + 3.5:.1f}" text-anchor="end" fill="{th["text"]}" font-size="10" font-weight="600">{_esc(short)}</text>')

    # Cells
    for i in range(n):
        for j in range(n):
            v = mat[i][j]
            if m_key == "correlation":
                u = max(-1.0, min(1.0, v / max(1.0, max_abs)))
                rgb = _lerp_rgb(th["mid"], th["pos"], u) if u >= 0 else _lerp_rgb(th["mid"], th["neg"], -u)
                val_txt = f"{v:.2f}"
            else:
                rgb = _lerp_rgb(th["seq_lo"], th["seq_hi"], v / max_val)
                val_txt = f"{v:g}"
            rx = gx0 + j * cell
            ry = gy0 + i * cell
            is_diag = i == j
            stroke = th["diag"] if is_diag else th["grid"]
            sw = "2.2" if is_diag else "1.0"
            t_col = _contrast_text(rgb)
            tip = f"{norm_l[i]} / {norm_l[j]}: {val_txt}"
            parts.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{cell:.1f}" height="{cell:.1f}" fill="{_rgb_hex(rgb)}" stroke="{stroke}" stroke-width="{sw}"><title>{_esc(tip)}</title></rect>')
            parts.append(f'<text x="{rx + cell * 0.5:.1f}" y="{ry + cell * 0.5 + 4:.1f}" text-anchor="middle" fill="{t_col}" font-size="11" font-weight="{"700" if is_diag else "500"}">{val_txt}</text>')

    # Precision / Recall side marginals for confusion matrices
    if cm:
        parts.append(f'<text x="{gx0 + grid_sz + 14:.1f}" y="{gy0 - 10:.1f}" fill="{th["muted"]}" font-size="9.5" font-weight="600">Recall</text>')
        for i, pc in enumerate(cm["per_class"]):
            cy = gy0 + (i + 0.5) * cell
            parts.append(f'<text x="{gx0 + grid_sz + 14:.1f}" y="{cy + 3.5:.1f}" fill="{th["text"]}" font-size="9.5">{pc["recall"]*100:.0f}%</text>')
            cx = gx0 + (i + 0.5) * cell
            parts.append(f'<text x="{cx:.1f}" y="{gy0 + grid_sz + 16:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="9.5">{pc["precision"]*100:.0f}%</text>')
        parts.append(f'<text x="{gx0 - 10:.1f}" y="{gy0 + grid_sz + 16:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5" font-weight="600">Precision</text>')

    parts.append("</svg>")
    return {
        "mode": m_key,
        "size": n,
        "accuracy": cm["accuracy"] if cm else None,
        "macro_f1": cm["macro_f1"] if cm else None,
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_confusion_metrics":
            res = compute_confusion_metrics(payload["labels"], payload["matrix"])
        elif name == "compute_correlation_matrix":
            res = compute_correlation_matrix(payload["columns"])
        elif name == "find_matrix_extremes":
            res = find_matrix_extremes(
                payload["labels"], payload["matrix"],
                top_k=int(payload.get("top_k", 5)),
                by_abs=bool(payload.get("by_abs", True)),
            )
        elif name == "render_matrix_svg":
            res = render_matrix_svg(
                payload["labels"], payload["matrix"],
                mode=str(payload.get("mode", "confusion")),
                title=str(payload.get("title", "Matrix Plot")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 640)), height=int(payload.get("height", 480)),
            )
        elif name == "export_matrix_markdown":
            res = export_matrix_markdown(
                payload["labels"], payload["matrix"], precision=int(payload.get("precision", 2))
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Correlation and confusion matrix SVG generator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
