"""Pure-stdlib entity canonicalization and alias resolution engine."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-entity-alias-vault"

_HONORIFICS: frozenset[str] = frozenset({
    "mr", "mrs", "ms", "dr", "prof", "inc", "llc", "ltd", "corp", "co",
})
_CLEAN_RE = re.compile(r"[^\w\u3400-\u4dbf\u4e00-\u9fff]+")
_WS_RE = re.compile(r"\s+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_similarity",
        "description": "Compute Jaro-Winkler, Levenshtein, token-Jaccard, and hybrid similarity between two entity names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left": {"type": "string"},
                "right": {"type": "string"},
                "strip_honorifics": {"type": "boolean"},
            },
            "required": ["left", "right"],
        },
    },
    {
        "name": "cluster_entities",
        "description": "Cluster entity mentions/aliases into canonical entities with deterministic canonical IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entities": {"type": "array"},
                "threshold": {"type": "number"},
                "require_same_type": {"type": "boolean"},
                "strip_honorifics": {"type": "boolean"},
            },
            "required": ["entities"],
        },
    },
    {
        "name": "detect_collisions",
        "description": "Detect alias collisions, cross-type ambiguities, and near-duplicate canonical entities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clusters": {"type": "array", "items": {"type": "object"}},
                "near_duplicate_threshold": {"type": "number"},
            },
            "required": ["clusters"],
        },
    },
    {
        "name": "apply_operations",
        "description": "Execute audited merge and split operations on a list of canonical entity clusters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clusters": {"type": "array", "items": {"type": "object"}},
                "operations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["clusters", "operations"],
        },
    },
    {
        "name": "export_lookup_index",
        "description": "Export normalized alias_to_id, id_to_canonical, and id_to_aliases lookup tables with collision warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clusters": {"type": "array", "items": {"type": "object"}},
                "strip_honorifics": {"type": "boolean"},
            },
            "required": ["clusters"],
        },
    },
]


def _normalize_name(name: str, strip_honorifics: bool = True) -> str:
    """Lowercase, strip punctuation, collapse whitespace, and optionally drop honorifics/suffixes."""
    cleaned = _CLEAN_RE.sub(" ", str(name or "").lower())
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    if not strip_honorifics:
        return cleaned
    parts = [tok for tok in cleaned.split(" ") if tok and tok not in _HONORIFICS]
    return " ".join(parts) if parts else cleaned


def _canonical_id(entity_type: str, canonical_name: str, strip_honorifics: bool = True) -> str:
    """Derive a deterministic canonical entity ID from type and normalized name."""
    norm = _normalize_name(canonical_name, strip_honorifics=strip_honorifics)
    seed = f"{entity_type.strip().lower()}|{norm}".encode("utf-8")
    return "ent-" + hashlib.sha1(seed).hexdigest()[:10]


def levenshtein_distance(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ch_a in enumerate(a, start=1):
        curr = [i]
        for j, ch_b in enumerate(b, start=1):
            cost = 0 if ch_a == ch_b else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def jaro_winkler(a: str, b: str, prefix_weight: float = 0.1) -> float:
    """Compute Jaro-Winkler similarity in [0.0, 1.0]."""
    if a == b:
        return 1.0
    len_a, len_b = len(a), len(b)
    if len_a == 0 or len_b == 0:
        return 0.0
    match_dist = max(0, max(len_a, len_b) // 2 - 1)
    a_matches = [False] * len_a
    b_matches = [False] * len_b
    matches = 0

    for i in range(len_a):
        start = max(0, i - match_dist)
        end = min(i + match_dist + 1, len_b)
        for j in range(start, end):
            if b_matches[j]:
                continue
            if a[i] != b[j]:
                continue
            a_matches[i] = True
            b_matches[j] = True
            matches += 1
            break

    if matches == 0:
        return 0.0

    transpositions = 0
    k = 0
    for i in range(len_a):
        if not a_matches[i]:
            continue
        while not b_matches[k]:
            k += 1
        if a[i] != b[k]:
            transpositions += 1
        k += 1

    jaro = (
        (matches / len_a)
        + (matches / len_b)
        + ((matches - transpositions / 2.0) / matches)
    ) / 3.0

    prefix = 0
    for ca, cb in zip(a, b):
        if ca == cb and prefix < 4:
            prefix += 1
        else:
            break
    return min(1.0, jaro + prefix * prefix_weight * (1.0 - jaro))


def _token_jaccard(a: str, b: str) -> float:
    """Compute token/bigram Jaccard similarity between two normalized names."""
    single_word = (" " not in a) and (" " not in b)

    def tok_set(text: str) -> set[str]:
        out: set[str] = set()
        for part in text.split(" "):
            if not part:
                continue
            has_cjk = any("\u3400" <= ch <= "\u9fff" for ch in part)
            if has_cjk or single_word:
                if len(part) == 1:
                    out.add(part)
                else:
                    for i in range(len(part) - 1):
                        out.add(part[i : i + 2])
            else:
                out.add(part)
        return out

    sa, sb = tok_set(a), tok_set(b)
    if not sa or not sb:
        return 0.0
    inter = len(sa.intersection(sb))
    return (inter / len(sa.union(sb))) if inter else 0.0


def score_similarity(left: str, right: str, strip_honorifics: bool = True) -> dict[str, Any]:
    """Compute fuzzy similarity breakdown between two entity surface forms."""
    na = _normalize_name(left, strip_honorifics=strip_honorifics)
    nb = _normalize_name(right, strip_honorifics=strip_honorifics)
    dist = levenshtein_distance(na, nb)
    max_len = max(len(na), len(nb), 1)
    lev_sim = 1.0 - (dist / max_len)
    jw = jaro_winkler(na, nb)
    jac = _token_jaccard(na, nb)
    exact = (na == nb) and bool(na)
    hybrid = 1.0 if exact else (0.45 * jw + 0.30 * lev_sim + 0.25 * jac)
    return {
        "left": left,
        "right": right,
        "left_normalized": na,
        "right_normalized": nb,
        "exact_match": exact,
        "levenshtein_distance": dist,
        "levenshtein_similarity": round(lev_sim, 4),
        "jaro_winkler": round(jw, 4),
        "token_jaccard": round(jac, 4),
        "hybrid_score": round(hybrid, 4),
    }


def _normalize_entity_input(raw: Any, idx: int, strip_honorifics: bool) -> dict[str, Any]:
    """Normalize a string or object entity mention."""
    if isinstance(raw, str):
        name = raw.strip()
        aliases: list[str] = []
        etype = "entity"
    elif isinstance(raw, dict):
        name = str(raw.get("name", raw.get("canonical_name", ""))).strip()
        raw_aliases = raw.get("aliases", [])
        aliases = [str(a).strip() for a in raw_aliases if str(a).strip()] if isinstance(raw_aliases, list) else []
        etype = str(raw.get("type", "entity") or "entity").strip().lower()
    else:
        raise ValueError(f"Entity entry {idx} must be a string or object")
    if not name:
        raise ValueError(f"Entity entry {idx} requires a non-empty name")
    all_forms = sorted({name, *aliases})
    return {
        "idx": idx,
        "name": name,
        "type": etype,
        "forms": all_forms,
        "norm_forms": sorted({_normalize_name(f, strip_honorifics=strip_honorifics) for f in all_forms}),
    }


def _pair_best_score(a: dict[str, Any], b: dict[str, Any], strip_honorifics: bool) -> float:
    """Return the highest hybrid similarity across any alias pair of two entities."""
    best = 0.0
    for fa in a["forms"]:
        for fb in b["forms"]:
            sc = score_similarity(fa, fb, strip_honorifics=strip_honorifics)["hybrid_score"]
            if sc > best:
                best = sc
                if best == 1.0:
                    return 1.0
    return best


def cluster_entities(
    entities: list[Any],
    threshold: float = 0.80,
    require_same_type: bool = True,
    strip_honorifics: bool = True,
) -> dict[str, Any]:
    """Cluster entity mentions into canonical entities with deterministic IDs."""
    if not isinstance(entities, list):
        raise ValueError("entities must be a list")
    if not (0.1 <= threshold <= 1.0):
        raise ValueError("threshold must be within [0.1, 1.0]")

    items = [_normalize_entity_input(raw, idx, strip_honorifics) for idx, raw in enumerate(entities)]
    n = len(items)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[max(rx, ry)] = min(rx, ry)

    pair_scores: dict[tuple[int, int], float] = {}
    for i in range(n):
        for j in range(i + 1, n):
            if require_same_type and items[i]["type"] != items[j]["type"]:
                continue
            sc = _pair_best_score(items[i], items[j], strip_honorifics=strip_honorifics)
            if sc >= threshold:
                union(i, j)
                pair_scores[(i, j)] = sc

    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for i, item in enumerate(items):
        grouped[find(i)].append(item)

    clusters: list[dict[str, Any]] = []
    for _, members in sorted(grouped.items()):
        form_counts: Counter[str] = Counter()
        type_counts: Counter[str] = Counter()
        for m in members:
            type_counts[m["type"]] += 1
            for f in m["forms"]:
                form_counts[f] += 1
        canonical_type = sorted(type_counts.items(), key=lambda x: (-x[1], x[0]))[0][0]
        canonical_name = sorted(form_counts.keys(), key=lambda s: (-form_counts[s], -len(s), s.lower()))[0]
        aliases = sorted(f for f in form_counts.keys() if f != canonical_name)
        m_idxs = [m["idx"] for m in members]
        edge_scores = [
            sc for (a, b), sc in pair_scores.items()
            if a in m_idxs and b in m_idxs
        ]
        confidence = (sum(edge_scores) / len(edge_scores)) if edge_scores else 1.0
        cid = _canonical_id(canonical_type, canonical_name, strip_honorifics=strip_honorifics)
        clusters.append({
            "canonical_id": cid,
            "canonical_name": canonical_name,
            "type": canonical_type,
            "aliases": aliases,
            "member_count": len(members),
            "confidence": round(confidence, 4),
        })

    clusters.sort(key=lambda c: c["canonical_id"])
    return {
        "input_count": n,
        "cluster_count": len(clusters),
        "merged_mentions": n - len(clusters),
        "threshold": threshold,
        "clusters": clusters,
    }


def detect_collisions(
    clusters: list[dict[str, Any]],
    near_duplicate_threshold: float = 0.85,
) -> dict[str, Any]:
    """Detect alias collisions, cross-type clashes, and near-duplicate canonical entities."""
    if not isinstance(clusters, list):
        raise ValueError("clusters must be a list")

    alias_owners: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for cl in clusters:
        cid = str(cl["canonical_id"])
        cname = str(cl["canonical_name"])
        etype = str(cl.get("type", "entity")).lower()
        for form in [cname, *cl.get("aliases", [])]:
            norm = _normalize_name(form)
            alias_owners[norm].append((cid, etype))

    alias_collisions: list[dict[str, Any]] = []
    for norm_alias, owners in sorted(alias_owners.items()):
        unique_ids = sorted({cid for cid, _ in owners})
        if len(unique_ids) > 1:
            unique_types = sorted({et for _, et in owners})
            alias_collisions.append({
                "alias_normalized": norm_alias,
                "canonical_ids": unique_ids,
                "cross_type": len(unique_types) > 1,
                "types": unique_types,
            })

    near_dups: list[dict[str, Any]] = []
    for i in range(len(clusters)):
        for j in range(i + 1, len(clusters)):
            a, b = clusters[i], clusters[j]
            if a["canonical_id"] == b["canonical_id"]:
                continue
            sc = score_similarity(str(a["canonical_name"]), str(b["canonical_name"]))["hybrid_score"]
            if sc >= near_duplicate_threshold:
                near_dups.append({
                    "pair": [a["canonical_id"], b["canonical_id"]],
                    "names": [a["canonical_name"], b["canonical_name"]],
                    "similarity": sc,
                    "same_type": str(a.get("type", "entity")).lower() == str(b.get("type", "entity")).lower(),
                })

    return {
        "cluster_count": len(clusters),
        "alias_collision_count": len(alias_collisions),
        "near_duplicate_count": len(near_dups),
        "alias_collisions": alias_collisions,
        "near_duplicates": near_dups,
    }


def apply_operations(
    clusters: list[dict[str, Any]],
    operations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Execute audited merge and split operations on a canonical entity vault snapshot."""
    if not isinstance(clusters, list) or not isinstance(operations, list):
        raise ValueError("clusters and operations must be lists")

    vault: dict[str, dict[str, Any]] = {}
    for cl in clusters:
        cid = str(cl["canonical_id"])
        vault[cid] = {
            "canonical_id": cid,
            "canonical_name": str(cl["canonical_name"]),
            "type": str(cl.get("type", "entity")).lower(),
            "aliases": sorted({str(a) for a in cl.get("aliases", []) if str(a)}),
            "member_count": int(cl.get("member_count", 1)),
            "confidence": float(cl.get("confidence", 1.0)),
        }

    audit: list[dict[str, Any]] = []
    for idx, op in enumerate(operations):
        if not isinstance(op, dict):
            raise ValueError(f"Operation {idx} must be an object")
        kind = str(op.get("op", "")).lower()
        if kind == "merge":
            src_ids = [str(x) for x in op.get("source_ids", [])]
            if len(src_ids) < 2:
                raise ValueError("merge operation requires at least two source_ids")
            missing = [sid for sid in src_ids if sid not in vault]
            if missing:
                raise ValueError(f"merge source_ids not found: {missing}")
            target_id = str(op.get("target_id") or src_ids[0])
            if target_id not in src_ids:
                raise ValueError("target_id must be one of source_ids")
            target = vault[target_id]
            merged_forms = {target["canonical_name"], *target["aliases"]}
            total_members = target["member_count"]
            for sid in src_ids:
                if sid == target_id:
                    continue
                other = vault.pop(sid)
                merged_forms.add(other["canonical_name"])
                merged_forms.update(other["aliases"])
                total_members += other["member_count"]
            target["canonical_name"] = str(op.get("canonical_name") or target["canonical_name"])
            target["aliases"] = sorted(f for f in merged_forms if f != target["canonical_name"])
            target["member_count"] = total_members
            audit.append({
                "op": "merge",
                "target_id": target_id,
                "absorbed_ids": [sid for sid in src_ids if sid != target_id],
                "canonical_name": target["canonical_name"],
            })
        elif kind == "split":
            src_id = str(op.get("source_id", ""))
            if src_id not in vault:
                raise ValueError(f"split source_id not found: {src_id}")
            new_name = str(op.get("new_canonical_name", "")).strip()
            move_aliases = [str(a) for a in op.get("move_aliases", []) if str(a).strip()]
            if not new_name:
                raise ValueError("split operation requires new_canonical_name")
            src = vault[src_id]
            src_forms = {src["canonical_name"], *src["aliases"]}
            moved_set = {new_name, *move_aliases}
            if not moved_set.intersection(src_forms):
                raise ValueError("split move_aliases/new_canonical_name not present in source entity")
            remaining = src_forms - moved_set
            if not remaining:
                raise ValueError("split would leave source entity empty")
            if src["canonical_name"] not in remaining:
                src["canonical_name"] = sorted(remaining)[0]
            src["aliases"] = sorted(f for f in remaining if f != src["canonical_name"])
            new_type = str(op.get("new_type") or src["type"]).lower()
            new_id = _canonical_id(new_type, new_name)
            vault[new_id] = {
                "canonical_id": new_id,
                "canonical_name": new_name,
                "type": new_type,
                "aliases": sorted(f for f in moved_set if f != new_name),
                "member_count": 1,
                "confidence": 1.0,
            }
            audit.append({
                "op": "split",
                "source_id": src_id,
                "new_id": new_id,
                "new_canonical_name": new_name,
                "moved_aliases": sorted(move_aliases),
            })
        else:
            raise ValueError(f"Unsupported operation: {kind!r}")

    out_clusters = sorted(vault.values(), key=lambda c: c["canonical_id"])
    return {
        "cluster_count": len(out_clusters),
        "operations_applied": len(audit),
        "audit": audit,
        "clusters": out_clusters,
    }


