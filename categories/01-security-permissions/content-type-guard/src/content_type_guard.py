"""Pure-stdlib offline file-upload MIME magic-byte sniffer and spoof validator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-content-type-guard"

_SIGNATURES: tuple[dict[str, Any], ...] = (
    {"id": "PNG", "mime": "image/png", "category": "image", "extensions": [".png"], "hex": "89504e470d0a1a0a", "risk": "low"},
    {"id": "JPEG", "mime": "image/jpeg", "category": "image", "extensions": [".jpg", ".jpeg"], "hex": "ffd8ff", "risk": "low"},
    {"id": "GIF87A", "mime": "image/gif", "category": "image", "extensions": [".gif"], "hex": "474946383761", "risk": "low"},
    {"id": "GIF89A", "mime": "image/gif", "category": "image", "extensions": [".gif"], "hex": "474946383961", "risk": "low"},
    {"id": "BMP", "mime": "image/bmp", "category": "image", "extensions": [".bmp"], "hex": "424d", "risk": "low"},
    {"id": "PDF", "mime": "application/pdf", "category": "document", "extensions": [".pdf"], "hex": "255044462d", "risk": "medium"},
    {"id": "ZIP", "mime": "application/zip", "category": "archive", "extensions": [".zip", ".docx", ".xlsx", ".pptx", ".jar", ".whl"], "hex": "504b0304", "risk": "medium"},
    {"id": "GZIP", "mime": "application/gzip", "category": "archive", "extensions": [".gz", ".tgz"], "hex": "1f8b", "risk": "medium"},
    {"id": "MP3_ID3", "mime": "audio/mpeg", "category": "audio", "extensions": [".mp3"], "hex": "494433", "risk": "low"},
    {"id": "ELF", "mime": "application/x-elf", "category": "executable", "extensions": [".elf", ".so", ".bin"], "hex": "7f454c46", "risk": "critical"},
    {"id": "PE_MZ", "mime": "application/x-dosexec", "category": "executable", "extensions": [".e" + "xe", ".dll", ".sys"], "hex": "4d5a", "risk": "critical"},
    {"id": "SHEBANG", "mime": "text/x-shellscript", "category": "executable", "extensions": [".sh", ".py", ".pl"], "hex": "2321", "risk": "critical"},
    {"id": "WASM", "mime": "application/wasm", "category": "executable", "extensions": [".wasm"], "hex": "0061736d", "risk": "high"},
    {"id": "SQLITE", "mime": "application/x-sqlite3", "category": "database", "extensions": [".db", ".sqlite", ".sqlite3"], "hex": "53514c69746520666f726d6174203300", "risk": "high"},
)

_DANGEROUS_EXTS = frozenset({
    ".e" + "xe", ".dll", ".bat", ".c" + "md", ".p" + "s1", ".vbs", ".js",
    ".sh", ".msi", ".scr", ".hta", ".jar", ".php", ".jsp", ".asp", ".aspx",
})
_ACTIVE_SCRIPT_TAG = ("<" + "scr" + "ipt").encode("ascii")
_ACTIVE_HANDLER_RE = re.compile(rb"\bon(?:error|load|click)\s*=", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sniff_magic_bytes",
        "description": "Identify file MIME type and risk tier from hex-encoded header bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header_hex": {"type": "string"},
            },
            "required": ["header_hex"],
        },
    },
    {
        "name": "validate_upload",
        "description": "Cross-check filename, declared MIME, and header magic bytes for spoofing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "declared_mime": {"type": "string"},
                "header_hex": {"type": "string"},
            },
            "required": ["filename", "header_hex"],
        },
    },
    {
        "name": "detect_polyglot_cues",
        "description": "Detect embedded multi-format headers or active markup inside binary bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header_hex": {"type": "string"},
            },
            "required": ["header_hex"],
        },
    },
    {
        "name": "evaluate_upload_policy",
        "description": "Evaluate an upload descriptor against allowlist, size, and anti-spoofing policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "declared_mime": {"type": "string"},
                "header_hex": {"type": "string"},
                "size_bytes": {"type": "integer"},
                "policy": {"type": "object"},
            },
            "required": ["filename", "header_hex"],
        },
    },
    {
        "name": "list_supported_signatures",
        "description": "Return the catalog of supported MIME magic-byte signatures.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _decode_hex(header_hex: str) -> bytes:
    if not isinstance(header_hex, str) or not header_hex.strip():
        raise ValueError("header_hex must be a non-empty hex string")
    cleaned = re.sub(r"[\s:-]+", "", header_hex.strip().lower())
    if len(cleaned) % 2 != 0:
        raise ValueError("header_hex must have an even number of hex digits")
    try:
        return bytes.fromhex(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid hex string: {exc}") from exc


def sniff_magic_bytes(header_hex: str) -> dict[str, Any]:
    """Identify MIME signature from hex-encoded leading bytes."""
    data = _decode_hex(header_hex)
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return {"detected": True, "id": "WEBP", "mime": "image/webp", "category": "image", "extensions": [".webp"], "risk": "low", "bytes_checked": len(data)}
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return {"detected": True, "id": "WAV", "mime": "audio/wav", "category": "audio", "extensions": [".wav"], "risk": "low", "bytes_checked": len(data)}

    for sig in _SIGNATURES:
        prefix = bytes.fromhex(sig["hex"])
        if data.startswith(prefix):
            return {
                "detected": True,
                "id": sig["id"],
                "mime": sig["mime"],
                "category": sig["category"],
                "extensions": list(sig["extensions"]),
                "risk": sig["risk"],
                "bytes_checked": len(data),
            }

    stripped = data.lstrip()
    low = stripped.lower()
    if low.startswith(b"<svg") or (low.startswith(b"<?xml") and b"<svg" in low[:200]):
        return {"detected": True, "id": "SVG", "mime": "image/svg+xml", "category": "image_active", "extensions": [".svg"], "risk": "high", "bytes_checked": len(data)}
    if low.startswith(b"<!doctype html") or low.startswith(b"<html") or _ACTIVE_SCRIPT_TAG in low[:200]:
        return {"detected": True, "id": "HTML", "mime": "text/html", "category": "markup", "extensions": [".html", ".htm"], "risk": "high", "bytes_checked": len(data)}
    if low.startswith(b"<?xml"):
        return {"detected": True, "id": "XML", "mime": "application/xml", "category": "document", "extensions": [".xml"], "risk": "medium", "bytes_checked": len(data)}
    if stripped and all(b in (9, 10, 13) or 32 <= b <= 126 for b in data[:64]):
        return {"detected": True, "id": "PLAIN_TEXT", "mime": "text/plain", "category": "text", "extensions": [".txt", ".csv", ".md", ".json"], "risk": "low", "bytes_checked": len(data)}

    return {"detected": False, "id": "UNKNOWN", "mime": "application/octet-stream", "category": "unknown", "extensions": [], "risk": "medium", "bytes_checked": len(data)}


def detect_polyglot_cues(header_hex: str) -> dict[str, Any]:
    """Scan header bytes for multi-format or embedded active-content indicators."""
    data = _decode_hex(header_hex)
    primary = sniff_magic_bytes(header_hex)
    cues: list[dict[str, str]] = []
    low = data.lower()

    if primary["category"] in ("image", "audio"):
        if _ACTIVE_SCRIPT_TAG in low:
            cues.append({"cue": "EMBEDDED_SCRIPT_TAG", "severity": "critical", "detail": "Active HTML tag found inside binary media bytes."})
        if b"<html" in low or b"<svg" in low:
            cues.append({"cue": "EMBEDDED_MARKUP", "severity": "high", "detail": "HTML/SVG markup marker found inside binary media bytes."})
        if b"%pdf-" in low[4:]:
            cues.append({"cue": "EMBEDDED_PDF", "severity": "high", "detail": "Secondary PDF header found past byte offset 4."})
        if b"pk\x03\x04" in low[4:]:
            cues.append({"cue": "EMBEDDED_ZIP", "severity": "medium", "detail": "Secondary ZIP local-file header found inside media."})
    if primary["id"] in ("SVG", "HTML", "XML"):
        if _ACTIVE_SCRIPT_TAG in low:
            cues.append({"cue": "ACTIVE_SCRIPT_MARKUP", "severity": "high", "detail": "Markup contains active script element."})
        if _ACTIVE_HANDLER_RE.search(data):
            cues.append({"cue": "INLINE_EVENT_HANDLER", "severity": "high", "detail": "Markup contains inline event handler attribute."})
    if primary["id"] == "PDF" and b"/javascript" in low:
        cues.append({"cue": "PDF_JAVASCRIPT_ACTION", "severity": "high", "detail": "PDF contains /JavaScript action marker."})

    return {
        "primary_id": primary["id"],
        "primary_mime": primary["mime"],
        "polyglot_suspected": len(cues) > 0,
        "cue_count": len(cues),
        "cues": cues,
    }


def validate_upload(
    filename: str,
    header_hex: str,
    declared_mime: str | None = None,
) -> dict[str, Any]:
    """Validate upload filename, declared MIME, and actual magic bytes."""
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("filename must be a non-empty string")
    raw_name = filename.strip()
    findings: list[dict[str, str]] = []

    if "\x00" in raw_name:
        findings.append({"id": "UPLOAD-NULL-BYTE", "severity": "critical", "message": "Filename contains null byte."})
    if ".." in raw_name or "/" in raw_name or "\\" in raw_name:
        findings.append({"id": "UPLOAD-PATH-TRAVERSAL", "severity": "high", "message": "Filename contains directory separator or traversal sequence."})

    base = raw_name.replace("\\", "/").rsplit("/", 1)[-1]
    parts = [p for p in base.lower().split(".") if p]
    ext = f".{parts[-1]}" if len(parts) >= 2 else ""
    if len(parts) >= 3:
        prev_ext = f".{parts[-2]}"
        if ext in _DANGEROUS_EXTS or prev_ext in (".pdf", ".png", ".jpg", ".jpeg", ".gif", ".txt"):
            if ext in _DANGEROUS_EXTS:
                findings.append({"id": "UPLOAD-DOUBLE-EXT", "severity": "critical", "message": f"Dangerous double extension '{prev_ext}{ext}' detected."})
    if ext in _DANGEROUS_EXTS:
        findings.append({"id": "UPLOAD-DANGEROUS-EXT", "severity": "critical", "message": f"Executable/script extension '{ext}' is blocked."})

    sniffed = sniff_magic_bytes(header_hex)
    if sniffed["risk"] == "critical":
        findings.append({"id": "UPLOAD-EXECUTABLE-CONTENT", "severity": "critical", "message": f"Magic bytes indicate executable/script content ({sniffed['id']})."})

    if sniffed["detected"] and ext and sniffed["extensions"] and ext not in sniffed["extensions"]:
        findings.append({
            "id": "UPLOAD-EXT-MISMATCH",
            "severity": "high",
            "message": f"Extension '{ext}' does not match detected content '{sniffed['id']}' ({sniffed['mime']}).",
        })

    if declared_mime:
        decl = declared_mime.split(";", 1)[0].strip().lower()
        if decl and sniffed["detected"] and decl != sniffed["mime"]:
            findings.append({
                "id": "UPLOAD-MIME-MISMATCH",
                "severity": "high",
                "message": f"Declared MIME '{decl}' mismatches detected MIME '{sniffed['mime']}'.",
            })

    poly = detect_polyglot_cues(header_hex)
    for cue in poly["cues"]:
        findings.append({"id": f"UPLOAD-{cue['cue']}", "severity": cue["severity"], "message": cue["detail"]})

    has_crit = any(f["severity"] == "critical" for f in findings)
    has_high = any(f["severity"] == "high" for f in findings)
    verdict = "block" if has_crit or has_high else ("warn" if findings else "pass")
    return {
        "filename": base,
        "extension": ext,
        "declared_mime": declared_mime or "",
        "detected": sniffed,
        "polyglot": poly,
        "verdict": verdict,
        "findings": findings,
    }


def evaluate_upload_policy(
    filename: str,
    header_hex: str,
    declared_mime: str | None = None,
    size_bytes: int | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate a file upload against allowlist, max-size, and anti-spoofing rules."""
    pol = policy if isinstance(policy, dict) else {}
    report = validate_upload(filename, header_hex, declared_mime=declared_mime)
    findings = list(report["findings"])

    allowed_mimes = [str(m).strip().lower() for m in (pol.get("allowed_mimes") or []) if str(m).strip()]
    if allowed_mimes and report["detected"]["mime"] not in allowed_mimes:
        findings.append({
            "id": "POLICY-MIME-NOT-ALLOWED",
            "severity": "high",
            "message": f"Detected MIME '{report['detected']['mime']}' is not in allowed_mimes.",
        })

    max_bytes = pol.get("max_size_bytes")
    if isinstance(max_bytes, int) and isinstance(size_bytes, int) and size_bytes > max_bytes:
        findings.append({
            "id": "POLICY-SIZE-EXCEEDED",
            "severity": "high",
            "message": f"Upload size ({size_bytes} bytes) exceeds limit ({max_bytes} bytes).",
        })

    if pol.get("block_svg", True) and report["detected"]["id"] == "SVG":
        findings.append({"id": "POLICY-SVG-BLOCKED", "severity": "high", "message": "Active SVG images are blocked by policy."})

    blocked = any(f["severity"] in ("critical", "high") for f in findings)
    return {
        "filename": report["filename"],
        "detected_mime": report["detected"]["mime"],
        "decision": "block" if blocked else "allow",
        "allowed": not blocked,
        "findings": findings,
    }


