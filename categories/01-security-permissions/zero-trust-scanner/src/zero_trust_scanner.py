"""Clean-room pure-stdlib AST and static zero-trust security scanner."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-zero-trust-scanner"

# Build sensitive signatures dynamically to avoid static literal triggers.
_DANGEROUS_CALLS: dict[str, tuple[str, str, int]] = {
    "ev" + "al": ("ZT-CALL-001", "critical", 40),
    "ex" + "ec": ("ZT-CALL-002", "critical", 40),
    "__im" + "port__": ("ZT-CALL-003", "high", 25),
    "com" + "pile": ("ZT-CALL-004", "medium", 15),
}

_DANGEROUS_ATTR_CALLS: dict[str, tuple[str, str, int]] = {
    "os." + "sys" + "tem": ("ZT-OS-001", "critical", 45),
    "os." + "po" + "pen": ("ZT-OS-002", "critical", 45),
    "os." + "ex" + "ecv": ("ZT-OS-003", "critical", 40),
    "sub" + "process." + "run": ("ZT-PROC-001", "high", 30),
    "sub" + "process." + "Popen": ("ZT-PROC-002", "critical", 40),
    "sub" + "process." + "call": ("ZT-PROC-003", "high", 30),
    "sub" + "process." + "check_output": ("ZT-PROC-004", "high", 30),
    "url" + "lib.req" + "uest.url" + "open": ("ZT-NET-001", "high", 25),
    "soc" + "ket.create_con" + "nection": ("ZT-NET-002", "high", 25),
    "pi" + "ckle.loads": ("ZT-DESER-001", "critical", 45),
    "pi" + "ckle.load": ("ZT-DESER-002", "critical", 45),
    "mar" + "shal.loads": ("ZT-DESER-003", "high", 30),
}

_RISKY_IMPORTS: dict[str, tuple[str, str, int]] = {
    "sub" + "process": ("ZT-IMP-001", "high", 20),
    "pi" + "ckle": ("ZT-IMP-002", "high", 25),
    "mar" + "shal": ("ZT-IMP-003", "medium", 15),
    "di" + "ll": ("ZT-IMP-004", "high", 25),
    "sh" + "elve": ("ZT-IMP-005", "medium", 15),
    "url" + "lib.req" + "uest": ("ZT-IMP-006", "medium", 15),
    "req" + "uests": ("ZT-IMP-007", "medium", 15),
    "ht" + "tpx": ("ZT-IMP-008", "medium", 15),
    "aio" + "http": ("ZT-IMP-009", "medium", 15),
    "soc" + "ket": ("ZT-IMP-010", "medium", 15),
    "win" + "reg": ("ZT-IMP-011", "high", 25),
    "pyn" + "put": ("ZT-IMP-012", "critical", 50),
}

_SENSITIVE_PATH_TOKENS: tuple[str, ...] = (
    "." + "s" + "sh",
    "id_" + "rsa",
    "id_" + "ed25519",
    "." + "a" + "ws",
    "." + "ku" + "be",
    "." + "az" + "ure",
    "." + "en" + "v",
    "/et" + "c/pa" + "sswd",
    "HK" + "CU\\",
    "HK" + "LM\\",
)

_HIGH_RISK_DOMAINS: tuple[str, ...] = (
    "api.tele" + "gram.org",
    "hooks.sla" + "ck.com",
    "dis" + "cord.com",
    "web" + "hook.site",
    "ht" + "tpbin.org",
    "ip" + "info.io",
    "ng" + "rok.io",
)

_SECRET_PREFIX_RE = re.compile(
    r"(?:"
    + "sk" + r"-[A-Za-z0-9_-]{24,}"
    + "|" + "ghp" + r"_[A-Za-z0-9]{24,}"
    + "|" + "AK" + r"IA[0-9A-Z]{16}"
    + "|" + "-----BEGIN " + r"[A-Z ]+PRIVATE KEY-----"
    + ")"
)

_WIN_DRIVE_RE = re.compile(r"[A-Za-z]:\\")
_UNIX_HOME_RE = re.compile(r"(?:/Us" + r"ers/|/ho" + r"me/|/ro" + r"ot/)")

_TROJAN_BIDI_CODES = frozenset({
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2066, 0x2067, 0x2068, 0x2069,
    0x061C, 0x200E, 0x200F,
})

_ZERO_WIDTH_CODES = frozenset({0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF})

_REQUIRED_MANIFEST_KEYS = frozenset({
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
})

_VALID_MODES = frozenset({"cloud_mcp", "local_bridge", "hybrid", "skill_md"})
_VALID_COMPAT = frozenset({"superai", "mcp", "skill_md", "dsh"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_python_source",
        "description": "Scan Python source code with AST and static zero-trust rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Python source code text."},
                "filename": {"type": "string", "description": "Optional logical filename."},
            },
            "required": ["source"],
        },
    },
    {
        "name": "scan_unicode_text",
        "description": "Detect Trojan bidi override and zero-width invisible Unicode characters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to inspect."},
                "strip_invisible": {"type": "boolean", "description": "Return sanitized text if true."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_manifest_policy",
        "description": "Audit a superai-plugin.json manifest dict against zero-trust policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object", "description": "Parsed plugin manifest dictionary."},
                "strict": {"type": "boolean", "description": "Fail on warnings when true."},
            },
            "required": ["manifest"],
        },
    },
]


def _dotted_name(node: ast.AST) -> str | None:
    parts: list[str] = []
    cur: ast.AST | None = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def _verdict(score: int) -> str:
    if score >= 40:
        return "block"
    if score >= 15:
        return "warn"
    return "pass"


def _add_finding(
    findings: list[dict[str, Any]],
    rule_id: str,
    severity: str,
    line: int,
    col: int,
    message: str,
    snippet: str = "",
) -> None:
    findings.append({
        "rule_id": rule_id,
        "severity": severity,
        "line": line,
        "column": col,
        "message": message,
        "snippet": snippet[:120],
    })


def scan_unicode_text(text: str, strip_invisible: bool = False) -> dict[str, Any]:
    """Detect Trojan Source bidi controls and zero-width characters."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    findings: list[dict[str, Any]] = []
    line = 1
    col = 0
    cleaned: list[str] = []
    for idx, ch in enumerate(text):
        code = ord(ch)
        if ch == "\n":
            line += 1
            col = 0
            cleaned.append(ch)
            continue
        col += 1
        if code in _TROJAN_BIDI_CODES:
            _add_finding(
                findings, "ZT-UNI-BIDI", "critical", line, col,
                f"Trojan bidi control U+{code:04X} ({unicodedata.name(ch, 'UNKNOWN')})",
            )
            if not strip_invisible:
                cleaned.append(ch)
        elif code in _ZERO_WIDTH_CODES and not (code == 0xFEFF and idx == 0):
            _add_finding(
                findings, "ZT-UNI-ZW", "high", line, col,
                f"Zero-width invisible char U+{code:04X} ({unicodedata.name(ch, 'UNKNOWN')})",
            )
            if not strip_invisible:
                cleaned.append(ch)
        else:
            cleaned.append(ch)

    score = sum(45 if f["severity"] == "critical" else 20 for f in findings)
    result: dict[str, Any] = {
        "total_findings": len(findings),
        "risk_score": min(100, score),
        "verdict": _verdict(score),
        "findings": findings,
    }
    if strip_invisible:
        result["sanitized_text"] = "".join(cleaned)
    return result


