"""Remote Multiplexer Session Orchestrator (tmux / zellij) - stdlib only.

Validates declarative workspace profiles, compiles them into safe quoted tmux
shell scripts or zellij KDL layouts, renders ASCII layout previews, and lints
startup commands for risky patterns without executing any external commands.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shlex
import sys
from typing import Any

PLUGIN_ID = "superai-tmux-session-plan"

DEFAULT_COLS = 120
DEFAULT_ROWS = 36
MIN_PANE_COLS = 12
MIN_PANE_ROWS = 4
DEFAULT_TOLERANCE = 1.5

_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$"
_ENV_KEY_PATTERN = r"^[A-Z_][A-Z0-9_]{0,63}$"
_SENSITIVE_ENV_PARTS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "PRIVATE_KEY")

_LAYOUT_TYPES = ("horizontal", "vertical", "grid", "main_left", "main_top")
_TARGET_TYPES = ("tmux", "zellij")

_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

_LINT_RULES: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "TSP-001",
        "HIGH",
        r"(?:^|[;&|]\s*)rm\s+-[A-Za-z]*r[A-Za-z]*f[A-Za-z]*\s+/(?:\s|$|\*)",
        "Destructive recursive root deletion detected.",
        "Scope deletions to an explicit validated subdirectory rather than '/'.",
    ),
    (
        "TSP-002",
        "HIGH",
        r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:",
        "Fork bomb pattern detected.",
        "Remove recursive background fork definitions from startup commands.",
    ),
    (
        "TSP-003",
        "HIGH",
        r"\bmkfs(?:\.[A-Za-z0-9_+-]+)?\b",
        "Filesystem formatting command detected.",
        "Never run filesystem creation tools automatically on session start.",
    ),
    (
        "TSP-004",
        "HIGH",
        r"\bdd\s+[^\n]*\bif=",
        "Raw block copy command (dd) detected.",
        "Move disk imaging operations out of interactive multiplexer startup.",
    ),
    (
        "TSP-005",
        "HIGH",
        r"\|\s*(?:sh|bash|zsh|dash|ksh)\b",
        "Pipe-to-shell remote/dynamic execution pattern detected.",
        "Review and pin artifacts locally before running them inside a pane.",
    ),
    (
        "TSP-006",
        "HIGH",
        r"(?:^|[;&|]\s*)chmod\s+(?:-[A-Za-z]+\s+)*0?777\b",
        "World-writable permission change (chmod 777) detected.",
        "Use least-privilege modes such as 750 or 640 instead of 777.",
    ),
    (
        "TSP-007",
        "HIGH",
        r"(?:^|[;&|]\s*)kill\s+-9\s+-1\b",
        "Broadcast kill targeting all user processes detected.",
        "Target an explicit PID or service unit instead of '-1'.",
    ),
    (
        "TSP-008",
        "MEDIUM",
        r"\b(?:reboot|shutdown|poweroff|halt)\b",
        "Host power-state command detected in startup script.",
        "Avoid automatic reboot or shutdown commands in session profiles.",
    ),
    (
        "TSP-009",
        "MEDIUM",
        r"(?:--password|--passwd|--token|--api-key)\s*[= ]\s*['\"]?[^\s'\"]{3,}",
        "Inline credential flag value detected in command line.",
        "Supply credentials through interactive prompts or a secret manager.",
    ),
    (
        "TSP-010",
        "MEDIUM",
        r"\b(?:chmod\s+\+s|chown\s+root[:\s])",
        "Privilege escalation or setuid ownership change detected.",
        "Run workspace panes under an unprivileged account.",
    ),
    (
        "TSP-011",
        "LOW",
        r"(?<![\\\'\"$])\$[A-Z_][A-Z0-9_]*\b",
        "Unquoted uppercase shell variable expansion detected.",
        "Wrap variable expansions in double quotes to prevent word splitting.",
    ),
    (
        "TSP-012",
        "LOW",
        r">\s*/dev/null\s+2>&1\s*&",
        "Silent background command detaches errors without logging.",
        "Redirect logs to a dedicated rotated file or keep output visible in a pane.",
    ),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_workspace_profile",
        "description": "Validate a declarative tmux/zellij workspace profile including names, pane ratios, geometry, and safe env keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object", "description": "Declarative workspace profile dictionary."},
                "tolerance": {"type": "number", "description": "Allowed percentage deviation from 100.0 (default 1.5)."},
                "min_pane_cols": {"type": "integer", "description": "Minimum pane width in columns (default 12)."},
                "min_pane_rows": {"type": "integer", "description": "Minimum pane height in rows (default 4)."},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "compile_session_layout",
        "description": "Compile a workspace profile into a strictly quoted tmux shell script or a zellij KDL layout file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object", "description": "Declarative workspace profile dictionary."},
                "target": {"type": "string", "enum": ["tmux", "zellij"], "description": "Override output multiplexer target."},
                "attach": {"type": "boolean", "description": "Include attach command at the end of tmux scripts (default true)."},
                "strict_lint": {"type": "boolean", "description": "Fail compilation if HIGH severity lint issues exist (default false)."},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "render_ascii_preview",
        "description": "Render an ASCII box-drawing preview of each window's pane layout with estimated column/row sizes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object", "description": "Declarative workspace profile dictionary."},
                "cols": {"type": "integer", "description": "Override preview width in columns."},
                "rows": {"type": "integer", "description": "Override preview height in rows."},
                "window_name": {"type": "string", "description": "Optional single window name to render."},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "lint_startup_commands",
        "description": "Run static command-safety linting across all startup commands in a workspace profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object", "description": "Declarative workspace profile dictionary."},
                "fail_on_severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH"], "description": "Minimum severity that marks lint as failed (default HIGH)."},
            },
            "required": ["profile"],
        },
    },
]


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return max(low, min(high, int(value)))


def _safe_cwd(value: Any) -> tuple[bool, str]:
    if value is None or value == "":
        return True, ""
    if not isinstance(value, str):
        return False, "cwd must be a string"
    if any(ch in value for ch in ("\x00", "\n", "\r")):
        return False, "cwd contains control characters"
    if ".." in value.replace("\\", "/").split("/"):
        return False, "cwd must not contain parent traversal segments"
    return True, value.strip()


def _normalize_panes(raw_panes: Any, win_name: str) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    if not isinstance(raw_panes, list) or not raw_panes:
        return [], [f"window '{win_name}': panes must be a non-empty list"]

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    explicit_count = sum(1 for p in raw_panes if isinstance(p, dict) and p.get("ratio") is not None)
    default_ratio = round(100.0 / len(raw_panes), 2)

    for idx, pane in enumerate(raw_panes):
        if not isinstance(pane, dict):
            errors.append(f"window '{win_name}': pane[{idx}] must be an object")
            continue
        pid = str(pane.get("id") or f"p{idx + 1}").strip()
        if not re.match(_NAME_PATTERN, pid):
            errors.append(f"window '{win_name}': invalid pane id '{pid}'")
        if pid in seen_ids:
            errors.append(f"window '{win_name}': duplicate pane id '{pid}'")
        seen_ids.add(pid)

        raw_ratio = pane.get("ratio")
        if raw_ratio is None:
            ratio = default_ratio if explicit_count == 0 else 0.0
        elif isinstance(raw_ratio, bool) or not isinstance(raw_ratio, (int, float)):
            errors.append(f"window '{win_name}' pane '{pid}': ratio must be numeric")
            ratio = 0.0
        else:
            ratio = float(raw_ratio)
            if not math.isfinite(ratio) or ratio <= 0 or ratio > 100:
                errors.append(f"window '{win_name}' pane '{pid}': ratio must be in (0, 100]")

        cwd_ok, cwd_val = _safe_cwd(pane.get("cwd"))
        if not cwd_ok:
            errors.append(f"window '{win_name}' pane '{pid}': {cwd_val}")
            cwd_val = ""

        cmd = pane.get("cmd", "")
        if cmd is None:
            cmd = ""
        if not isinstance(cmd, str):
            errors.append(f"window '{win_name}' pane '{pid}': cmd must be a string")
            cmd = ""
        if "\x00" in cmd:
            errors.append(f"window '{win_name}' pane '{pid}': cmd contains NUL byte")

        title = str(pane.get("title") or pid).strip()[:40]
        normalized.append(
            {
                "id": pid,
                "title": title,
                "ratio": ratio,
                "cwd": cwd_val,
                "cmd": cmd.strip(),
                "focus": bool(pane.get("focus", False)),
            }
        )

    return normalized, errors


def _allocate_sizes(total: int, ratios: list[float]) -> list[int]:
    if not ratios:
        return []
    ratio_sum = sum(ratios)
    if ratio_sum <= 0:
        base = total // len(ratios)
        sizes = [base] * len(ratios)
        for i in range(total - base * len(ratios)):
            sizes[i] += 1
        return sizes

    exact = [total * (r / ratio_sum) for r in ratios]
    floors = [int(math.floor(x)) for x in exact]
    remainder = total - sum(floors)
    order = sorted(range(len(exact)), key=lambda i: exact[i] - floors[i], reverse=True)
    for i in range(remainder):
        floors[order[i % len(order)]] += 1
    return floors


def _compute_pane_geometry(
    layout: str, panes: list[dict[str, Any]], cols: int, rows: int
) -> list[dict[str, Any]]:
    count = len(panes)
    ratios = [p["ratio"] for p in panes]
    geometry: list[dict[str, Any]] = []

    if layout == "horizontal" or count == 1:
        widths = _allocate_sizes(cols, ratios)
        x = 0
        for pane, w in zip(panes, widths):
            geometry.append({"id": pane["id"], "title": pane["title"], "x": x, "y": 0, "w": w, "h": rows, "ratio": pane["ratio"]})
            x += w
    elif layout == "vertical":
        heights = _allocate_sizes(rows, ratios)
        y = 0
        for pane, h in zip(panes, heights):
            geometry.append({"id": pane["id"], "title": pane["title"], "x": 0, "y": y, "w": cols, "h": h, "ratio": pane["ratio"]})
            y += h
    elif layout == "main_left":
        main_ratio = panes[0]["ratio"] if panes[0]["ratio"] > 0 else 55.0
        left_w = max(1, min(cols - 1, round(cols * (main_ratio / 100.0))))
        right_w = cols - left_w
        geometry.append({"id": panes[0]["id"], "title": panes[0]["title"], "x": 0, "y": 0, "w": left_w, "h": rows, "ratio": panes[0]["ratio"]})
        side_panes = panes[1:]
        side_heights = _allocate_sizes(rows, [p["ratio"] for p in side_panes])
        y = 0
        for pane, h in zip(side_panes, side_heights):
            geometry.append({"id": pane["id"], "title": pane["title"], "x": left_w, "y": y, "w": right_w, "h": h, "ratio": pane["ratio"]})
            y += h
    elif layout == "main_top":
        main_ratio = panes[0]["ratio"] if panes[0]["ratio"] > 0 else 55.0
        top_h = max(1, min(rows - 1, round(rows * (main_ratio / 100.0))))
        bottom_h = rows - top_h
        geometry.append({"id": panes[0]["id"], "title": panes[0]["title"], "x": 0, "y": 0, "w": cols, "h": top_h, "ratio": panes[0]["ratio"]})
        sub_panes = panes[1:]
        sub_widths = _allocate_sizes(cols, [p["ratio"] for p in sub_panes])
        x = 0
        for pane, w in zip(sub_panes, sub_widths):
            geometry.append({"id": pane["id"], "title": pane["title"], "x": x, "y": top_h, "w": w, "h": bottom_h, "ratio": pane["ratio"]})
            x += w
    else:
        grid_cols = max(1, int(math.ceil(math.sqrt(count))))
        grid_rows = max(1, int(math.ceil(count / grid_cols)))
        row_heights = _allocate_sizes(rows, [100.0 / grid_rows] * grid_rows)
        y = 0
        idx = 0
        for r in range(grid_rows):
            items_in_row = min(grid_cols, count - idx)
            if items_in_row <= 0:
                break
            row_panes = panes[idx : idx + items_in_row]
            row_widths = _allocate_sizes(cols, [100.0 / items_in_row] * items_in_row)
            x = 0
            for pane, w in zip(row_panes, row_widths):
                geometry.append({"id": pane["id"], "title": pane["title"], "x": x, "y": y, "w": w, "h": row_heights[r], "ratio": pane["ratio"]})
                x += w
            y += row_heights[r]
            idx += items_in_row

    return geometry


def validate_workspace_profile(
    profile: dict[str, Any],
    tolerance: float = DEFAULT_TOLERANCE,
    min_pane_cols: int = MIN_PANE_COLS,
    min_pane_rows: int = MIN_PANE_ROWS,
) -> dict[str, Any]:
    """Validate a declarative workspace profile and return normalized metadata."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(profile, dict):
        return {"valid": False, "errors": ["profile must be an object"], "warnings": [], "normalized": None}

    name = str(profile.get("name") or "").strip()
    if not re.match(_NAME_PATTERN, name):
        errors.append(f"invalid session name '{name}' (must match {_NAME_PATTERN})")

    target = str(profile.get("target") or "tmux").strip().lower()
    if target not in _TARGET_TYPES:
        errors.append(f"unsupported target '{target}' (expected tmux or zellij)")

    cols = _clamp_int(profile.get("cols"), 40, 400, DEFAULT_COLS)
    rows = _clamp_int(profile.get("rows"), 12, 160, DEFAULT_ROWS)
    tol = float(tolerance) if isinstance(tolerance, (int, float)) and tolerance >= 0 else DEFAULT_TOLERANCE
    min_c = _clamp_int(min_pane_cols, 4, 80, MIN_PANE_COLS)
    min_r = _clamp_int(min_pane_rows, 2, 40, MIN_PANE_ROWS)

    root_ok, root_cwd = _safe_cwd(profile.get("cwd"))
    if not root_ok:
        errors.append(f"session cwd invalid: {root_cwd}")
        root_cwd = ""

    env_clean: dict[str, str] = {}
    raw_env = profile.get("env", {})
    if raw_env is not None:
        if not isinstance(raw_env, dict):
            errors.append("env must be an object mapping uppercase keys to strings")
        else:
            for key, val in raw_env.items():
                key_str = str(key).strip()
                if not re.match(_ENV_KEY_PATTERN, key_str):
                    errors.append(f"invalid env key '{key_str}'")
                    continue
                if any(part in key_str for part in _SENSITIVE_ENV_PARTS):
                    warnings.append(f"env key '{key_str}' looks sensitive; prefer runtime injection over static profiles")
                if not isinstance(val, str) or "\n" in val or "\x00" in val:
                    errors.append(f"env value for '{key_str}' must be a single-line string")
                    continue
                env_clean[key_str] = val

    raw_windows = profile.get("windows")
    if not isinstance(raw_windows, list) or not raw_windows:
        errors.append("windows must be a non-empty list")
        raw_windows = []

    windows_clean: list[dict[str, Any]] = []
    seen_win_names: set[str] = set()
    total_panes = 0

    for w_idx, win in enumerate(raw_windows):
        if not isinstance(win, dict):
            errors.append(f"windows[{w_idx}] must be an object")
            continue
        w_name = str(win.get("name") or f"win-{w_idx + 1}").strip()
        if not re.match(_NAME_PATTERN, w_name):
            errors.append(f"invalid window name '{w_name}'")
        if w_name in seen_win_names:
            errors.append(f"duplicate window name '{w_name}'")
        seen_win_names.add(w_name)

        layout = str(win.get("layout") or "horizontal").strip().lower()
        if layout not in _LAYOUT_TYPES:
            errors.append(f"window '{w_name}': unsupported layout '{layout}'")
            layout = "horizontal"

        w_cwd_ok, w_cwd = _safe_cwd(win.get("cwd"))
        if not w_cwd_ok:
            errors.append(f"window '{w_name}': {w_cwd}")
            w_cwd = ""

        panes, pane_errors = _normalize_panes(win.get("panes"), w_name)
        errors.extend(pane_errors)
        if not panes:
            continue

        ratio_sum = round(sum(p["ratio"] for p in panes), 3)
        if abs(ratio_sum - 100.0) > tol:
            errors.append(
                f"window '{w_name}': pane ratios sum to {ratio_sum}% (expected 100% +/- {tol}%)"
            )

        geom = _compute_pane_geometry(layout, panes, cols, rows)
        for g in geom:
            if g["w"] < min_c:
                warnings.append(f"window '{w_name}' pane '{g['id']}': width {g['w']} cols below minimum {min_c}")
            if g["h"] < min_r:
                warnings.append(f"window '{w_name}' pane '{g['id']}': height {g['h']} rows below minimum {min_r}")

        focus_count = sum(1 for p in panes if p["focus"])
        if focus_count > 1:
            warnings.append(f"window '{w_name}': multiple panes marked focus; first will take precedence")

        total_panes += len(panes)
        windows_clean.append(
            {
                "name": w_name,
                "layout": layout,
                "cwd": w_cwd or root_cwd,
                "panes": panes,
                "geometry": geom,
            }
        )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "session": name,
            "target": target,
            "window_count": len(windows_clean),
            "pane_count": total_panes,
            "cols": cols,
            "rows": rows,
        },
        "normalized": {
            "name": name,
            "target": target,
            "cwd": root_cwd,
            "cols": cols,
            "rows": rows,
            "env": env_clean,
            "windows": windows_clean,
        },
    }


