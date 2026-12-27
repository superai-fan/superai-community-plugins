"""Pure-stdlib memory fact contradiction detector and SPO triple reconciler."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-fact-conflict-merge"

_VALID_STRATEGIES = frozenset({
    "latest_wins",
    "highest_confidence",
    "source_priority",
    "flag_for_review",
})

_DEFAULT_EXCLUSIVE_PAIRS: tuple[tuple[str, str], ...] = (
    ("prefers", "dislikes"),
    ("likes", "hates"),
    ("works_at", "retired_from"),
    ("lives_in", "relocated_from"),
    ("supports", "opposes"),
    ("enabled", "disabled"),
    ("active", "archived"),
    ("allows", "blocks"),
    ("uses", "avoids"),
)

_DEFAULT_SINGLE_VALUED: frozenset[str] = frozenset({
    "lives_in", "works_at", "role", "title", "timezone", "locale", "language",
    "email_domain", "primary_model", "status", "version", "owner", "theme",
    "budget", "location", "city", "country", "age", "name",
})

_WS_RE = re.compile(r"\s+")
_SLUG_RE = re.compile(r"[\s\-/]+")
_NEG_PREFIX_RE = re.compile(r"^(?:not|never|no longer)\s+", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_facts",
        "description": "Normalize raw subject-predicate-object triples with optional alias maps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "subject_aliases": {"type": "object"},
                "predicate_aliases": {"type": "object"},
                "object_aliases": {"type": "object"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Detect duplicate aliases, direct value conflicts, temporal supersession, and mutually exclusive predicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "subject_aliases": {"type": "object"},
                "predicate_aliases": {"type": "object"},
                "object_aliases": {"type": "object"},
                "single_valued_predicates": {"type": "array", "items": {"type": "string"}},
                "exclusive_pairs": {"type": "array", "items": {"type": "array"}},
                "supersession_gap_seconds": {"type": "number"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "merge_facts",
        "description": "Reconcile conflicting memory facts using a configured strategy and emit canonical facts plus audit trail.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "strategy": {
                    "type": "string",
                    "enum": ["latest_wins", "highest_confidence", "source_priority", "flag_for_review"],
                },
                "source_priority": {"type": "array", "items": {"type": "string"}},
                "subject_aliases": {"type": "object"},
                "predicate_aliases": {"type": "object"},
                "object_aliases": {"type": "object"},
                "single_valued_predicates": {"type": "array", "items": {"type": "string"}},
                "exclusive_pairs": {"type": "array", "items": {"type": "array"}},
                "supersession_gap_seconds": {"type": "number"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "diff_fact_sets",
        "description": "Compare baseline and incoming fact sets into added, unchanged, superseded, and conflicting buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array", "items": {"type": "object"}},
                "incoming": {"type": "array", "items": {"type": "object"}},
                "subject_aliases": {"type": "object"},
                "predicate_aliases": {"type": "object"},
                "object_aliases": {"type": "object"},
                "single_valued_predicates": {"type": "array", "items": {"type": "string"}},
                "exclusive_pairs": {"type": "array", "items": {"type": "array"}},
            },
            "required": ["baseline", "incoming"],
        },
    },
    {
        "name": "summarize_audit",
        "description": "Summarize a merge audit trail by conflict type, resolution strategy, source wins, and review backlog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "audit_trail": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["audit_trail"],
        },
    },
]


def _clean_text(value: Any) -> str:
    """Collapse internal whitespace and trim a string value."""
    return _WS_RE.sub(" ", str(value or "").strip())


def _canonical_key(value: str, alias_map: dict[str, str], snake_case: bool = False) -> tuple[str, bool]:
    """Map a surface string to its canonical form and flag whether an alias applied."""
    cleaned = _clean_text(value).lower()
    if snake_case:
        cleaned = _SLUG_RE.sub("_", cleaned).strip("_")
    mapped = alias_map.get(cleaned)
    if mapped is not None:
        return mapped, (mapped != cleaned)
    return cleaned, False


def _prepare_aliases(raw: dict[str, Any] | None, snake_case: bool = False) -> dict[str, str]:
    """Lowercase and normalize keys/values of a user-provided alias mapping."""
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Alias map must be an object")
    out: dict[str, str] = {}
    for k, v in raw.items():
        nk = _clean_text(k).lower()
        nv = _clean_text(v).lower()
        if snake_case:
            nk = _SLUG_RE.sub("_", nk).strip("_")
            nv = _SLUG_RE.sub("_", nv).strip("_")
        if nk and nv:
            out[nk] = nv
    return out


def _parse_ts(value: Any) -> datetime | None:
    """Parse ISO-8601 timestamp or numeric epoch into UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise ValueError(f"Invalid timestamp value: {value!r}")