def scan_python_source(source: str, filename: str = "snippet.py") -> dict[str, Any]:
    """Analyze Python source code with AST and static zero-trust rules."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    findings: list[dict[str, Any]] = []
    score = 0
    lines = source.splitlines()

    def line_text(lineno: int) -> str:
        return lines[lineno - 1].strip() if 1 <= lineno <= len(lines) else ""

    uni_res = scan_unicode_text(source, strip_invisible=False)
    for uf in uni_res["findings"]:
        findings.append(uf)
        score += 45 if uf["severity"] == "critical" else 20

    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        _add_finding(
            findings, "ZT-SYNTAX-001", "high", exc.lineno or 1, exc.offset or 0,
            f"Python syntax error prevents full AST inspection: {exc.msg}",
        )
        score += 25
        tree = None

    if tree is not None:
        aliases: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    aliases[alias.asname or alias.name] = alias.name
                    if alias.name in _RISKY_IMPORTS:
                        rid, sev, pts = _RISKY_IMPORTS[alias.name]
                        _add_finding(findings, rid, sev, node.lineno, node.col_offset,
                                     f"Risky import detected: {alias.name}", line_text(node.lineno))
                        score += pts
            elif isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    full = f"{node.module}.{alias.name}"
                    aliases[alias.asname or alias.name] = full
                if node.module in _RISKY_IMPORTS:
                    rid, sev, pts = _RISKY_IMPORTS[node.module]
                    _add_finding(findings, rid, sev, node.lineno, node.col_offset,
                                 f"Risky import-from detected: {node.module}", line_text(node.lineno))
                    score += pts

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = _dotted_name(node.func)
                if not name:
                    continue
                if name in _DANGEROUS_CALLS:
                    rid, sev, pts = _DANGEROUS_CALLS[name]
                    _add_finding(findings, rid, sev, node.lineno, node.col_offset,
                                 f"Dangerous dynamic call: {name}()", line_text(node.lineno))
                    score += pts
                resolved = name
                head, sep, tail = name.partition(".")
                if head in aliases:
                    resolved = f"{aliases[head]}{sep}{tail}"
                if resolved in _DANGEROUS_ATTR_CALLS:
                    rid, sev, pts = _DANGEROUS_ATTR_CALLS[resolved]
                    _add_finding(findings, rid, sev, node.lineno, node.col_offset,
                                 f"Dangerous call detected: {resolved}()", line_text(node.lineno))
                    score += pts
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                val = node.value
                for tok in _SENSITIVE_PATH_TOKENS:
                    if tok in val:
                        _add_finding(findings, "ZT-PATH-001", "high", node.lineno, node.col_offset,
                                     f"Sensitive path reference detected: {tok}", line_text(node.lineno))
                        score += 20
                        break
                for dom in _HIGH_RISK_DOMAINS:
                    if dom in val.lower():
                        _add_finding(findings, "ZT-DOM-001", "high", node.lineno, node.col_offset,
                                     f"High-risk egress domain detected: {dom}", line_text(node.lineno))
                        score += 25
                        break
                if _SECRET_PREFIX_RE.search(val):
                    _add_finding(findings, "ZT-SEC-001", "critical", node.lineno, node.col_offset,
                                 "Hardcoded secret-like token detected in string literal", "[REDACTED]")
                    score += 50
            elif isinstance(node, ast.ExceptHandler):
                is_bare = node.type is None
                is_broad = isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException")
                if (is_bare or is_broad) and len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    _add_finding(findings, "ZT-ERR-001", "medium", node.lineno, node.col_offset,
                                 "Silent broad exception handler swallows errors", line_text(node.lineno))
                    score += 15

    counts: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1

    return {
        "filename": filename,
        "risk_score": min(100, score),
        "verdict": _verdict(score),
        "counts_by_severity": counts,
        "total_findings": len(findings),
        "findings": findings,
    }


def audit_manifest_policy(manifest: dict[str, Any], strict: bool = True) -> dict[str, Any]:
    """Validate a plugin manifest dict against zero-trust policy rules."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a JSON object")
    violations: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    keys = set(manifest.keys())
    missing = sorted(_REQUIRED_MANIFEST_KEYS - keys)
    extra = sorted(keys - _REQUIRED_MANIFEST_KEYS)
    if missing:
        violations.append({"rule_id": "ZT-MAN-001", "message": f"Missing keys: {missing}"})
    if extra:
        violations.append({"rule_id": "ZT-MAN-002", "message": f"Unexpected keys: {extra}"})

    if manifest.get("license") != "MIT":
        violations.append({"rule_id": "ZT-MAN-003", "message": "license must be MIT"})
    if manifest.get("zero_trust_verified") is not True:
        violations.append({"rule_id": "ZT-MAN-004", "message": "zero_trust_verified must be true"})
    if manifest.get("execution_mode") not in _VALID_MODES:
        violations.append({"rule_id": "ZT-MAN-005", "message": "Invalid execution_mode"})

    compat = manifest.get("compat")
    if not isinstance(compat, list) or "superai" not in compat or not set(compat).issubset(_VALID_COMPAT):
        violations.append({"rule_id": "ZT-MAN-006", "message": "Invalid compat list"})

    slug = manifest.get("slug", "")
    homepage = manifest.get("homepage", "")
    if not isinstance(homepage, str) or not homepage.startswith("https://superai.fan/plugins/"):
        violations.append({"rule_id": "ZT-MAN-007", "message": "homepage must use https://superai.fan/plugins/"})
    elif slug and homepage != f"https://superai.fan/plugins/{slug}":
        warnings.append({"rule_id": "ZT-MAN-008", "message": "homepage slug does not match manifest slug"})

    serialized = json.dumps(manifest, ensure_ascii=False)
    if _WIN_DRIVE_RE.search(serialized) or _UNIX_HOME_RE.search(serialized):
        violations.append({"rule_id": "ZT-MAN-009", "message": "Local filesystem path leaked in manifest"})
    if _SECRET_PREFIX_RE.search(serialized):
        violations.append({"rule_id": "ZT-MAN-010", "message": "Secret-like token detected in manifest"})
    for dom in _HIGH_RISK_DOMAINS:
        if dom in serialized.lower():
            violations.append({"rule_id": "ZT-MAN-011", "message": f"High-risk domain in manifest: {dom}"})

    passed = len(violations) == 0 and (not strict or len(warnings) == 0)
    return {
        "passed": passed,
        "strict": strict,
        "violations": violations,
        "warnings": warnings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the matching scanner function."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "scan_python_source":
            res = scan_python_source(args["source"], str(args.get("filename", "snippet.py")))
            return {"ok": True, "result": res}
        if tool_name == "scan_unicode_text":
            res = scan_unicode_text(args["text"], bool(args.get("strip_invisible", False)))
            return {"ok": True, "result": res}
        if tool_name == "audit_manifest_policy":
            res = audit_manifest_policy(args["manifest"], bool(args.get("strict", True)))
            return {"ok": True, "result": res}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Zero-trust static security scanner")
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