def lint_startup_commands(
    profile: dict[str, Any], fail_on_severity: str = "HIGH"
) -> dict[str, Any]:
    """Static safety linter for startup commands inside a workspace profile."""
    threshold_key = str(fail_on_severity or "HIGH").upper()
    if threshold_key not in _SEVERITY_RANK:
        raise ValueError(f"Unsupported fail_on_severity: {fail_on_severity}")
    threshold = _SEVERITY_RANK[threshold_key]

    findings: list[dict[str, Any]] = []
    windows = profile.get("windows") if isinstance(profile, dict) else None
    scanned_commands = 0

    if not isinstance(windows, list):
        return {
            "passed": False,
            "fail_on_severity": threshold_key,
            "scanned_commands": 0,
            "counts": {"HIGH": 0, "MEDIUM": 0, "LOW": 0},
            "findings": [
                {
                    "rule_id": "TSP-000",
                    "severity": "HIGH",
                    "window": "",
                    "pane": "",
                    "command": "",
                    "message": "Profile 'windows' must be a list.",
                    "remediation": "Provide a valid workspace profile with a windows list.",
                }
            ],
        }

    for w_idx, win in enumerate(windows):
        if not isinstance(win, dict):
            continue
        w_name = str(win.get("name") or f"win-{w_idx + 1}")
        panes = win.get("panes")
        if not isinstance(panes, list):
            continue
        for p_idx, pane in enumerate(panes):
            if not isinstance(pane, dict):
                continue
            p_id = str(pane.get("id") or f"p{p_idx + 1}")
            cmd = pane.get("cmd")
            if not isinstance(cmd, str) or not cmd.strip():
                continue
            cmd_text = cmd.strip()
            scanned_commands += 1

            if len(cmd_text) > 512:
                findings.append(
                    {
                        "rule_id": "TSP-013",
                        "severity": "MEDIUM",
                        "window": w_name,
                        "pane": p_id,
                        "command": cmd_text[:120] + "...",
                        "message": f"Startup command length ({len(cmd_text)}) exceeds 512 chars.",
                        "remediation": "Move long sequences into a versioned script reviewed before execution.",
                    }
                )

            for rule_id, severity, pattern, message, remediation in _LINT_RULES:
                if re.search(pattern, cmd_text, flags=re.IGNORECASE if rule_id in ("TSP-008", "TSP-009") else 0):
                    findings.append(
                        {
                            "rule_id": rule_id,
                            "severity": severity,
                            "window": w_name,
                            "pane": p_id,
                            "command": cmd_text,
                            "message": message,
                            "remediation": remediation,
                        }
                    )

    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    max_seen = 0
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        max_seen = max(max_seen, _SEVERITY_RANK.get(sev, 0))

    return {
        "passed": max_seen < threshold,
        "fail_on_severity": threshold_key,
        "scanned_commands": scanned_commands,
        "counts": counts,
        "findings": findings,
    }


