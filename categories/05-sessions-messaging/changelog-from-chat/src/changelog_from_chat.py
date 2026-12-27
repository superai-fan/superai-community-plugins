"""Pure-stdlib release-note and Keep-a-Changelog miner from engineering and support threads."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-changelog-from-chat"

_SPEAKER_RE = re.compile(
    r"^\s*(?:\[[^\]]+\]\s*)?(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(?P<text>.+?)\s*$"
)
_RULES: tuple[tuple[str, tuple[str, ...], float], ...] = (
    ("breaking", ("breaking change", "breaking:", "removed legacy", "dropped support", "incompatible", "no longer supports", "破坏性变更", "不再支持", "移除旧版", "不兼容"), 0.90),
    ("deprecated", ("deprecated", "deprecation", "will be removed", "sunset", "废弃", "即将下线", "弃用"), 0.85),
    ("fixed", ("fixed", "bugfix", "hotfix", "resolved issue", "patched", "crash fixed", "regression fixed", "修复", "已解决", "解决崩溃", "补丁"), 0.84),
    ("added", ("shipped", "launched", "added support", "new feature", "released", "introduced", "added ", "新增", "上线", "发布新功能", "支持了"), 0.80),
    ("known_issue", ("known issue", "workaround:", "still investigating", "intermittent issue", "not yet fixed", "已知问题", "临时方案", "尚未修复", "排查中"), 0.82),
)
_STOP_EN = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was", "we", "now"}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "mine_changelog_items",
        "description": "Extract categorized release-note items with confidence scores from a transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "min_confidence": {"type": "number"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "deduplicate_entries",
        "description": "Collapse near-duplicate changelog entries keeping the highest-confidence item.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "suggest_semver_bump",
        "description": "Recommend major, minor, or patch SemVer bump from changelog entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "current_version": {"type": "string"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "filter_by_confidence",
        "description": "Filter changelog entries by minimum confidence and optional categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "min_confidence": {"type": "number"},
                "categories": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "render_keep_a_changelog",
        "description": "Render mined or provided entries as Keep-a-Changelog Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string"},
                "release_date": {"type": "string"},
                "transcript": {"type": "string"},
                "entries": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
            },
        },
    },
]


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.add(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.add(run)
        else:
            for i in range(len(run) - 1):
                out.add(run[i : i + 2])
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def deduplicate_entries(
    entries: list[dict[str, Any]],
    similarity_threshold: float = 0.68,
) -> dict[str, Any]:
    """Collapse near-duplicate changelog entries keeping highest confidence."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    if not (0.2 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.2 and 1.0")
    kept: list[dict[str, Any]] = []
    tsets: list[tuple[str, set[str]]] = []

    for ent in entries:
        if not isinstance(ent, dict) or not str(ent.get("text", "")).strip():
            continue
        cat = str(ent.get("category", "added"))
        ts = _tokens(str(ent["text"]))
        matched = -1
        for idx, (ecat, ets) in enumerate(tsets):
            if ecat == cat and _jaccard(ts, ets) >= similarity_threshold:
                matched = idx
                break
        if matched == -1:
            copy_e = dict(ent)
            copy_e["merged_count"] = 1
            kept.append(copy_e)
            tsets.append((cat, ts))
        else:
            kept[matched]["merged_count"] += 1
            if float(ent.get("confidence", 0.0)) > float(kept[matched].get("confidence", 0.0)):
                kept[matched]["text"] = ent["text"]
                kept[matched]["confidence"] = ent["confidence"]

    return {
        "input_count": len(entries),
        "unique_count": len(kept),
        "duplicates_removed": len(entries) - len(kept),
        "entries": kept,
    }


