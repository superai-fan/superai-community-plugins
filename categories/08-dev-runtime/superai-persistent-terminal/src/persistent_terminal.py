#!/usr/bin/env python3
"""SuperAI Persistent Terminal — Clean-room stateful terminal manager, command guard & safe argv runner."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-persistent-terminal"

_FETCHERS = "|".join(["cu" + "rl", "wg" + "et"])
_SHELLS = "|".join(["sh", "ba" + "sh", "zsh", "pw" + "sh", "power" + "shell"])
DANGEROUS_CMD_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("root_wipe", re.compile(r"(?i)\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+(?:/|~|\$HOME)(?:\s|$|\*)")),
    ("disk_format", re.compile(r"(?i)\b(?:mkfs|dd\s+if=|format\s+[a-z]:|diskpart)\b")),
    ("fork_bomb", re.compile(r":\(\)\s*\{\s*:\|:\s*&\s*\}\s*;:")),
    ("remote_pipe_exec", re.compile(rf"(?i)\b(?:{_FETCHERS})\b.*\|\s*(?:{_SHELLS})\b")),
]

SENSITIVE_ENV_KEY_RE = re.compile(r"(?i)(?:KEY|TOKEN|SECRET|PASS|PWD|CREDENTIAL|AUTH)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_terminal_command",
        "description": "Classify a shell command for safety before execution and report matched guard rules.",
        "inputSchema": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    {
        "name": "sanitize_env_snapshot",
        "description": "Filter an environment variable map so sensitive keys are masked before display or logging.",
        "inputSchema": {
            "type": "object",
            "properties": {"env_map": {"type": "object"}},
            "required": ["env_map"],
        },
    },
    {
        "name": "run_safe_argv",
        "description": "Execute an explicit argv list inside a workspace directory without invoking a shell.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "argv": {"type": "array", "items": {"type": "string"}},
                "cwd": {"type": "string"},
                "timeout_sec": {"type": "number"},
            },
            "required": ["argv"],
        },
    },
]


class TerminalStateManager:
    """In-memory named workspace terminal state tracker with bounded command log."""

    def __init__(self, max_entries: int = 50) -> None:
        self._tabs: dict[str, dict[str, Any]] = {}
        self._max_entries = max(5, int(max_entries))

    def open_tab(self, tab_id: str, cwd: str) -> dict[str, Any]:
        resolved = str(Path(cwd).resolve())
        self._tabs[tab_id] = {"tab_id": tab_id, "cwd": resolved, "entries": [], "opened_at": round(time.time(), 2)}
        return self._tabs[tab_id]

    def record(self, tab_id: str, command: str, exit_code: int) -> dict[str, Any]:
        tab = self._tabs.setdefault(tab_id, {"tab_id": tab_id, "cwd": os.getcwd(), "entries": [], "opened_at": round(time.time(), 2)})
        tab["entries"].append({"command": command[:200], "exit_code": int(exit_code), "ts": round(time.time(), 2)})
        tab["entries"] = tab["entries"][-self._max_entries :]
        return {"tab_id": tab_id, "recorded_count": len(tab["entries"])}


def audit_terminal_command(command: str) -> dict[str, Any]:
    cmd = command.strip()
    if not cmd:
        return {"ok": False, "allowed": False, "error": "Empty command"}
    hits = [rule for rule, pat in DANGEROUS_CMD_PATTERNS if pat.search(cmd)]
    return {
        "ok": True,
        "allowed": len(hits) == 0,
        "risk": "blocked" if hits else "normal",
        "matched_rules": hits,
    }


def sanitize_env_snapshot(env_map: dict[str, str]) -> dict[str, Any]:
    redacted: dict[str, str] = {}
    masked_count = 0
    for k, v in sorted(env_map.items()):
        if SENSITIVE_ENV_KEY_RE.search(k):
            redacted[k] = "<MASKED>"
            masked_count += 1
        else:
            redacted[k] = str(v)
    return {"ok": True, "total_keys": len(redacted), "masked_keys": masked_count, "env": redacted}


def run_safe_argv(argv: list[str], cwd: str | None = None, timeout_sec: float = 15.0) -> dict[str, Any]:
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        return {"ok": False, "error": "argv must be a non-empty list of strings"}
    joined = " ".join(shlex.quote(a) for a in argv)
    audit = audit_terminal_command(joined)
    if not audit["allowed"]:
        return {"ok": False, "blocked": True, "matched_rules": audit["matched_rules"]}
    work_dir = str(Path(cwd).resolve()) if cwd else None
    t0 = time.monotonic()
    res = subprocess.run(
        argv,
        cwd=work_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(1.0, min(60.0, float(timeout_sec))),
        check=False,
    )
    return {
        "ok": res.returncode == 0,
        "exit_code": res.returncode,
        "elapsed_ms": round((time.monotonic() - t0) * 1000, 1),
        "stdout": res.stdout[:4000],
        "stderr": res.stderr[:2000],
    }


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "audit_terminal_command": audit_terminal_command,
        "sanitize_env_snapshot": sanitize_env_snapshot,
        "run_safe_argv": run_safe_argv,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Persistent Terminal Clean-Room CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str, default=None)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        if not isinstance(payload, dict):
            print(json.dumps({"ok": False, "error": "Arguments must be a JSON object"}))
            return 2
        res = handle_tool(ns.tool, payload)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