def _emit_tmux_script(norm: dict[str, Any], attach: bool) -> str:
    session = norm["name"]
    q_session = shlex.quote(session)
    lines: list[str] = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f"# Generated by {PLUGIN_ID} for session '{session}'",
        f"SESSION={q_session}",
        'if tmux has-session -t "$SESSION" 2>/dev/null; then',
        '  echo "Session $SESSION already exists; skipping layout creation."',
        "else",
    ]

    for k, v in sorted(norm["env"].items()):
        lines.append(f"  export {k}={shlex.quote(v)}")

    for w_idx, win in enumerate(norm["windows"]):
        w_name = win["name"]
        panes = win["panes"]
        first = panes[0]
        first_cwd = first["cwd"] or win["cwd"]
        cwd_flag = f" -c {shlex.quote(first_cwd)}" if first_cwd else ""
        if w_idx == 0:
            lines.append(
                f'  tmux new-session -d -s "$SESSION" -n {shlex.quote(w_name)}'
                f" -x {norm['cols']} -y {norm['rows']}{cwd_flag}"
            )
        else:
            lines.append(
                f'  tmux new-window -t "$SESSION" -n {shlex.quote(w_name)}{cwd_flag}'
            )

        target_win = f'"$SESSION:{shlex.quote(w_name)}"'
        lines.append(f"  tmux select-pane -t {target_win}.0 -T {shlex.quote(first['title'])}")

        split_flag = "-h" if win["layout"] in ("horizontal", "main_left") else "-v"
        for p_idx in range(1, len(panes)):
            pane = panes[p_idx]
            p_cwd = pane["cwd"] or win["cwd"]
            p_cwd_flag = f" -c {shlex.quote(p_cwd)}" if p_cwd else ""
            pct = max(5, min(95, round(pane["ratio"])))
            local_flag = split_flag
            if win["layout"] == "main_left" and p_idx >= 2:
                local_flag = "-v"
            elif win["layout"] == "main_top" and p_idx >= 2:
                local_flag = "-h"
            elif win["layout"] == "grid":
                local_flag = "-h" if p_idx % 2 == 1 else "-v"
            lines.append(
                f"  tmux split-window {local_flag} -p {pct} -t {target_win}{p_cwd_flag}"
            )
            lines.append(
                f"  tmux select-pane -t {target_win}.{p_idx} -T {shlex.quote(pane['title'])}"
            )

        if win["layout"] == "grid":
            lines.append(f"  tmux select-layout -t {target_win} tiled")

        for p_idx, pane in enumerate(panes):
            if pane["cmd"]:
                lines.append(
                    f"  tmux send-keys -t {target_win}.{p_idx} {shlex.quote(pane['cmd'])} C-m"
                )

        focus_idx = next((i for i, p in enumerate(panes) if p["focus"]), 0)
        lines.append(f"  tmux select-pane -t {target_win}.{focus_idx}")

    lines.append(f'  tmux select-window -t "$SESSION:0"')
    lines.append("fi")
    if attach:
        lines.append('exec tmux attach-session -t "$SESSION"')
    return "\n".join(lines) + "\n"