def export_lookup_index(
    clusters: list[dict[str, Any]],
    strip_honorifics: bool = True,
) -> dict[str, Any]:
    """Export normalized alias lookup maps and report any collisions."""
    if not isinstance(clusters, list):
        raise ValueError("clusters must be a list")
    alias_to_id: dict[str, str] = {}
    id_to_canonical: dict[str, str] = {}
    id_to_aliases: dict[str, list[str]] = {}
    collisions: list[dict[str, Any]] = []

    for cl in clusters:
        cid = str(cl["canonical_id"])
        cname = str(cl["canonical_name"])
        aliases = sorted({str(a) for a in cl.get("aliases", []) if str(a)})
        id_to_canonical[cid] = cname
        id_to_aliases[cid] = aliases
        for form in [cname, *aliases]:
            key = _normalize_name(form, strip_honorifics=strip_honorifics)
            if key in alias_to_id and alias_to_id[key] != cid:
                collisions.append({
                    "alias_normalized": key,
                    "kept_id": alias_to_id[key],
                    "conflicting_id": cid,
                })
            else:
                alias_to_id[key] = cid

    return {
        "entity_count": len(id_to_canonical),
        "alias_key_count": len(alias_to_id),
        "collision_count": len(collisions),
        "collisions": collisions,
        "alias_to_id": dict(sorted(alias_to_id.items())),
        "id_to_canonical": dict(sorted(id_to_canonical.items())),
        "id_to_aliases": dict(sorted(id_to_aliases.items())),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "score_similarity":
            result = score_similarity(
                args["left"],
                args["right"],
                strip_honorifics=bool(args.get("strip_honorifics", True)),
            )
        elif tool_name == "cluster_entities":
            result = cluster_entities(
                args["entities"],
                threshold=float(args.get("threshold", 0.80)),
                require_same_type=bool(args.get("require_same_type", True)),
                strip_honorifics=bool(args.get("strip_honorifics", True)),
            )
        elif tool_name == "detect_collisions":
            result = detect_collisions(
                args["clusters"],
                near_duplicate_threshold=float(args.get("near_duplicate_threshold", 0.85)),
            )
        elif tool_name == "apply_operations":
            result = apply_operations(args["clusters"], args["operations"])
        elif tool_name == "export_lookup_index":
            result = export_lookup_index(
                args["clusters"],
                strip_honorifics=bool(args.get("strip_honorifics", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Entity canonicalization and alias vault")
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