def _extract_negation(obj_text: str) -> tuple[str, bool]:
    """Separate a leading negation marker from an object value."""
    match = _NEG_PREFIX_RE.match(obj_text)
    if match:
        return obj_text[match.end() :].strip(), True
    return obj_text, False


def _normalize_single(
    raw: dict[str, Any],
    idx: int,
    subj_aliases: dict[str, str],
    pred_aliases: dict[str, str],
    obj_aliases: dict[str, str],
) -> tuple[dict[str, Any], list[str]]:
    """Normalize a single fact triple dict and collect non-fatal warnings."""
    if not isinstance(raw, dict):
        raise ValueError(f"Fact at index {idx} must be an object")
    warnings: list[str] = []
    fact_id = _clean_text(raw.get("id") or f"fact-{idx + 1}")
    subject_raw = _clean_text(raw.get("subject"))
    predicate_raw = _clean_text(raw.get("predicate"))
    object_raw = _clean_text(raw.get("object"))
    if not subject_raw or not predicate_raw or not object_raw:
        raise ValueError(f"Fact {fact_id} requires non-empty subject, predicate, and object")

    subj_canon, s_aliased = _canonical_key(subject_raw, subj_aliases, snake_case=False)
    pred_canon, p_aliased = _canonical_key(predicate_raw, pred_aliases, snake_case=True)
    obj_lower = object_raw.lower()
    obj_base, is_negated = _extract_negation(obj_lower)
    if raw.get("negated") is True:
        is_negated = True
    obj_canon_base, o_aliased = _canonical_key(obj_base, obj_aliases, snake_case=False)
    obj_canon = f"not {obj_canon_base}" if is_negated else obj_canon_base

    try:
        conf = float(raw.get("confidence", 0.5))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Fact {fact_id} has invalid confidence") from exc
    if conf < 0.0 or conf > 1.0:
        warnings.append(f"{fact_id}: confidence clamped to [0.0, 1.0]")
        conf = max(0.0, min(1.0, conf))

    ts = _parse_ts(raw.get("valid_from") or raw.get("timestamp"))
    source = _clean_text(raw.get("source") or "unknown").lower()
    supersedes_raw = raw.get("supersedes")
    supersedes = _clean_text(supersedes_raw) if supersedes_raw else None

    return {
        "id": fact_id,
        "subject": subject_raw,
        "predicate": predicate_raw,
        "object": object_raw,
        "subject_key": subj_canon,
        "predicate_key": pred_canon,
        "object_key": obj_canon,
        "object_base_key": obj_canon_base,
        "negated": is_negated,
        "confidence": round(conf, 4),
        "source": source,
        "timestamp": ts.isoformat() if ts else None,
        "_ts_dt": ts,
        "supersedes": supersedes,
        "alias_applied": bool(s_aliased or p_aliased or o_aliased),
        "triple_key": f"{subj_canon}|{pred_canon}|{obj_canon}",
        "slot_key": f"{subj_canon}|{pred_canon}",
    }, warnings