def _kdl_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def _emit_zellij_kdl(norm: dict[str, Any]) -> str:
    lines: list[str] = [
        f"// Generated by {PLUGIN_ID} for session '{_kdl_escape(norm['name'])}'",
        "layout {",
    ]
    if norm["cwd"]:
        lines.append(f'    cwd "{_kdl_escape(norm["cwd"])}"')

    for win in norm["windows"]:
        lines.append(f'    tab name="{_kdl_escape(win["name"])}" {{')
        panes = win["panes"]
        direction = "vertical" if win["layout"] in ("horizontal", "main_left") else "horizontal"
        if win["layout"] == "main_left" and len(panes) > 1:
            main_pane = panes[0]
            lines.append('        pane split_direction="vertical" {')
            lines.append(_kdl_pane_line(main_pane, "            ", round(main_pane["ratio"])))
            lines.append('            pane split_direction="horizontal" {')
            for sub in panes[1:]:
                lines.append(_kdl_pane_line(sub, "                ", round(sub["ratio"])))
            lines.append("            }")
            lines.append("        }")
        elif win["layout"] == "main_top" and len(panes) > 1:
            main_pane = panes[0]
            lines.append('        pane split_direction="horizontal" {')
            lines.append(_kdl_pane_line(main_pane, "            ", round(main_pane["ratio"])))
            lines.append('            pane split_direction="vertical" {')
            for sub in panes[1:]:
                lines.append(_kdl_pane_line(sub, "                ", round(sub["ratio"])))
            lines.append("            }")
            lines.append("        }")
        else:
            lines.append(f'        pane split_direction="{direction}" {{')
            for pane in panes:
                lines.append(_kdl_pane_line(pane, "            ", round(pane["ratio"])))
            lines.append("        }")
        lines.append("    }")

    lines.append("}")
    return "\n".join(lines) + "\n"


