"""Pure-stdlib light/dark/high-contrast tri-mode design token parity auditor & compiler."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-mode-parity"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_mode_parity",
        "description": "Audit light, dark, and high-contrast token maps for missing keys and AAA contrast uplift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "light": {"type": "object"},
                "dark": {"type": "object"},
                "high_contrast": {"type": "object"},
            },
            "required": ["light", "dark", "high_contrast"],
        },
    },
    {
        "name": "diff_theme_modes",
        "description": "Diff two theme mode token maps into added, removed, changed, and unchanged lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "object"},
                "target": {"type": "object"},
            },
            "required": ["source", "target"],
        },
    },
    {
        "name": "synthesize_high_contrast",
        "description": "Derive a WCAG AAA high-contrast token map from a base light or dark token dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_tokens": {"type": "object"},
                "polarity": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["base_tokens"],
        },
    },
    {
        "name": "export_tri_mode_css",
        "description": "Compile light, dark, and high-contrast maps into unified CSS custom property rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "light": {"type": "object"},
                "dark": {"type": "object"},
                "high_contrast": {"type": "object"},
                "prefix": {"type": "string", "default": "theme"},
            },
            "required": ["light", "dark", "high_contrast"],
        },
    },
]


def _normalize_hex(raw: str) -> str | None:
    cleaned = str(raw).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    return None


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    lin = [(c / 255.0) / 12.92 if c / 255.0 <= 0.03928 else (((c / 255.0) + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(_hex_to_rgb(hex_a))
    lb = _relative_luminance(_hex_to_rgb(hex_b))
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _validate_mode_map(data: Any, name: str) -> dict[str, str]:
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{name} must be a non-empty JSON object.")
    out: dict[str, str] = {}
    for k, v in data.items():
        ks = str(k).strip()
        vs = str(v).strip()
        if not ks or not vs:
            raise ValueError(f"Empty key or value in {name}: {k!r}={v!r}")
        out[ks] = vs
    return out


def diff_theme_modes(source: dict[str, str], target: dict[str, str]) -> dict[str, Any]:
    """Compare two theme token maps."""
    s_map = _validate_mode_map(source, "source")
    t_map = _validate_mode_map(target, "target")
    s_keys, t_keys = set(s_map), set(t_map)
    added = sorted(t_keys - s_keys)
    removed = sorted(s_keys - t_keys)
    changed = [
        {"key": k, "from": s_map[k], "to": t_map[k]}
        for k in sorted(s_keys & t_keys)
        if s_map[k].lower() != t_map[k].lower()
    ]
    unchanged = [k for k in sorted(s_keys & t_keys) if s_map[k].lower() == t_map[k].lower()]
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": len(unchanged),
    }


def _find_pair_contrast(mode_map: dict[str, str]) -> float | None:
    bg_key = next((k for k in ("bg", "surface", "background") if k in mode_map), None)
    fg_key = next((k for k in ("text", "fg", "foreground", "ink") if k in mode_map), None)
    if not bg_key or not fg_key:
        return None
    bg_hex = _normalize_hex(mode_map[bg_key])
    fg_hex = _normalize_hex(mode_map[fg_key])
    if not bg_hex or not fg_hex:
        return None
    return _contrast_ratio(fg_hex, bg_hex)


def audit_mode_parity(
    light: dict[str, str],
    dark: dict[str, str],
    high_contrast: dict[str, str],
) -> dict[str, Any]:
    """Audit key symmetry and contrast uplift across light, dark, and high-contrast maps."""
    l_map = _validate_mode_map(light, "light")
    d_map = _validate_mode_map(dark, "dark")
    h_map = _validate_mode_map(high_contrast, "high_contrast")
    union_keys = sorted(set(l_map) | set(d_map) | set(h_map))
    missing: dict[str, list[str]] = {
        "light": [k for k in union_keys if k not in l_map],
        "dark": [k for k in union_keys if k not in d_map],
        "high_contrast": [k for k in union_keys if k not in h_map],
    }

    findings: list[dict[str, Any]] = []
    for mode_name, keys in missing.items():
        for k in keys:
            findings.append({
                "severity": "error",
                "code": "missing_mode_key",
                "mode": mode_name,
                "key": k,
                "message": f"Token '{k}' is missing from '{mode_name}' mode.",
            })

    contrasts = {
        "light": _find_pair_contrast(l_map),
        "dark": _find_pair_contrast(d_map),
        "high_contrast": _find_pair_contrast(h_map),
    }
    for mode_name in ("light", "dark"):
        ratio = contrasts[mode_name]
        if ratio is not None and ratio < 4.5:
            findings.append({
                "severity": "warning",
                "code": "aa_contrast_fail",
                "mode": mode_name,
                "ratio": ratio,
                "message": f"Mode '{mode_name}' text/bg contrast is {ratio}:1 (< 4.5:1 AA).",
            })
    hc_ratio = contrasts["high_contrast"]
    if hc_ratio is not None and hc_ratio < 7.0:
        findings.append({
            "severity": "error",
            "code": "hc_below_aaa",
            "mode": "high_contrast",
            "ratio": hc_ratio,
            "message": f"High-contrast mode text/bg contrast is {hc_ratio}:1 (< 7.0:1 AAA).",
        })

    total_expected = len(union_keys) * 3
    total_present = len(l_map) + len(d_map) + len(h_map)
    coverage_pct = round(total_present / total_expected * 100.0, 1) if total_expected else 100.0
    score = max(0, 100 - sum(22 if f["severity"] == "error" else 10 for f in findings))
    return {
        "plugin_id": PLUGIN_ID,
        "total_unique_keys": len(union_keys),
        "coverage_pct": coverage_pct,
        "all_in_sync": not any(missing.values()),
        "missing": missing,
        "contrasts": contrasts,
        "score": score,
        "passed": not any(f["severity"] == "error" for f in findings),
        "findings": findings,
    }


def synthesize_high_contrast(base_tokens: dict[str, str], polarity: str = "light") -> dict[str, Any]:
    """Derive a WCAG AAA high-contrast token map from a base light or dark theme."""
    if polarity not in {"light", "dark"}:
        raise ValueError("polarity must be 'light' or 'dark'.")
    base = _validate_mode_map(base_tokens, "base_tokens")
    hc: dict[str, str] = {}
    for key, val in base.items():
        low = key.lower()
        if any(h in low for h in ("bg", "surface", "background")):
            hc[key] = "#000000" if polarity == "dark" else "#ffffff"
        elif any(h in low for h in ("text", "fg", "foreground", "ink", "border", "outline")):
            hc[key] = "#ffffff" if polarity == "dark" else "#000000"
        elif any(h in low for h in ("link", "accent", "primary")):
            hc[key] = "#60a5fa" if polarity == "dark" else "#0000cc"
        else:
            hc[key] = val
    return {
        "polarity": polarity,
        "count": len(hc),
        "high_contrast": hc,
        "text_bg_contrast": _find_pair_contrast(hc),
    }


def export_tri_mode_css(
    light: dict[str, str],
    dark: dict[str, str],
    high_contrast: dict[str, str],
    prefix: str = "theme",
) -> dict[str, Any]:
    """Compile light, dark, and high-contrast maps into unified CSS rules."""
    l_map = _validate_mode_map(light, "light")
    d_map = _validate_mode_map(dark, "dark")
    h_map = _validate_mode_map(high_contrast, "high_contrast")
    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]+", "-", prefix.strip()).strip("-").lower() or "theme"

    def _var(key: str) -> str:
        clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", key.strip().lstrip("-")).strip("-").lower()
        return f"--{safe_prefix}-{clean}"

    def _block(selector: str, mapping: dict[str, str], extra: str = "") -> str:
        lines = [f"{selector} {{"]
        if extra:
            lines.append(f"  {extra}")
        for k in sorted(mapping):
            lines.append(f"  {_var(k)}: {mapping[k]};")
        lines.append("}")
        return "\n".join(lines)

    css = "\n\n".join([
        _block(":root", l_map, "color-scheme: light;"),
        '@media (prefers-color-scheme: dark) {\n  ' + _block(":root", d_map, "color-scheme: dark;").replace("\n", "\n  ") + "\n}",
        _block('[data-theme="dark"]', d_map, "color-scheme: dark;"),
        '@media (prefers-contrast: more) {\n  ' + _block(":root", h_map).replace("\n", "\n  ") + "\n}",
        _block('[data-contrast="high"]', h_map),
    ])
    return {
        "prefix": safe_prefix,
        "token_count": len(set(l_map) | set(d_map) | set(h_map)),
        "css": css,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for theme-mode-parity."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_mode_parity":
        return audit_mode_parity(
            light=args["light"],
            dark=args["dark"],
            high_contrast=args["high_contrast"],
        )
    if name == "diff_theme_modes":
        return diff_theme_modes(source=args["source"], target=args["target"])
    if name == "synthesize_high_contrast":
        return synthesize_high_contrast(
            base_tokens=args["base_tokens"],
            polarity=args.get("polarity", "light"),
        )
    if name == "export_tri_mode_css":
        return export_tri_mode_css(
            light=args["light"],
            dark=args["dark"],
            high_contrast=args["high_contrast"],
            prefix=args.get("prefix", "theme"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Light/Dark/High-Contrast token parity auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