def mine_changelog_items(transcript: str, min_confidence: float = 0.5) -> dict[str, Any]:
    """Extract categorized release-note entries with confidence scores from a transcript."""
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string")
    raw_entries: list[dict[str, Any]] = []
    for line_no, raw in enumerate(transcript.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        m = _SPEAKER_RE.match(line)
        if m and m.group("speaker").lower() not in ("breaking", "fixed", "added", "deprecated", "note"):
            speaker = m.group("speaker").strip()
            body = m.group("text").strip()
        else:
            speaker = "Team"
            body = line
        if body.endswith("?") or body.endswith("？"):
            continue
        low = body.lower()
        for category, cues, base_conf in _RULES:
            if any(c in low or c in body for c in cues):
                conf = min(0.98, base_conf + (0.06 if re.search(r"(?:#\d+|PR|v\d+\.\d+)", body, re.IGNORECASE) else 0.0))
                if conf >= min_confidence:
                    raw_entries.append({
                        "category": category,
                        "text": body,
                        "speaker": speaker,
                        "line": line_no,
                        "confidence": round(conf, 2),
                    })
                break

    deduped = deduplicate_entries(raw_entries)
    entries = deduped["entries"]
    counts = {cat: sum(1 for e in entries if e["category"] == cat) for cat, _, _ in _RULES}
    return {
        "entry_count": len(entries),
        "duplicates_removed": deduped["duplicates_removed"],
        "counts": counts,
        "entries": entries,
    }


def suggest_semver_bump(
    entries: list[dict[str, Any]],
    current_version: str | None = None,
) -> dict[str, Any]:
    """Recommend major, minor, or patch SemVer bump from changelog entries."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    cats = {str(e.get("category", "")).lower() for e in entries if isinstance(e, dict)}
    if "breaking" in cats:
        bump = "major"
    elif "added" in cats or "deprecated" in cats:
        bump = "minor"
    elif "fixed" in cats:
        bump = "patch"
    else:
        bump = "none"

    next_ver = None
    if current_version:
        mv = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", current_version.strip())
        if mv:
            maj, mi, pa = int(mv.group(1)), int(mv.group(2)), int(mv.group(3))
            if bump == "major":
                next_ver = f"{maj + 1}.0.0"
            elif bump == "minor":
                next_ver = f"{maj}.{mi + 1}.0"
            elif bump == "patch":
                next_ver = f"{maj}.{mi}.{pa + 1}"
            else:
                next_ver = f"{maj}.{mi}.{pa}"
    return {
        "recommended_bump": bump,
        "current_version": current_version,
        "next_version": next_ver,
    }


def filter_by_confidence(
    entries: list[dict[str, Any]],
    min_confidence: float = 0.8,
    categories: list[str] | None = None,
) -> dict[str, Any]:
    """Filter entries by confidence threshold and optional category allowlist."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list of objects")
    allowed = {c.lower() for c in categories} if categories else None
    kept = [
        e for e in entries
        if isinstance(e, dict)
        and float(e.get("confidence", 0.0)) >= min_confidence
        and (allowed is None or str(e.get("category", "")).lower() in allowed)
    ]
    return {"kept_count": len(kept), "entries": kept}


def render_keep_a_changelog(
    version: str = "Unreleased",
    release_date: str = "",
    transcript: str | None = None,
    entries: list[dict[str, Any]] | None = None,
    fmt: str = "markdown",
) -> dict[str, Any]:
    """Render changelog items in Keep-a-Changelog Markdown or JSON format."""
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if entries is None:
        if transcript is None:
            raise ValueError("Provide either entries or transcript")
        item_list = mine_changelog_items(transcript)["entries"]
    else:
        item_list = entries

    bump = suggest_semver_bump(item_list)["recommended_bump"]
    sections = (
        ("Breaking Changes", "breaking"),
        ("Added", "added"),
        ("Deprecated", "deprecated"),
        ("Fixed", "fixed"),
        ("Known Issues", "known_issue"),
    )
    grouped = {cat: [e for e in item_list if str(e.get("category", "")).lower() == cat] for _, cat in sections}

    if fmt == "json":
        obj = {"version": version, "release_date": release_date, "recommended_bump": bump, "sections": grouped}
        return {"format": "json", "recommended_bump": bump, "rendered": json.dumps(obj, ensure_ascii=False, indent=2)}

    header = f"## [{version}]" + (f" - {release_date}" if release_date else "")
    lines = ["# Changelog", "", header]
    for title, cat in sections:
        items = grouped[cat]
        if not items:
            continue
        lines.extend(["", f"### {title}"])
        for it in items:
            lines.append(f"- {it['text']} (conf: {float(it.get('confidence', 0.0)):.2f})")
    return {"format": "markdown", "recommended_bump": bump, "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "mine_changelog_items":
            result = mine_changelog_items(payload["transcript"], float(payload.get("min_confidence", 0.5)))
        elif name == "deduplicate_entries":
            result = deduplicate_entries(payload["entries"], float(payload.get("similarity_threshold", 0.68)))
        elif name == "suggest_semver_bump":
            result = suggest_semver_bump(payload["entries"], payload.get("current_version"))
        elif name == "filter_by_confidence":
            result = filter_by_confidence(
                payload["entries"],
                float(payload.get("min_confidence", 0.8)),
                payload.get("categories"),
            )
        elif name == "render_keep_a_changelog":
            result = render_keep_a_changelog(
                version=str(payload.get("version", "Unreleased")),
                release_date=str(payload.get("release_date", "")),
                transcript=payload.get("transcript"),
                entries=payload.get("entries"),
                fmt=str(payload.get("fmt", "markdown")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Release-note miner from engineering and support threads")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