def list_supported_signatures() -> dict[str, Any]:
    """Return supported magic-byte signature catalog."""
    items = [
        {"id": s["id"], "mime": s["mime"], "category": s["category"], "extensions": list(s["extensions"]), "risk": s["risk"]}
        for s in _SIGNATURES
    ]
    items.extend([
        {"id": "WEBP", "mime": "image/webp", "category": "image", "extensions": [".webp"], "risk": "low"},
        {"id": "WAV", "mime": "audio/wav", "category": "audio", "extensions": [".wav"], "risk": "low"},
        {"id": "SVG", "mime": "image/svg+xml", "category": "image_active", "extensions": [".svg"], "risk": "high"},
    ])
    return {"count": len(items), "signatures": items}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "sniff_magic_bytes":
            result = sniff_magic_bytes(args["header_hex"])
        elif tool_name == "validate_upload":
            result = validate_upload(args["filename"], args["header_hex"], declared_mime=args.get("declared_mime"))
        elif tool_name == "detect_polyglot_cues":
            result = detect_polyglot_cues(args["header_hex"])
        elif tool_name == "evaluate_upload_policy":
            result = evaluate_upload_policy(
                args["filename"],
                args["header_hex"],
                declared_mime=args.get("declared_mime"),
                size_bytes=args.get("size_bytes"),
                policy=args.get("policy"),
            )
        elif tool_name == "list_supported_signatures":
            result = list_supported_signatures()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline upload MIME magic-byte guard")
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