def _normalize_list(
    facts: list[dict[str, Any]],
    subject_aliases: dict[str, Any] | None = None,
    predicate_aliases: dict[str, Any] | None = None,
    object_aliases: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Normalize a list of raw facts and reject duplicate fact IDs."""
    if not isinstance(facts, list):
        raise ValueError("facts must be a list")
    sa = _prepare_aliases(subject_aliases, snake_case=False)
    pa = _prepare_aliases(predicate_aliases, snake_case=True)
    oa = _prepare_aliases(object_aliases, snake_case=False)
    normed: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(facts):
        item, item_warns = _normalize_single(raw, idx, sa, pa, oa)
        if item["id"] in seen_ids:
            raise ValueError(f"Duplicate fact id: {item['id']}")
        seen_ids.add(item["id"])
        normed.append(item)
        warnings.extend(item_warns)
    return normed, warnings


def _public_fact(fact: dict[str, Any]) -> dict[str, Any]:
    """Strip private helper fields before returning a fact object."""
    return {k: v for k, v in fact.items() if not k.startswith("_")}


def _build_exclusive_lookup(custom_pairs: list[list[str]] | None) -> set[frozenset[str]]:
    """Build normalized set of mutually exclusive predicate pairs."""
    pairs: set[frozenset[str]] = set()
    for a, b in _DEFAULT_EXCLUSIVE_PAIRS:
        pairs.add(frozenset((a, b)))
    if custom_pairs:
        if not isinstance(custom_pairs, list):
            raise ValueError("exclusive_pairs must be a list of 2-item arrays")
        for pair in custom_pairs:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError("Each exclusive pair must contain exactly two predicates")
            pa = _SLUG_RE.sub("_", _clean_text(pair[0]).lower()).strip("_")
            pb = _SLUG_RE.sub("_", _clean_text(pair[1]).lower()).strip("_")
            if pa and pb and pa != pb:
                pairs.add(frozenset((pa, pb)))
    return pairs


def _is_temporal_supersession(
    a: dict[str, Any],
    b: dict[str, Any],
    gap_seconds: float,
) -> bool:
    """Return True when one fact clearly supersedes the other in time or explicitly."""
    if a["supersedes"] == b["id"] or b["supersedes"] == a["id"]:
        return True
    ta, tb = a["_ts_dt"], b["_ts_dt"]
    if ta is None or tb is None:
        return False
    return abs((ta - tb).total_seconds()) > max(0.0, gap_seconds)


def _find_conflicts(
    normed: list[dict[str, Any]],
    single_valued_predicates: list[str] | None = None,
    exclusive_pairs: list[list[str]] | None = None,
    supersession_gap_seconds: float = 0.0,
) -> list[dict[str, Any]]:
    """Detect all pairwise conflicts across normalized facts."""
    single_valued = set(_DEFAULT_SINGLE_VALUED)
    if single_valued_predicates:
        for pred in single_valued_predicates:
            single_valued.add(_SLUG_RE.sub("_", _clean_text(pred).lower()).strip("_"))
    excl_lookup = _build_exclusive_lookup(exclusive_pairs)

    conflicts: list[dict[str, Any]] = []
    by_subject: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fact in normed:
        by_subject[fact["subject_key"]].append(fact)

    for subj_key, group in sorted(by_subject.items()):
        n = len(group)
        for i in range(n):
            fa = group[i]
            for j in range(i + 1, n):
                fb = group[j]
                if fa["triple_key"] == fb["triple_key"]:
                    is_alias = (
                        fa["subject"] != fb["subject"]
                        or fa["predicate"] != fb["predicate"]
                        or fa["object"] != fb["object"]
                        or fa["alias_applied"]
                        or fb["alias_applied"]
                    )
                    conflicts.append({
                        "type": "duplicate_alias",
                        "severity": "low",
                        "subject_key": subj_key,
                        "predicate_key": fa["predicate_key"],
                        "fact_ids": [fa["id"], fb["id"]],
                        "reason": (
                            "Equivalent SPO triple via alias or casing variation"
                            if is_alias
                            else "Exact duplicate SPO triple"
                        ),
                    })
                    continue

                if fa["predicate_key"] == fb["predicate_key"]:
                    if fa["object_base_key"] == fb["object_base_key"] and fa["negated"] != fb["negated"]:
                        ctype = (
                            "temporal_supersession"
                            if _is_temporal_supersession(fa, fb, supersession_gap_seconds)
                            else "direct_value_conflict"
                        )
                        conflicts.append({
                            "type": ctype,
                            "severity": "medium" if ctype == "temporal_supersession" else "high",
                            "subject_key": subj_key,
                            "predicate_key": fa["predicate_key"],
                            "fact_ids": [fa["id"], fb["id"]],
                            "reason": "Polarity negation conflict on identical object value",
                        })
                    elif fa["predicate_key"] in single_valued:
                        ctype = (
                            "temporal_supersession"
                            if _is_temporal_supersession(fa, fb, supersession_gap_seconds)
                            else "direct_value_conflict"
                        )
                        conflicts.append({
                            "type": ctype,
                            "severity": "medium" if ctype == "temporal_supersession" else "high",
                            "subject_key": subj_key,
                            "predicate_key": fa["predicate_key"],
                            "fact_ids": [fa["id"], fb["id"]],
                            "reason": (
                                f"Single-valued predicate '{fa['predicate_key']}' updated over time"
                                if ctype == "temporal_supersession"
                                else f"Conflicting values '{fa['object']}' vs '{fb['object']}'"
                            ),
                        })
                    continue

                pred_pair = frozenset((fa["predicate_key"], fb["predicate_key"]))
                if pred_pair in excl_lookup and fa["object_base_key"] == fb["object_base_key"]:
                    conflicts.append({
                        "type": "mutually_exclusive_predicate",
                        "severity": "high",
                        "subject_key": subj_key,
                        "predicate_key": f"{fa['predicate_key']}<->{fb['predicate_key']}",
                        "fact_ids": [fa["id"], fb["id"]],
                        "reason": (
                            f"Mutually exclusive predicates '{fa['predicate_key']}' and "
                            f"'{fb['predicate_key']}' target '{fa['object_base_key']}'"
                        ),
                    })
    return conflicts


def _pick_winner(
    candidates: list[dict[str, Any]],
    strategy: str,
    source_rank: dict[str, int],
) -> tuple[dict[str, Any], str]:
    """Select the winning fact from a conflicting cluster according to strategy."""
    def ts_key(f: dict[str, Any]) -> float:
        return f["_ts_dt"].timestamp() if f["_ts_dt"] is not None else float("-inf")

    if strategy == "latest_wins":
        winner = max(
            candidates,
            key=lambda f: (ts_key(f), f["confidence"], -source_rank.get(f["source"], 999), f["id"]),
        )
        return winner, f"Selected latest fact '{winner['id']}' ({winner['timestamp'] or 'no timestamp'})"

    if strategy == "highest_confidence":
        winner = max(
            candidates,
            key=lambda f: (f["confidence"], ts_key(f), -source_rank.get(f["source"], 999), f["id"]),
        )
        return winner, f"Selected highest-confidence fact '{winner['id']}' (conf={winner['confidence']})"

    if strategy == "source_priority":
        winner = min(
            candidates,
            key=lambda f: (source_rank.get(f["source"], 999), -f["confidence"], -ts_key(f), f["id"]),
        )
        return winner, f"Selected priority source '{winner['source']}' via fact '{winner['id']}'"

    raise ValueError(f"Unsupported winner strategy: {strategy}")


def normalize_facts(
    facts: list[dict[str, Any]],
    subject_aliases: dict[str, Any] | None = None,
    predicate_aliases: dict[str, Any] | None = None,
    object_aliases: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize raw SPO triples and return canonical records plus warnings."""
    normed, warnings = _normalize_list(facts, subject_aliases, predicate_aliases, object_aliases)
    return {
        "count": len(normed),
        "warnings": warnings,
        "facts": [_public_fact(f) for f in normed],
    }


def detect_conflicts(
    facts: list[dict[str, Any]],
    subject_aliases: dict[str, Any] | None = None,
    predicate_aliases: dict[str, Any] | None = None,
    object_aliases: dict[str, Any] | None = None,
    single_valued_predicates: list[str] | None = None,
    exclusive_pairs: list[list[str]] | None = None,
    supersession_gap_seconds: float = 0.0,
) -> dict[str, Any]:
    """Detect conflicts among memory facts without mutating or discarding them."""
    normed, warnings = _normalize_list(facts, subject_aliases, predicate_aliases, object_aliases)
    conflicts = _find_conflicts(
        normed,
        single_valued_predicates=single_valued_predicates,
        exclusive_pairs=exclusive_pairs,
        supersession_gap_seconds=supersession_gap_seconds,
    )
    by_type = Counter(c["type"] for c in conflicts)
    return {
        "total_facts": len(normed),
        "conflict_count": len(conflicts),
        "counts_by_type": dict(sorted(by_type.items())),
        "warnings": warnings,
        "conflicts": conflicts,
    }


def _connected_components(ids: list[str], edges: list[tuple[str, str]]) -> list[list[str]]:
    """Group fact IDs connected by conflict relationships."""
    adj: dict[str, set[str]] = {fid: set() for fid in ids}
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    visited: set[str] = set()
    groups: list[list[str]] = []
    for fid in ids:
        if fid in visited:
            continue
        stack = [fid]
        comp: list[str] = []
        visited.add(fid)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in sorted(adj[cur]):
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        groups.append(sorted(comp))
    return groups


def merge_facts(
    facts: list[dict[str, Any]],
    strategy: str = "latest_wins",
    source_priority: list[str] | None = None,
    subject_aliases: dict[str, Any] | None = None,
    predicate_aliases: dict[str, Any] | None = None,
    object_aliases: dict[str, Any] | None = None,
    single_valued_predicates: list[str] | None = None,
    exclusive_pairs: list[list[str]] | None = None,
    supersession_gap_seconds: float = 0.0,
) -> dict[str, Any]:
    """Reconcile facts with the selected strategy and produce canonical facts plus audit trail."""
    if strategy not in _VALID_STRATEGIES:
        raise ValueError(f"strategy must be one of {sorted(_VALID_STRATEGIES)}")
    normed, warnings = _normalize_list(facts, subject_aliases, predicate_aliases, object_aliases)
    conflicts = _find_conflicts(
        normed,
        single_valued_predicates=single_valued_predicates,
        exclusive_pairs=exclusive_pairs,
        supersession_gap_seconds=supersession_gap_seconds,
    )
    by_id = {f["id"]: f for f in normed}
    edges = [(c["fact_ids"][0], c["fact_ids"][1]) for c in conflicts]
    components = _connected_components([f["id"] for f in normed], edges)
    source_rank = {
        _clean_text(src).lower(): idx
        for idx, src in enumerate(source_priority or [])
        if _clean_text(src)
    }

    canonical: list[dict[str, Any]] = []
    review_queue: list[dict[str, Any]] = []
    audit_trail: list[dict[str, Any]] = []

    for comp in components:
        if len(comp) == 1:
            canonical.append(_public_fact(by_id[comp[0]]))
            continue

        comp_set = set(comp)
        comp_conflicts = [c for c in conflicts if c["fact_ids"][0] in comp_set and c["fact_ids"][1] in comp_set]
        conflict_types = sorted({c["type"] for c in comp_conflicts})
        candidates = [by_id[fid] for fid in comp]

        if conflict_types == ["duplicate_alias"]:
            winner, rationale = _pick_winner(
                candidates,
                "highest_confidence" if strategy == "flag_for_review" else strategy,
                source_rank,
            )
            canonical.append(_public_fact(winner))
            audit_trail.append({
                "action": "deduplicated",
                "conflict_types": conflict_types,
                "strategy": strategy,
                "kept_fact_id": winner["id"],
                "kept_source": winner["source"],
                "discarded_fact_ids": [fid for fid in comp if fid != winner["id"]],
                "rationale": f"Collapsed duplicate/alias group; {rationale}",
            })
        elif strategy == "flag_for_review":
            review_item = {
                "conflict_types": conflict_types,
                "fact_ids": comp,
                "candidates": [_public_fact(c) for c in candidates],
                "reason": "Manual review required under flag_for_review strategy",
            }
            review_queue.append(review_item)
            audit_trail.append({
                "action": "flagged_for_review",
                "conflict_types": conflict_types,
                "strategy": strategy,
                "kept_fact_id": None,
                "kept_source": None,
                "discarded_fact_ids": [],
                "candidate_fact_ids": comp,
                "rationale": review_item["reason"],
            })
        else:
            winner, rationale = _pick_winner(candidates, strategy, source_rank)
            canonical.append(_public_fact(winner))
            audit_trail.append({
                "action": "resolved",
                "conflict_types": conflict_types,
                "strategy": strategy,
                "kept_fact_id": winner["id"],
                "kept_source": winner["source"],
                "discarded_fact_ids": [fid for fid in comp if fid != winner["id"]],
                "rationale": rationale,
            })

    return {
        "strategy": strategy,
        "input_count": len(normed),
        "canonical_count": len(canonical),
        "review_count": len(review_queue),
        "conflict_count": len(conflicts),
        "warnings": warnings,
        "canonical_facts": canonical,
        "review_queue": review_queue,
        "audit_trail": audit_trail,
    }


def diff_fact_sets(
    baseline: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
    subject_aliases: dict[str, Any] | None = None,
    predicate_aliases: dict[str, Any] | None = None,
    object_aliases: dict[str, Any] | None = None,
    single_valued_predicates: list[str] | None = None,
    exclusive_pairs: list[list[str]] | None = None,
) -> dict[str, Any]:
    """Compare baseline facts against incoming facts and classify every incoming item."""
    tagged_base = [{**f, "id": f"base:{f.get('id', i)}"} for i, f in enumerate(baseline)]
    tagged_in = [{**f, "id": f"in:{f.get('id', i)}"} for i, f in enumerate(incoming)]
    base_norm, _ = _normalize_list(tagged_base, subject_aliases, predicate_aliases, object_aliases)
    in_norm, _ = _normalize_list(tagged_in, subject_aliases, predicate_aliases, object_aliases)
    base_triples = {f["triple_key"] for f in base_norm}
    combined = base_norm + in_norm
    conflicts = _find_conflicts(
        combined,
        single_valued_predicates=single_valued_predicates,
        exclusive_pairs=exclusive_pairs,
    )

    added: list[dict[str, Any]] = []
    unchanged: list[dict[str, Any]] = []
    superseded: list[dict[str, Any]] = []
    conflicting: list[dict[str, Any]] = []

    for inc in in_norm:
        inc_id = inc["id"]
        if inc["triple_key"] in base_triples:
            unchanged.append(_public_fact(inc))
            continue
        cross = [
            c for c in conflicts
            if inc_id in c["fact_ids"]
            and any(fid.startswith("base:") for fid in c["fact_ids"])
        ]
        if not cross:
            added.append(_public_fact(inc))
        elif all(c["type"] == "temporal_supersession" for c in cross):
            superseded.append({"incoming": _public_fact(inc), "conflicts": cross})
        else:
            conflicting.append({"incoming": _public_fact(inc), "conflicts": cross})

    return {
        "baseline_count": len(base_norm),
        "incoming_count": len(in_norm),
        "added_count": len(added),
        "unchanged_count": len(unchanged),
        "superseded_count": len(superseded),
        "conflicting_count": len(conflicting),
        "added": added,
        "unchanged": unchanged,
        "superseded": superseded,
        "conflicting": conflicting,
    }


def summarize_audit(audit_trail: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize a merge audit trail into counts and win rates."""
    if not isinstance(audit_trail, list):
        raise ValueError("audit_trail must be a list")
    by_action: Counter[str] = Counter()
    by_type: Counter[str] = Counter()
    by_strategy: Counter[str] = Counter()
    source_wins: Counter[str] = Counter()
    discarded_total = 0

    for entry in audit_trail:
        if not isinstance(entry, dict):
            raise ValueError("Each audit trail entry must be an object")
        by_action[str(entry.get("action", "unknown"))] += 1
        by_strategy[str(entry.get("strategy", "unknown"))] += 1
        for ctype in entry.get("conflict_types", []):
            by_type[str(ctype)] += 1
        src = entry.get("kept_source")
        if src:
            source_wins[str(src)] += 1
        discarded_total += len(entry.get("discarded_fact_ids", []))

    return {
        "total_events": len(audit_trail),
        "discarded_facts": discarded_total,
        "unresolved_reviews": by_action.get("flagged_for_review", 0),
        "counts_by_action": dict(sorted(by_action.items())),
        "counts_by_conflict_type": dict(sorted(by_type.items())),
        "counts_by_strategy": dict(sorted(by_strategy.items())),
        "source_wins": dict(sorted(source_wins.items())),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "normalize_facts":
            result = normalize_facts(
                args["facts"],
                subject_aliases=args.get("subject_aliases"),
                predicate_aliases=args.get("predicate_aliases"),
                object_aliases=args.get("object_aliases"),
            )
        elif tool_name == "detect_conflicts":
            result = detect_conflicts(
                args["facts"],
                subject_aliases=args.get("subject_aliases"),
                predicate_aliases=args.get("predicate_aliases"),
                object_aliases=args.get("object_aliases"),
                single_valued_predicates=args.get("single_valued_predicates"),
                exclusive_pairs=args.get("exclusive_pairs"),
                supersession_gap_seconds=float(args.get("supersession_gap_seconds", 0.0)),
            )
        elif tool_name == "merge_facts":
            result = merge_facts(
                args["facts"],
                strategy=str(args.get("strategy", "latest_wins")),
                source_priority=args.get("source_priority"),
                subject_aliases=args.get("subject_aliases"),
                predicate_aliases=args.get("predicate_aliases"),
                object_aliases=args.get("object_aliases"),
                single_valued_predicates=args.get("single_valued_predicates"),
                exclusive_pairs=args.get("exclusive_pairs"),
                supersession_gap_seconds=float(args.get("supersession_gap_seconds", 0.0)),
            )
        elif tool_name == "diff_fact_sets":
            result = diff_fact_sets(
                args["baseline"],
                args["incoming"],
                subject_aliases=args.get("subject_aliases"),
                predicate_aliases=args.get("predicate_aliases"),
                object_aliases=args.get("object_aliases"),
                single_valued_predicates=args.get("single_valued_predicates"),
                exclusive_pairs=args.get("exclusive_pairs"),
            )
        elif tool_name == "summarize_audit":
            result = summarize_audit(args["audit_trail"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Memory fact conflict detector and reconciler")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
