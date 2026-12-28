"""Pure-stdlib Python AST docstring style and signature consistency auditor."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-docstr-auditor"

_GOOGLE_PARAM_RE = re.compile(r"^\s{2,}(\*{0,2}[A-Za-z_][A-Za-z0-9_]*)(?:\s*\([^)]*\))?\s*:")
_REST_PARAM_RE = re.compile(r":(?:param|parameter|arg|argument|key|keyword)\s+(?:[A-Za-z0-9_.,\[\] ]+\s+)?(\*{0,2}[A-Za-z_][A-Za-z0-9_]*)\s*:")
_REST_RAISES_RE = re.compile(r":raises?\s+([A-Za-z_][A-Za-z0-9_.]*)\s*:")
_NUMPY_PARAM_RE = re.compile(r"^(\*{0,2}[A-Za-z_][A-Za-z0-9_]*)\s*(?::.*)?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_docstrings",
        "description": "Audit Python docstrings for coverage, style, and signature consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "include_private": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "check_signature_drift",
        "description": "Report only missing, stale, or mismatched parameter, return, and raises docs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "detect_style",
        "description": "Detect docstring style (google, numpy, rest, summary, or empty).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docstring": {"type": "string"},
            },
            "required": ["docstring"],
        },
    },
    {
        "name": "generate_docstring",
        "description": "Generate a Google-style docstring skeleton for functions in a Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_files",
        "description": "Batch-audit docstring coverage and consistency across multiple Python files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "include_private": {"type": "boolean"},
            },
            "required": ["files"],
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in {filename} at line {exc.lineno}: {exc.msg}") from exc


def detect_style(docstring: str) -> dict[str, Any]:
    """Detect whether a docstring follows Google, NumPy, reST, or summary-only style."""
    if not isinstance(docstring, str):
        raise ValueError("docstring must be a string")
    if not docstring.strip():
        return {"style": "empty", "has_params": False, "has_returns": False, "has_raises": False}
    has_rest = bool(_REST_PARAM_RE.search(docstring) or ":returns:" in docstring or ":return:" in docstring or ":raises" in docstring)
    has_numpy = bool(re.search(r"^(?:Parameters|Returns|Raises)\s*\n-{3,}", docstring, re.MULTILINE))
    has_google = bool(re.search(r"^(?:Args|Arguments|Parameters|Returns|Yields|Raises):\s*$", docstring, re.MULTILINE))
    style = "numpy" if has_numpy else ("google" if has_google else ("rest" if has_rest else "summary"))
    info = _parse_docstring_sections(docstring, style)
    return {
        "style": style,
        "has_params": bool(info["params"]),
        "has_returns": info["has_returns"],
        "has_raises": bool(info["raises"]),
        "documented_params": info["params"],
        "documented_raises": info["raises"],
    }


def _parse_docstring_sections(doc: str, style: str) -> dict[str, Any]:
    params: list[str] = []
    raises: list[str] = []
    has_returns = False
    lines = doc.splitlines()

    if style == "rest":
        for m in _REST_PARAM_RE.finditer(doc):
            params.append(m.group(1).lstrip("*"))
        for m in _REST_RAISES_RE.finditer(doc):
            raises.append(m.group(1))
        has_returns = bool(re.search(r":returns?:", doc))
    elif style == "google":
        section = ""
        for ln in lines:
            st = ln.strip()
            if st in ("Args:", "Arguments:", "Parameters:"):
                section = "params"
                continue
            if st in ("Returns:", "Yields:"):
                section = "returns"
                has_returns = True
                continue
            if st == "Raises:":
                section = "raises"
                continue
            if re.match(r"^[A-Z][A-Za-z ]+:\s*$", st):
                section = ""
                continue
            if section == "params":
                pm = _GOOGLE_PARAM_RE.match("  " + ln if not ln.startswith(" ") else ln)
                if pm and ln[:1].isspace():
                    params.append(pm.group(1).lstrip("*"))
            elif section == "raises":
                rm = _GOOGLE_PARAM_RE.match("  " + ln if not ln.startswith(" ") else ln)
                if rm and ln[:1].isspace():
                    raises.append(rm.group(1))
    elif style == "numpy":
        section = ""
        i = 0
        while i < len(lines):
            cur = lines[i].strip()
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if nxt and set(nxt) == {"-"} and len(nxt) >= 3:
                if cur in ("Parameters", "Other Parameters"):
                    section = "params"
                elif cur in ("Returns", "Yields"):
                    section = "returns"
                    has_returns = True
                elif cur == "Raises":
                    section = "raises"
                else:
                    section = ""
                i += 2
                continue
            if section == "params" and lines[i] and not lines[i][0].isspace():
                pm = _NUMPY_PARAM_RE.match(cur)
                if pm:
                    params.append(pm.group(1).lstrip("*"))
            elif section == "raises" and lines[i] and not lines[i][0].isspace() and cur:
                raises.append(cur.split(":", 1)[0].strip())
            i += 1

    return {"params": list(dict.fromkeys(params)), "raises": list(dict.fromkeys(raises)), "has_returns": has_returns}


def _func_params(fn: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> list[str]:
    names = [a.arg for a in list(fn.args.posonlyargs) + list(fn.args.args) + list(fn.args.kwonlyargs)]
    if fn.args.vararg:
        names.append(fn.args.vararg.arg)
    if fn.args.kwarg:
        names.append(fn.args.kwarg.arg)
    if is_method and names and names[0] in ("self", "cls"):
        return names[1:]
    return names


def _has_value_return(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Return) and node.value is not None:
            if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                return True
    return False


def _raised_exceptions(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    exc_names: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Raise) and node.exc is not None:
            if isinstance(node.exc, ast.Call):
                if isinstance(node.exc.func, ast.Name):
                    exc_names.add(node.exc.func.id)
                elif isinstance(node.exc.func, ast.Attribute):
                    exc_names.add(node.exc.func.attr)
            elif isinstance(node.exc, ast.Name):
                exc_names.add(node.exc.id)
    return exc_names


def audit_docstrings(source: str, filename: str = "<string>", include_private: bool = False) -> dict[str, Any]:
    """Audit docstring coverage and signature consistency for a Python source."""
    tree = _parse(source, filename)
    findings: list[dict[str, Any]] = []
    documented = 0
    total_targets = 0
    styles: Counter[str] = Counter()

    def check_fn(fn: ast.FunctionDef | ast.AsyncFunctionDef, qualname: str, is_method: bool) -> None:
        nonlocal documented, total_targets
        if not include_private and fn.name.startswith("_") and fn.name != "__init__":
            return
        total_targets += 1
        doc = ast.get_docstring(fn)
        if not doc:
            findings.append({"code": "DOC001", "severity": "medium", "name": qualname, "line": fn.lineno, "message": f"Missing docstring on '{qualname}'"})
            return
        documented += 1
        style = detect_style(doc)["style"]
        styles[style] += 1
        parsed = _parse_docstring_sections(doc, style)
        sig_params = _func_params(fn, is_method)
        doc_params = parsed["params"]

        if style != "summary" or doc_params:
            for sp in sig_params:
                if sp not in doc_params:
                    findings.append({"code": "DOC002", "severity": "low", "name": qualname, "line": fn.lineno, "message": f"Parameter '{sp}' missing from docstring"})
            for dp in doc_params:
                if dp not in sig_params:
                    findings.append({"code": "DOC003", "severity": "medium", "name": qualname, "line": fn.lineno, "message": f"Stale parameter '{dp}' not in signature"})
            if _has_value_return(fn) and not parsed["has_returns"]:
                findings.append({"code": "DOC004", "severity": "low", "name": qualname, "line": fn.lineno, "message": f"Function '{qualname}' returns a value but lacks Returns doc"})
            for ex in sorted(_raised_exceptions(fn)):
                if ex not in parsed["raises"]:
                    findings.append({"code": "DOC005", "severity": "low", "name": qualname, "line": fn.lineno, "message": f"Raised exception '{ex}' is undocumented"})

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            check_fn(stmt, stmt.name, False)
        elif isinstance(stmt, ast.ClassDef):
            if not include_private and stmt.name.startswith("_"):
                continue
            total_targets += 1
            if ast.get_docstring(stmt):
                documented += 1
            else:
                findings.append({"code": "DOC001", "severity": "medium", "name": stmt.name, "line": stmt.lineno, "message": f"Missing docstring on class '{stmt.name}'"})
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    check_fn(item, f"{stmt.name}.{item.name}", True)

    cov_pct = round((documented / total_targets) * 100.0, 2) if total_targets > 0 else 100.0
    penalty = sum(10 if f["severity"] == "medium" else 4 for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "filename": filename,
        "coverage_pct": cov_pct,
        "documented_count": documented,
        "total_targets": total_targets,
        "score": score,
        "grade": grade,
        "styles": dict(styles),
        "finding_count": len(findings),
        "findings": findings,
    }


def check_signature_drift(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only DOC002-DOC005 signature consistency drift findings."""
    rep = audit_docstrings(source, filename=filename)
    drift = [f for f in rep["findings"] if f["code"] in ("DOC002", "DOC003", "DOC004", "DOC005")]
    return {"filename": filename, "drift_count": len(drift), "findings": drift}


