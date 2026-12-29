"""Offline vector-DB and hybrid-RAG architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-vector-db-skill"

_VALID_INDEXES = {"hnsw", "ivf", "flat"}
_VALID_METRICS = {"cosine", "dot", "l2"}
_BYTES_PER_DIM = {"fp32": 4.0, "fp16": 2.0, "int8": 1.0, "binary": 0.125, "pq": 0.25}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_vector_index_params",
        "description": "Audit HNSW/IVF index parameters, distance metric, and top-k recall settings.",
        "input_schema": {
            "type": "object",
            "properties": {
                "index_type": {"type": "string"},
                "metric": {"type": "string"},
                "dimensions": {"type": "integer"},
                "top_k": {"type": "integer"},
                "hnsw_m": {"type": "integer"},
                "ef_construction": {"type": "integer"},
                "ef_search": {"type": "integer"},
                "nlist": {"type": "integer"},
                "nprobe": {"type": "integer"},
            },
            "required": ["index_type", "dimensions"],
        },
    },
    {
        "name": "audit_hybrid_prefilter",
        "description": "Audit metadata pre-filtering, payload indexes, tenant scope, and hybrid fusion.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filter_mode": {"type": "string"},
                "filter_fields_indexed": {"type": "boolean"},
                "tenant_filter_enforced": {"type": "boolean"},
                "hybrid_lexical_fusion": {"type": "boolean"},
                "high_selectivity_filters": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "estimate_vector_memory",
        "description": "Estimate vector index RAM (GB) across quantization modes and HNSW overhead.",
        "input_schema": {
            "type": "object",
            "properties": {
                "vector_count": {"type": "integer"},
                "dimensions": {"type": "integer"},
                "quantization": {"type": "string"},
                "hnsw_m": {"type": "integer"},
                "headroom_factor": {"type": "number"},
            },
            "required": ["vector_count", "dimensions"],
        },
    },
    {
        "name": "audit_reindex_sla",
        "description": "Audit shadow index builds, alias swaps, model versioning, and rollback plans.",
        "input_schema": {
            "type": "object",
            "properties": {
                "embedding_version_tagged": {"type": "boolean"},
                "shadow_index_build": {"type": "boolean"},
                "atomic_alias_swap": {"type": "boolean"},
                "recall_eval_before_swap": {"type": "boolean"},
                "estimated_reindex_hours": {"type": "number"},
                "max_reindex_sla_hours": {"type": "number"},
            },
            "required": [],
        },
    },
    {
        "name": "render_vector_db_review",
        "description": "Render a Markdown vector-DB & hybrid-RAG architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_name": {"type": "string"},
                "index_cfg": {"type": "object"},
                "prefilter_cfg": {"type": "object"},
                "memory_cfg": {"type": "object"},
                "reindex_cfg": {"type": "object"},
            },
            "required": ["collection_name"],
        },
    },
]


def _audit_vector_index_params(args: dict[str, Any]) -> dict[str, Any]:
    idx = str(args.get("index_type", "")).strip().lower()
    if idx not in _VALID_INDEXES:
        raise ValueError(f"index_type must be one of {sorted(_VALID_INDEXES)}")
    dims = int(args.get("dimensions", 0))
    if dims <= 0:
        raise ValueError("dimensions must be positive")
    metric = str(args.get("metric", "cosine")).strip().lower()
    top_k = int(args.get("top_k", 10))

    blockers: list[str] = []
    warnings: list[str] = []

    if metric not in _VALID_METRICS:
        blockers.append(f"Unsupported metric '{metric}'; choose from {sorted(_VALID_METRICS)}.")
    if idx == "hnsw":
        m_val = int(args.get("hnsw_m", 16))
        ef_c = int(args.get("ef_construction", 100))
        ef_s = int(args.get("ef_search", 40))
        if m_val < 8:
            warnings.append(f"HNSW m={m_val} (< 8) may degrade recall on dense embeddings.")
        if ef_c < 100:
            warnings.append(f"HNSW ef_construction={ef_c} (< 100) may hurt graph quality.")
        if ef_s < top_k:
            blockers.append(f"HNSW ef_search ({ef_s}) must be >= top_k ({top_k}).")
        elif ef_s < top_k * 2:
            warnings.append(f"Consider raising ef_search ({ef_s}) toward >= 2x top_k ({top_k * 2}) for higher recall.")
    elif idx == "ivf":
        nlist = int(args.get("nlist", 100))
        nprobe = int(args.get("nprobe", 1))
        if nprobe <= 0 or nprobe > nlist:
            blockers.append(f"IVF nprobe ({nprobe}) must be in [1, nlist={nlist}].")
        elif nprobe < max(4, nlist // 20):
            warnings.append(f"IVF nprobe ({nprobe}) is low relative to nlist ({nlist}); verify recall@K.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "index_type": idx, "metric": metric, "dimensions": dims, "blockers": blockers, "warnings": warnings}


def _audit_hybrid_prefilter(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("filter_mode", "pre_filter")).strip().lower()
    indexed = bool(args.get("filter_fields_indexed", False))
    tenant_ok = bool(args.get("tenant_filter_enforced", False))
    hybrid = bool(args.get("hybrid_lexical_fusion", False))
    selective = bool(args.get("high_selectivity_filters", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not tenant_ok:
        blockers.append("Enforce mandatory tenant_id filter on every multi-tenant vector query.")
    if mode == "post_filter" and selective:
        blockers.append("Post-filtering with high-selectivity filters causes empty/low-recall top-K results; switch to pre_filter.")
    if not indexed:
        warnings.append("Index metadata filter fields to keep pre-filtering fast.")
    if not hybrid:
        warnings.append("Add lexical BM25 + dense vector fusion (e.g., RRF) for exact keyword/ID queries.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "filter_mode": mode, "hybrid_lexical_fusion": hybrid, "blockers": blockers, "warnings": warnings}


def _estimate_vector_memory(args: dict[str, Any]) -> dict[str, Any]:
    count = int(args.get("vector_count", 0))
    dims = int(args.get("dimensions", 0))
    quant = str(args.get("quantization", "fp32")).strip().lower()
    hnsw_m = int(args.get("hnsw_m", 16))
    headroom = float(args.get("headroom_factor", 1.25))
    if count <= 0 or dims <= 0 or quant not in _BYTES_PER_DIM or hnsw_m < 0 or headroom < 1.0:
        raise ValueError("invalid vector memory sizing inputs")

    vec_bytes = dims * _BYTES_PER_DIM[quant]
    # Approximate HNSW link list bytes per node (2 * M * 4-byte neighbor IDs)
    graph_bytes = (2 * hnsw_m * 4) if hnsw_m > 0 else 0
    raw_gb = (count * (vec_bytes + graph_bytes)) / (1024.0 ** 3)
    fp32_gb = (count * (dims * 4.0 + graph_bytes)) / (1024.0 ** 3)
    rec_gb = raw_gb * headroom
    savings = round((1.0 - (raw_gb / fp32_gb)) * 100.0, 1) if fp32_gb > 0 else 0.0
    return {
        "vector_count": count,
        "dimensions": dims,
        "quantization": quant,
        "raw_memory_gb": round(raw_gb, 3),
        "recommended_memory_gb": round(rec_gb, 3),
        "savings_vs_fp32_pct": savings,
    }


def _audit_reindex_sla(args: dict[str, Any]) -> dict[str, Any]:
    ver_tag = bool(args.get("embedding_version_tagged", False))
    shadow = bool(args.get("shadow_index_build", False))
    alias_swap = bool(args.get("atomic_alias_swap", False))
    recall_gate = bool(args.get("recall_eval_before_swap", False))
    est_hrs = float(args.get("estimated_reindex_hours", 0.0))
    max_hrs = float(args.get("max_reindex_sla_hours", 24.0))

    blockers: list[str] = []
    warnings: list[str] = []
    if not ver_tag:
        blockers.append("Tag stored vectors with embedding model version to prevent mixed-space corruption.")
    if not shadow or not alias_swap:
        blockers.append("Build new indexes in shadow collections and promote via atomic alias swap.")
    if not recall_gate:
        warnings.append("Run golden recall@K evaluation before flipping read alias.")
    if est_hrs > max_hrs:
        warnings.append(f"Estimated re-index duration ({est_hrs}h) exceeds SLA ({max_hrs}h).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "estimated_reindex_hours": est_hrs, "blockers": blockers, "warnings": warnings}


def _render_vector_db_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("collection_name", "")).strip()
    if not name:
        raise ValueError("collection_name is required")

    sections: list[str] = [f"# Vector-DB & Hybrid-RAG Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("index_cfg"), dict):
        r = _audit_vector_index_params(args["index_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 1. Index Parameters", f"- Status: **{r['status']}** (`{r['index_type']}`, metric `{r['metric']}`, dim `{r['dimensions']}`)", ""])
    if isinstance(args.get("prefilter_cfg"), dict):
        r = _audit_hybrid_prefilter(args["prefilter_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 2. Hybrid & Pre-Filtering", f"- Status: **{r['status']}** (mode `{r['filter_mode']}`, hybrid=`{r['hybrid_lexical_fusion']}`)", ""])
    if isinstance(args.get("memory_cfg"), dict):
        m = _estimate_vector_memory(args["memory_cfg"])
        sections.extend(["## 3. Memory & Quantization", f"- Quant: `{m['quantization']}` | Recommended RAM: `{m['recommended_memory_gb']} GB` (saves `{m['savings_vs_fp32_pct']}%` vs fp32)", ""])
    if isinstance(args.get("reindex_cfg"), dict):
        r = _audit_reindex_sla(args["reindex_cfg"])
        statuses.append(r["status"])
        sections.extend(["## 4. Re-Indexing SLA", f"- Status: **{r['status']}** (est. `{r['estimated_reindex_hours']}h`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "collection_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_vector_index_params": _audit_vector_index_params,
    "audit_hybrid_prefilter": _audit_hybrid_prefilter,
    "estimate_vector_memory": _estimate_vector_memory,
    "audit_reindex_sla": _audit_reindex_sla,
    "render_vector_db_review": _render_vector_db_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="vector-db-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