def _kdl_pane_line(pane: dict[str, Any], indent: str, size_pct: int) -> str:
    attrs = [f'name="{_kdl_escape(pane["title"])}"']
    if 1 <= size_pct <= 99:
        attrs.append(f'size="{size_pct}%"')
    if pane["cwd"]:
        attrs.append(f'cwd="{_kdl_escape(pane["cwd"])}"')
    if pane["focus"]:
        attrs.append("focus=true")
    if pane["cmd"]:
        parts = shlex.split(pane["cmd"])
        if parts:
            attrs.append(f'command="{_kdl_escape(parts[0])}"')
            if len(parts) > 1:
                args_str = " ".join(f'"{_kdl_escape(a)}"' for a in parts[1:])
                return f"{indent}pane {' '.join(attrs)} {{\n{indent}    args {args_str}\n{indent}}}"
    return f"{indent}pane {' '.join(attrs)}"


def compile_session_layout(
    profile: dict[str, Any],
    target: str | None = None,
    attach: bool = True,
    strict_lint: bool = False,
) -> dict[str, Any]:
    """Compile a declarative profile into tmux script or zellij KDL output."""
    validation = validate_workspace_profile(profile)
    if not validation["valid"]:
        raise ValueError("Invalid workspace profile: " + "; ".join(validation["errors"]))

    norm = validation["normalized"]
    chosen_target = str(target or norm["target"]).strip().lower()
    if chosen_target not in _TARGET_TYPES:
        raise ValueError(f"Unsupported target '{chosen_target}'")

    lint_report = lint_startup_commands(profile, fail_on_severity="HIGH")
    if strict_lint and not lint_report["passed"]:
        raise ValueError(
            f"Strict lint failed with {lint_report['counts']['HIGH']} HIGH severity finding(s)"
        )

    if chosen_target == "tmux":
        artifact = _emit_tmux_script(norm, attach=bool(attach))
        filename = f"{norm['name']}.tmux.sh"
        format_name = "bash-tmux"
    else:
        artifact = _emit_zellij_kdl(norm)
        filename = f"{norm['name']}.kdl"
        format_name = "zellij-kdl"

    return {
        "session": norm["name"],
        "target": chosen_target,
        "format": format_name,
        "suggested_filename": filename,
        "content": artifact,
        "warnings": validation["warnings"],
        "lint_summary": lint_report["counts"],
    }


