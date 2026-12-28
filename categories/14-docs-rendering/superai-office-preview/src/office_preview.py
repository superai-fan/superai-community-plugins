#!/usr/bin/env python3
"""SuperAI Office Preview — Clean-room pure-stdlib read-only parser for DOCX, XLSX, PPTX & CSV."""

from __future__ import annotations

import argparse
import csv
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-office-preview"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "preview_office_document",
        "description": "Safely extract read-only text, tables, or slide outlines from .docx, .xlsx, .pptx, or .csv without executing macros.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "max_items": {"type": "integer"},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "inspect_office_security",
        "description": "Inspect an OOXML archive (.docx/.xlsx/.pptx) for embedded VBA macros or external relationships.",
        "inputSchema": {
            "type": "object",
            "properties": {"file_path": {"type": "string"}},
            "required": ["file_path"],
        },
    },
]


def _parse_docx(zf: zipfile.ZipFile, max_items: int) -> dict[str, Any]:
    xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for p in root.iter():
        if p.tag.endswith("}p") or p.tag == "p":
            texts = [t.text for t in p.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text]
            line = "".join(texts).strip()
            if line:
                paragraphs.append(line)
                if len(paragraphs) >= max_items:
                    break
    return {"format": "docx", "paragraph_count": len(paragraphs), "markdown": "\n\n".join(paragraphs)}


def _parse_xlsx(zf: zipfile.ZipFile, max_items: int) -> dict[str, Any]:
    shared: list[str] = []
    if "xl/sharedStrings.xml" in zf.namelist():
        sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
        for si in sroot:
            parts = [t.text for t in si.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text]
            shared.append("".join(parts))
    sheets = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
    preview_rows: list[list[str]] = []
    if sheets:
        wroot = ET.fromstring(zf.read(sheets[0]))
        for row in wroot.iter():
            if not (row.tag.endswith("}row") or row.tag == "row"):
                continue
            vals: list[str] = []
            for cell in row:
                ctype = cell.attrib.get("t", "")
                v_el = next((c for c in cell if c.tag.endswith("}v") or c.tag == "v"), None)
                if v_el is not None and v_el.text is not None:
                    if ctype == "s" and v_el.text.isdigit() and int(v_el.text) < len(shared):
                        vals.append(shared[int(v_el.text)])
                    else:
                        vals.append(v_el.text)
                else:
                    inline = [t.text for t in cell.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text]
                    vals.append("".join(inline))
            if vals:
                preview_rows.append(vals)
                if len(preview_rows) >= max_items:
                    break
    md_lines: list[str] = []
    if preview_rows:
        width = max(len(r) for r in preview_rows)
        norm = [r + [""] * (width - len(r)) for r in preview_rows]
        md_lines.append("| " + " | ".join(norm[0]) + " |")
        md_lines.append("| " + " | ".join(["---"] * width) + " |")
        for r in norm[1:]:
            md_lines.append("| " + " | ".join(r) + " |")
    return {"format": "xlsx", "sheet_count": len(sheets), "row_count": len(preview_rows), "markdown": "\n".join(md_lines)}


def _parse_pptx(zf: zipfile.ZipFile, max_items: int) -> dict[str, Any]:
    slides = sorted(n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
    out_slides: list[dict[str, Any]] = []
    for idx, sname in enumerate(slides[:max_items], 1):
        sroot = ET.fromstring(zf.read(sname))
        texts = [t.text.strip() for t in sroot.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text and t.text.strip()]
        out_slides.append({"slide": idx, "lines": texts})
    md = "\n\n".join(f"### Slide {s['slide']}\n" + "\n".join(f"- {ln}" for ln in s["lines"]) for s in out_slides)
    return {"format": "pptx", "slide_count": len(slides), "previewed_slides": len(out_slides), "markdown": md}


def preview_office_document(file_path: str, max_items: int = 50) -> dict[str, Any]:
    p = Path(file_path)
    if not p.is_file():
        return {"ok": False, "error": f"File not found: {p.name}"}
    limit = max(1, min(500, int(max_items)))
    ext = p.suffix.lower()
    if ext in {".csv", ".tsv"}:
        delim = "\t" if ext == ".tsv" else ","
        rows = list(csv.reader(io.StringIO(p.read_text(encoding="utf-8", errors="replace")), delimiter=delim))[:limit]
        md = ""
        if rows:
            w = max(len(r) for r in rows)
            norm = [r + [""] * (w - len(r)) for r in rows]
            md = "\n".join(
                ["| " + " | ".join(norm[0]) + " |", "| " + " | ".join(["---"] * w) + " |"]
                + ["| " + " | ".join(r) + " |" for r in norm[1:]]
            )
        return {"ok": True, "file": p.name, "read_only": True, "format": ext.lstrip("."), "row_count": len(rows), "markdown": md}
    if ext not in {".docx", ".xlsx", ".pptx"}:
        return {"ok": False, "error": f"Unsupported extension: {ext}"}
    with zipfile.ZipFile(p, "r") as zf:
        has_macros = any("vbaproject.bin" in n.lower() for n in zf.namelist())
        if ext == ".docx":
            data = _parse_docx(zf, limit)
        elif ext == ".xlsx":
            data = _parse_xlsx(zf, limit)
        else:
            data = _parse_pptx(zf, limit)
    return {"ok": True, "file": p.name, "read_only": True, "has_macros": has_macros, **data}


def inspect_office_security(file_path: str) -> dict[str, Any]:
    p = Path(file_path)
    if not p.is_file():
        return {"ok": False, "error": f"File not found: {p.name}"}
    with zipfile.ZipFile(p, "r") as zf:
        names = zf.namelist()
        macros = [n for n in names if n.lower().endswith(".bin") or "vba" in n.lower()]
        ext_links = []
        for n in names:
            if n.endswith(".rels"):
                txt = zf.read(n).decode("utf-8", errors="ignore")
                if 'TargetMode="External"' in txt:
                    ext_links.append(n)
    return {
        "ok": True,
        "file": p.name,
        "entry_count": len(names),
        "macro_artifacts": macros,
        "external_rel_files": ext_links,
        "safe_readonly": len(macros) == 0,
    }


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "preview_office_document": preview_office_document,
        "inspect_office_security": inspect_office_security,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Office Preview Clean-Room CLI")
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