def generate_docstring(source: str) -> dict[str, Any]:
    """Generate Google-style docstring skeletons for top-level functions."""
    tree = _parse(source)
    templates: list[dict[str, str]] = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            params = _func_params(stmt, False)
            lines = [f'"""Summary for {stmt.name}.']
            if params:
                lines.append("")
                lines.append("Args:")
                for p in params:
                    lines.append(f"    {p}: Description of {p}.")
            if _has_value_return(stmt):
                lines.append("")
                lines.append("Returns:")
                lines.append("    Description of return value.")
            excs = sorted(_raised_exceptions(stmt))
            if excs:
                lines.append("")
                lines.append("Raises:")
                for ex in excs:
                    lines.append(f"    {ex}: When condition fails.")
            lines.append('"""')
            templates.append({"name": stmt.name, "docstring": "\n".join(lines)})
    return {"count": len(templates), "templates": templates}


def audit_files(files: dict[str, str], include_private: bool = False) -> dict[str, Any]:
    """Batch-audit docstrings across multiple Python files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    tot_doc = 0
    tot_all = 0
    tot_findings = 0
    per_file: dict[str, dict[str, Any]] = {}
    for fname, src in sorted(files.items()):
        rep = audit_docstrings(src, filename=fname, include_private=include_private)
        tot_doc += rep["documented_count"]
        tot_all += rep["total_targets"]
        tot_findings += rep["finding_count"]
        per_file[fname] = {"coverage_pct": rep["coverage_pct"], "score": rep["score"], "finding_count": rep["finding_count"]}
    return {
        "file_count": len(files),
        "aggregate_coverage_pct": round((tot_doc / tot_all) * 100.0, 2) if tot_all else 100.0,
        "total_findings": tot_findings,
        "files": per_file,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_docstrings":
            result = audit_docstrings(payload["source"], filename=str(payload.get("filename", "<string>")), include_private=bool(payload.get("include_private", False)))
        elif name == "check_signature_drift":
            result = check_signature_drift(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "detect_style":
            result = detect_style(payload["docstring"])
        elif name == "generate_docstring":
            result = generate_docstring(payload["source"])
        elif name == "audit_files":
            result = audit_files(payload["files"], include_private=bool(payload.get("include_private", False)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python docstring auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
