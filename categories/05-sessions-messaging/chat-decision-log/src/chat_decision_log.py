"""Pure-stdlib decision-record extractor and supersession ledger for conversation transcripts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chat-decision-log"

_SPEAKER_RE = re.compile(
    r"^\s*(?:\[(?P<ts>[^\]]+)\]\s*)?(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(?P<text>.+?)\s*$"
)
_DECISION_CUES = (
    "decided", "decision:", "agreed", "approved", "confirmed", "adopted", "settled on",
    "we will use", "let's go with", "signed off", "reversing", "overriding", "superseded",
    "决定", "拍板", "同意", "批准", "确认采用", "达成一致", "结论", "推翻", "改为采用",
)
_REVERSAL_CUES = (
    "reversing", "reversed", "revoke", "rescind", "override", "supersede", "supersedes",
    "instead we decided", "roll back decision", "pivot away", "cancel decision",
    "推翻", "撤回", "替代", "废弃", "改用", "取消原定",
)
_RATIONALE_RE = re.compile(r"(?:\bbecause\b|\bsince\b|\bdue to\b|\brationale[: ]*|因为|由于|原因[:：])\s*([^.;。；\n]{3,120})", re.IGNORECASE)
_ALT_RE = re.compile(r"(?:\binstead of\b|\brather than\b|\balternative[: ]*|\bover\b|而不是|替代|而非)\s*(.+?)(?=\s+(?:because|since|due to|as\b|for\b|while\b)|[.,;。；\n]|$)", re.IGNORECASE)
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_REF_ID_RE = re.compile(r"\b(DEC-\d{3,})\b", re.IGNORECASE)
_NEG_POL_RE = re.compile(r"\b(?:do not|don't|disable|remove|drop|pause|stop|reject|ban|deprecate)\b|不要|禁用|移除|暂停|停止|拒绝|废弃", re.IGNORECASE)
_POS_POL_RE = re.compile(r"\b(?:enable|adopt|keep|approve|allow|use|ship|launch|add)\b|启用|采用|保留|批准|允许|使用|上线|增加", re.IGNORECASE)
_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was",
    "we", "decided", "decision", "agreed", "approved", "instead", "because", "that", "this",
    "reversing", "reversed", "supersede", "supersedes", "override", "revoke", "rescind",
}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_decision_records",
        "description": "Extract structured decision records with rationale, alternatives, owner, and date from a transcript.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "default_date": {"type": "string"},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "build_supersession_ledger",
        "description": "Link reversed or superseded decision records into a chronological ledger.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "decisions": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["decisions"],
        },
    },
    {
        "name": "query_active_decisions",
        "description": "Filter a ledger to currently active decisions by optional keyword or owner.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "object"},
                "keyword": {"type": "string"},
                "owner": {"type": "string"},
            },
            "required": ["ledger"],
        },
    },
    {
        "name": "detect_decision_conflicts",
        "description": "Detect active decisions on the same topic with conflicting polarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "object"},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["ledger"],
        },
    },
    {
        "name": "export_decision_log",
        "description": "Export a decision ledger as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["ledger"],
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


def _polarity(text: str) -> int:
    pos = len(_POS_POL_RE.findall(text))
    neg = len(_NEG_POL_RE.findall(text))
    if neg > pos:
        return -1
    if pos > neg:
        return 1
    return 0


def extract_decision_records(transcript: str, default_date: str | None = None) -> dict[str, Any]:
    """Extract structured decision records with rationale, alternatives, owner, and date."""
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string")
    records: list[dict[str, Any]] = []
    for line_no, raw in enumerate(transcript.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        m_spk = _SPEAKER_RE.match(line)
        if m_spk and m_spk.group("speaker").lower() not in ("decision", "rationale", "note"):
            speaker = m_spk.group("speaker").strip()
            ts = (m_spk.group("ts") or "").strip()
            body = m_spk.group("text").strip()
        else:
            speaker = "Team"
            ts = ""
            body = line

        low = body.lower()
        if not any(cue in low or cue in body for cue in _DECISION_CUES):
            continue

        m_rat = _RATIONALE_RE.search(body)
        m_alt = _ALT_RE.search(body)
        m_dt = _DATE_RE.search(ts) or _DATE_RE.search(body)
        m_ref = _REF_ID_RE.search(body)
        rec_id = f"DEC-{len(records) + 1:03d}"
        is_rev = any(cue in low or cue in body for cue in _REVERSAL_CUES)
        records.append({
            "id": rec_id,
            "text": body,
            "owner": speaker,
            "date": m_dt.group(1) if m_dt else (default_date or ""),
            "rationale": m_rat.group(1).strip() if m_rat else "",
            "alternatives": [m_alt.group(1).strip()] if m_alt else [],
            "supersedes": m_ref.group(1).upper() if m_ref and is_rev else None,
            "reversal_hint": is_rev,
            "source_line": line_no,
        })

    return {
        "decision_count": len(records),
        "decisions": records,
    }


def build_supersession_ledger(
    decisions: list[dict[str, Any]],
    similarity_threshold: float = 0.45,
) -> dict[str, Any]:
    """Build a chronological decision ledger linking superseded or reversed decisions."""
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("decisions must be a non-empty list of objects")
    if not (0.1 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.1 and 1.0")

    entries: list[dict[str, Any]] = []
    for idx, raw in enumerate(decisions, start=1):
        if not isinstance(raw, dict) or not str(raw.get("text", "")).strip():
            continue
        entries.append({
            "id": str(raw.get("id", f"DEC-{idx:03d}")).strip(),
            "text": str(raw["text"]).strip(),
            "owner": str(raw.get("owner", "Team")).strip(),
            "date": str(raw.get("date", "")).strip(),
            "rationale": str(raw.get("rationale", "")).strip(),
            "alternatives": list(raw.get("alternatives", [])),
            "supersedes": str(raw["supersedes"]).strip().upper() if raw.get("supersedes") else None,
            "superseded_by": None,
            "status": "active",
            "reversal_hint": bool(raw.get("reversal_hint", False)),
            "_tokens": _tokens(str(raw["text"])),
        })

    by_id = {e["id"].upper(): e for e in entries}
    links: list[dict[str, str]] = []

    for pos, curr in enumerate(entries):
        target_id = curr["supersedes"]
        if target_id and target_id in by_id and target_id != curr["id"].upper():
            old = by_id[target_id]
            old["status"] = "reversed" if curr["reversal_hint"] or _polarity(curr["text"]) == -_polarity(old["text"]) and _polarity(curr["text"]) != 0 else "superseded"
            old["superseded_by"] = curr["id"]
            links.append({"old_id": old["id"], "new_id": curr["id"], "reason": "explicit_supersedes"})
            continue

        if curr["reversal_hint"] or any(cue in curr["text"].lower() or cue in curr["text"] for cue in _REVERSAL_CUES):
            best_old = None
            best_sim = 0.0
            for prev in entries[:pos]:
                if prev["status"] != "active":
                    continue
                sim = _jaccard(curr["_tokens"], prev["_tokens"])
                if sim >= similarity_threshold and sim > best_sim:
                    best_sim = sim
                    best_old = prev
            if best_old is not None:
                curr["supersedes"] = best_old["id"]
                best_old["status"] = "reversed"
                best_old["superseded_by"] = curr["id"]
                links.append({"old_id": best_old["id"], "new_id": curr["id"], "reason": f"similarity:{round(best_sim, 2)}"})

    clean = [{k: v for k, v in e.items() if k != "_tokens"} for e in entries]
    active_n = sum(1 for e in clean if e["status"] == "active")
    sup_n = len(clean) - active_n
    return {
        "total_decisions": len(clean),
        "active_count": active_n,
        "superseded_count": sup_n,
        "supersession_links": links,
        "decisions": clean,
    }


def query_active_decisions(
    ledger: dict[str, Any],
    keyword: str | None = None,
    owner: str | None = None,
) -> dict[str, Any]:
    """Return active decisions filtered by optional keyword and/or owner."""
    if not isinstance(ledger, dict):
        raise ValueError("ledger must be an object")
    matches: list[dict[str, Any]] = []
    kw_low = keyword.strip().lower() if keyword else ""
    own_low = owner.strip().lower() if owner else ""

    for dec in ledger.get("decisions", []):
        if dec.get("status") != "active":
            continue
        if kw_low and kw_low not in str(dec.get("text", "")).lower() and kw_low not in str(dec.get("rationale", "")).lower():
            continue
        if own_low and own_low != str(dec.get("owner", "")).strip().lower():
            continue
        matches.append(dec)

    return {"match_count": len(matches), "decisions": matches}


def detect_decision_conflicts(
    ledger: dict[str, Any],
    similarity_threshold: float = 0.4,
) -> dict[str, Any]:
    """Flag pairs of active decisions covering the same topic with opposite polarity."""
    if not isinstance(ledger, dict):
        raise ValueError("ledger must be an object")
    active = [d for d in ledger.get("decisions", []) if d.get("status") == "active"]
    toks = [_tokens(str(d.get("text", ""))) for d in active]
    pols = [_polarity(str(d.get("text", ""))) for d in active]
    conflicts: list[dict[str, Any]] = []

    for i in range(len(active)):
        for j in range(i + 1, len(active)):
            sim = _jaccard(toks[i], toks[j])
            if sim >= similarity_threshold and pols[i] * pols[j] == -1:
                conflicts.append({
                    "decision_a": active[i]["id"],
                    "decision_b": active[j]["id"],
                    "similarity": round(sim, 3),
                    "excerpt_a": active[i]["text"][:100],
                    "excerpt_b": active[j]["text"][:100],
                })

    return {"conflict_count": len(conflicts), "conflicts": conflicts}


def export_decision_log(
    ledger: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Decision Log Ledger",
) -> dict[str, Any]:
    """Export a decision ledger as Markdown or JSON."""
    if not isinstance(ledger, dict):
        raise ValueError("ledger must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **ledger}, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Total**: {ledger.get('total_decisions', 0)} | **Active**: {ledger.get('active_count', 0)} | **Superseded/Reversed**: {ledger.get('superseded_count', 0)}",
        "",
        "| ID | Status | Date | Owner | Decision | Rationale | Replaced By |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for d in ledger.get("decisions", []):
        txt = str(d.get("text", "")).replace("|", "\\|")
        rat = str(d.get("rationale", "")).replace("|", "\\|") or "—"
        rep = str(d.get("superseded_by") or "—")
        lines.append(f"| {d['id']} | `{d['status']}` | {d.get('date') or '—'} | {d.get('owner', '')} | {txt} | {rat} | {rep} |")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "extract_decision_records":
            result = extract_decision_records(payload["transcript"], payload.get("default_date"))
        elif name == "build_supersession_ledger":
            result = build_supersession_ledger(payload["decisions"], float(payload.get("similarity_threshold", 0.45)))
        elif name == "query_active_decisions":
            result = query_active_decisions(payload["ledger"], payload.get("keyword"), payload.get("owner"))
        elif name == "detect_decision_conflicts":
            result = detect_decision_conflicts(payload["ledger"], float(payload.get("similarity_threshold", 0.4)))
        elif name == "export_decision_log":
            result = export_decision_log(
                payload["ledger"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Decision Log Ledger")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Decision record extractor and supersession ledger")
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