def _draw_window_canvas(geometry: list[dict[str, Any]], cols: int, rows: int) -> str:
    canvas_w = max(24, min(100, cols))
    canvas_h = max(8, min(32, rows))
    grid = [[" " for _ in range(canvas_w)] for _ in range(canvas_h)]

    for g in geometry:
        x0 = min(canvas_w - 2, max(0, round(g["x"] * (canvas_w - 1) / max(1, cols))))
        y0 = min(canvas_h - 2, max(0, round(g["y"] * (canvas_h - 1) / max(1, rows))))
        x1 = min(canvas_w - 1, max(x0 + 2, round((g["x"] + g["w"]) * (canvas_w - 1) / max(1, cols))))
        y1 = min(canvas_h - 1, max(y0 + 2, round((g["y"] + g["h"]) * (canvas_h - 1) / max(1, rows))))

        for x in range(x0, x1 + 1):
            grid[y0][x] = "-"
            grid[y1][x] = "-"
        for y in range(y0, y1 + 1):
            grid[y][x0] = "|"
            grid[y][x1] = "|"
        grid[y0][x0] = "+"
        grid[y0][x1] = "+"
        grid[y1][x0] = "+"
        grid[y1][x1] = "+"

        inner_w = x1 - x0 - 1
        inner_h = y1 - y0 - 1
        if inner_w >= 4 and inner_h >= 1:
            label_lines = [
                f"{g['title']} ({g['ratio']:.0f}%)",
                f"{g['w']}x{g['h']}",
            ]
            start_y = y0 + 1 + max(0, (inner_h - len(label_lines)) // 2)
            for idx, text in enumerate(label_lines):
                ry = start_y + idx
                if ry >= y1:
                    break
                clipped = text[:inner_w]
                start_x = x0 + 1 + max(0, (inner_w - len(clipped)) // 2)
                for c_idx, ch in enumerate(clipped):
                    grid[ry][start_x + c_idx] = ch

    return "\n".join("".join(row) for row in grid)


def render_ascii_preview(
    profile: dict[str, Any],
    cols: int | None = None,
    rows: int | None = None,
    window_name: str | None = None,
) -> dict[str, Any]:
    """Render ASCII layout previews for windows in a workspace profile."""
    validation = validate_workspace_profile(profile)
    if not validation["valid"]:
        raise ValueError("Invalid workspace profile: " + "; ".join(validation["errors"]))

    norm = validation["normalized"]
    eff_cols = _clamp_int(cols, 40, 400, norm["cols"])
    eff_rows = _clamp_int(rows, 12, 160, norm["rows"])

    previews: list[dict[str, Any]] = []
    for win in norm["windows"]:
        if window_name and win["name"] != window_name:
            continue
        geom = _compute_pane_geometry(win["layout"], win["panes"], eff_cols, eff_rows)
        ascii_map = _draw_window_canvas(geom, eff_cols, eff_rows)
        previews.append(
            {
                "window": win["name"],
                "layout": win["layout"],
                "cols": eff_cols,
                "rows": eff_rows,
                "panes": geom,
                "ascii": ascii_map,
            }
        )

    if window_name and not previews:
        raise ValueError(f"Window '{window_name}' not found in profile")

    return {
        "session": norm["name"],
        "window_count": len(previews),
        "previews": previews,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "validate_workspace_profile":
        return validate_workspace_profile(
            profile=args["profile"],
            tolerance=args.get("tolerance", DEFAULT_TOLERANCE),
            min_pane_cols=args.get("min_pane_cols", MIN_PANE_COLS),
            min_pane_rows=args.get("min_pane_rows", MIN_PANE_ROWS),
        )
    if name == "compile_session_layout":
        return compile_session_layout(
            profile=args["profile"],
            target=args.get("target"),
            attach=args.get("attach", True),
            strict_lint=args.get("strict_lint", False),
        )
    if name == "render_ascii_preview":
        return render_ascii_preview(
            profile=args["profile"],
            cols=args.get("cols"),
            rows=args.get("rows"),
            window_name=args.get("window_name"),
        )
    if name == "lint_startup_commands":
        return lint_startup_commands(
            profile=args["profile"],
            fail_on_severity=args.get("fail_on_severity", "HIGH"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Remote Multiplexer Session Orchestrator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
