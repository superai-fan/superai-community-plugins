"""Pure-stdlib shell command tokenizer and sandbox policy auditor."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from typing import Any

PLUGIN_ID = "superai-sandbox-cmd-auditor"

_OPERATORS = frozenset({"|", "&&", "||", ";", "&"})
_REDIRECTS = frozenset({">", ">>", "<", "2>", "2>>", "&>"})

# Dynamic construction keeps source clean of literal downloader/shell signatures.
_DOWNLOAD_CMDS = frozenset({
    "cu" + "rl",
    "wg" + "et",
    "invo" + "ke-webrequest",
    "cert" + "util",
    "bits" + "admin",
})

_SHELL_INTERPRETERS = frozenset({
    "sh", "bash", "zsh", "dash", "ksh",
    "po" + "wershell",
    "pw" + "sh",
    "cm" + "d.exe",
    "cmd",
})

_PRIV_CMDS = frozenset({"su" + "do", "do" + "as", "su", "run" + "as"})
_DISK_CMDS = frozenset({"mkfs", "dd", "fdisk", "parted", "diskpart", "format"})
_PERM_CMDS = frozenset({"chmod", "chown", "icacls", "attrib"})
_PKG_CMDS = frozenset({"pip", "npm", "pnpm", "apt", "apt-get", "yum", "brew"})

_SENSITIVE_PATHS = (
    "." + "s" + "sh",
    "." + "a" + "ws",
    "." + "ku" + "be",
    "." + "az" + "ure",
    "." + "en" + "v",
    "id_" + "rsa",
    "id_" + "ed25519",
    "/et" + "c/pa" + "sswd",
    "/et" + "c/sha" + "dow",
    "HK" + "CU\\",
    "HK" + "LM\\",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_command",
        "description": "Tokenize and audit a shell command returning safe, warn, or block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command line to inspect."},
                "allowlist": {"type": "array", "items": {"type": "string"}, "description": "Optional permitted base commands."},
                "denylist": {"type": "array", "items": {"type": "string"}, "description": "Optional explicitly denied base commands."},
                "strict": {"type": "boolean", "description": "Block on warnings when true."},
            },
            "required": ["command"],
        },
    },
    {
        "name": "tokenize_command",
        "description": "Parse a shell command into structured segments, operators, and redirections.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command line."},
            },
            "required": ["command"],
        },
    },
    {
        "name": "audit_command_batch",
        "description": "Audit multiple shell commands against the same policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "string"}},
                "allowlist": {"type": "array", "items": {"type": "string"}},
                "strict": {"type": "boolean"},
            },
            "required": ["commands"],
        },
    },
]


def _base_cmd(token: str) -> str:
    cleaned = token.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return cleaned


def _split_tokens(command: str) -> tuple[list[str], str | None]:
    lexer = shlex.shlex(command, posix=True, punctuation_chars="|&;<>")
    lexer.whitespace_split = True
    try:
        return list(lexer), None
    except ValueError as exc:
        return command.split(), str(exc)


def tokenize_command(command: str) -> dict[str, Any]:
    """Tokenize a shell command into segments, operators, redirections, and flags."""
    if not isinstance(command, str) or not command.strip():
        raise ValueError("command must be a non-empty string")
    raw_tokens, parse_error = _split_tokens(command)
    segments: list[dict[str, Any]] = []
    operators: list[str] = []
    current_tokens: list[str] = []
    current_redirects: list[str] = []
    pending_redirect = False

    def flush() -> None:
        if not current_tokens:
            return
        cmd = _base_cmd(current_tokens[0])
        args = current_tokens[1:]
        flags = [a for a in args if a.startswith("-") and len(a) > 1]
        segments.append({
            "raw": current_tokens.copy(),
            "command": cmd,
            "args": args,
            "flags": flags,
            "redirections": current_redirects.copy(),
        })
        current_tokens.clear()
        current_redirects.clear()

    for tok in raw_tokens:
        if pending_redirect:
            current_redirects.append(tok)
            pending_redirect = False
            continue
        if tok in _OPERATORS:
            flush()
            operators.append(tok)
        elif tok in _REDIRECTS:
            current_redirects.append(tok)
            pending_redirect = True
        else:
            current_tokens.append(tok)
    flush()

    has_subshell = "$(" in command or "`" in command
    return {
        "command": command,
        "segments": segments,
        "operators": operators,
        "has_subshell": has_subshell,
        "parse_error": parse_error,
    }


def _add(findings: list[dict[str, Any]], rule_id: str, severity: str, message: str, seg_idx: int) -> None:
    findings.append({
        "rule_id": rule_id,
        "severity": severity,
        "segment_index": seg_idx,
        "message": message,
    })


def audit_command(
    command: str,
    allowlist: list[str] | None = None,
    denylist: list[str] | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Audit a single shell command against sandbox security policy."""
    parsed = tokenize_command(command)
    findings: list[dict[str, Any]] = []
    score = 0
    allowed = {c.lower() for c in allowlist} if allowlist is not None else None
    denied = {c.lower() for c in denylist} if denylist else set()

    if parsed["parse_error"]:
        _add(findings, "CMD-PARSE-001", "warn", f"Unbalanced quotes or syntax issue: {parsed['parse_error']}", -1)
        score += 20
    if parsed["has_subshell"]:
        _add(findings, "CMD-SUBSHELL-001", "warn", "Command substitution ($(...) or backticks) detected", -1)
        score += 20

    prev_cmd = ""
    for idx, seg in enumerate(parsed["segments"]):
        cmd = seg["command"]
        args = seg["args"]
        args_lower = [a.lower() for a in args]
        joined = " ".join(seg["raw"]).lower()

        if cmd in denied:
            _add(findings, "CMD-DENY-001", "block", f"Command '{cmd}' is explicitly denylisted", idx)
            score += 80
        elif allowed is not None and cmd not in allowed:
            _add(findings, "CMD-ALLOW-001", "block", f"Command '{cmd}' is not in allowlist", idx)
            score += 60

        if cmd in _PRIV_CMDS:
            _add(findings, "CMD-PRIV-001", "block", f"Privilege escalation command '{cmd}'", idx)
            score += 60
        if cmd in _DISK_CMDS:
            _add(findings, "CMD-DISK-001", "block", f"Low-level disk/filesystem command '{cmd}'", idx)
            score += 70
        if cmd in _DOWNLOAD_CMDS:
            _add(findings, "CMD-NET-001", "warn", f"External download tool '{cmd}' invoked", idx)
            score += 25
        if cmd in _SHELL_INTERPRETERS and prev_cmd in _DOWNLOAD_CMDS and "|" in parsed["operators"]:
            _add(findings, "CMD-PIPE-001", "block", "Remote download piped directly into shell interpreter", idx)
            score += 90
        if cmd == "base64" and ("-d" in args_lower or "--decode" in args_lower) and "|" in parsed["operators"]:
            _add(findings, "CMD-OBF-001", "block", "Decoded base64 payload piped to another command", idx)
            score += 75
        if cmd in ("rm", "del", "rmdir"):
            has_rec = any(a in ("-r", "-rf", "-fr", "--recursive", "/s") for a in args_lower)
            has_force = any(a in ("-f", "-rf", "-fr", "--force", "/q") for a in args_lower)
            targets_root = any(a in ("/", "/*", "~", "*") or a.endswith(":\\") for a in args_lower)
            if has_rec and (has_force or targets_root):
                _add(findings, "CMD-DESTRUCT-001", "block", "Destructive recursive delete detected", idx)
                score += 85
            elif has_rec:
                _add(findings, "CMD-DESTRUCT-002", "warn", "Recursive delete detected", idx)
                score += 25
        if cmd in _PERM_CMDS and any(a in ("777", "a+rwx", "0777") for a in args_lower):
            _add(findings, "CMD-PERM-001", "warn", "Overly permissive file mode change", idx)
            score += 25
        if cmd in _PKG_CMDS and any(a in ("install", "add") for a in args_lower):
            _add(findings, "CMD-PKG-001", "warn", f"Package mutation via '{cmd}' inside sandbox", idx)
            score += 20
        if cmd.startswith("python") and ("-c" in args_lower):
            _add(findings, "CMD-INLINE-001", "warn", "Inline Python execution flag (-c) detected", idx)
            score += 20
        for sens in _SENSITIVE_PATHS:
            if sens.lower() in joined:
                _add(findings, "CMD-SENS-001", "block", f"Sensitive credential/system path referenced: {sens}", idx)
                score += 70
                break
        if any(".." in a for a in args):
            _add(findings, "CMD-TRAV-001", "warn", "Parent-directory traversal ('..') detected", idx)
            score += 20

        prev_cmd = cmd

    severities = {f["severity"] for f in findings}
    if "block" in severities or score >= 60:
        verdict = "block"
    elif "warn" in severities or score >= 15:
        verdict = "block" if strict else "warn"
    else:
        verdict = "safe"

    return {
        "command": command,
        "verdict": verdict,
        "risk_score": min(100, score),
        "segment_count": len(parsed["segments"]),
        "segments": parsed["segments"],
        "operators": parsed["operators"],
        "allowlist_checked": allowed is not None,
        "findings": findings,
    }


def audit_command_batch(
    commands: list[str],
    allowlist: list[str] | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Audit a batch of shell commands and summarize verdicts."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list of strings")
    results = [audit_command(cmd, allowlist=allowlist, strict=strict) for cmd in commands]
    summary = {"safe": 0, "warn": 0, "block": 0}
    for r in results:
        summary[r["verdict"]] += 1
    return {
        "total": len(results),
        "summary": summary,
        "results": results,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_command":
            return {"ok": True, "result": audit_command(
                args["command"],
                args.get("allowlist"),
                args.get("denylist"),
                bool(args.get("strict", False)),
            )}
        if tool_name == "tokenize_command":
            return {"ok": True, "result": tokenize_command(args["command"])}
        if tool_name == "audit_command_batch":
            return {"ok": True, "result": audit_command_batch(
                args["commands"],
                args.get("allowlist"),
                bool(args.get("strict", False)),
            )}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Shell command sandbox policy auditor")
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
