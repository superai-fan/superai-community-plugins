"""Tests for project-kg-builder plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import project_kg_builder as mod  # noqa: E402


def test_manifest_valid() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-project-kg-builder"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
    assert manifest["zero_trust_verified"] is True


def test_upsert_and_json_export(tmp_path: Path) -> None:
    db = str(tmp_path / "kg.sqlite3")
    r1 = mod.handle_tool(
        "kg_upsert_triple",
        {"subject": "Gateway Service", "predicate": "routes to", "object": "Auth API", "subject_type": "service", "object_type": "service", "db_path": db},
    )
    r2 = mod.handle_tool(
        "kg_upsert_triple",
        {"subject": "Auth API", "predicate": "reads", "object": "UserDB", "weight": 2.5, "db_path": db},
    )
    assert r1["ok"] and r2["ok"]
    assert r1["result"]["predicate"] == "routes_to"

    exported = mod.handle_tool("kg_export_json", {"db_path": db})
    assert exported["ok"] is True
    assert len(exported["result"]["entities"]) == 3
    assert len(exported["result"]["triples"]) == 2


def test_bfs_multi_hop_and_paths(tmp_path: Path) -> None:
    db = str(tmp_path / "bfs.sqlite3")
    for s, p, o in [
        ("Web", "calls", "API"),
        ("API", "depends_on", "Cache"),
        ("API", "writes", "DB"),
        ("Cache", "backed_by", "Memory"),
    ]:
        mod.handle_tool("kg_upsert_triple", {"subject": s, "predicate": p, "object": o, "db_path": db})

    hop1 = mod.handle_tool("kg_query_hops", {"entity": "Web", "max_hops": 1, "direction": "out", "db_path": db})
    assert {n["id"] for n in hop1["result"]["nodes"]} == {"web", "api"}

    hop2 = mod.handle_tool("kg_query_hops", {"entity": "Web", "max_hops": 2, "direction": "out", "db_path": db})
    assert {n["id"] for n in hop2["result"]["nodes"]} == {"web", "api", "cache", "db"}
    assert hop2["result"]["paths"]["cache"] == ["web", "api", "cache"]

    filtered = mod.handle_tool(
        "kg_query_hops",
        {"entity": "API", "max_hops": 2, "direction": "out", "predicate_filter": ["writes"], "db_path": db},
    )
    assert {n["id"] for n in filtered["result"]["nodes"]} == {"api", "db"}


def test_missing_entity_query(tmp_path: Path) -> None:
    db = str(tmp_path / "empty.sqlite3")
    res = mod.handle_tool("kg_query_hops", {"entity": "NonExistent", "db_path": db})
    assert res["ok"] is True
    assert res["result"]["found"] is False
    assert res["result"]["nodes"] == []


def test_mermaid_export_escapes_labels(tmp_path: Path) -> None:
    db = str(tmp_path / "mmd.sqlite3")
    mod.handle_tool(
        "kg_upsert_triple",
        {"subject": 'Core (v2)', "predicate": "uses", "object": 'Worker "A"', "db_path": db},
    )
    res = mod.handle_tool("kg_export_mermaid", {"db_path": db})
    assert res["ok"] is True
    text = res["result"]["mermaid"]
    assert text.startswith("flowchart LR")
    assert '["Core (v2)"]' in text
    assert '["Worker \'A\'"]' in text
    assert '-->|"uses"|' in text


def test_errors_and_cli_main(tmp_path: Path, capsys) -> None:
    db = str(tmp_path / "cli.sqlite3")
    assert mod.handle_tool("kg_upsert_triple", {"subject": "", "predicate": "p", "object": "o", "db_path": db})["ok"] is False
    assert mod.handle_tool("kg_query_hops", {"entity": "A", "max_hops": 99, "db_path": db})["ok"] is False
    assert mod.handle_tool("kg_query_hops", {"entity": "A", "direction": "sideways", "db_path": db})["ok"] is False
    assert mod.handle_tool("bad_tool", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID

    rc = mod.main(["--tool", "kg_upsert_triple", "--args", json.dumps({"subject": "A", "predicate": "links", "object": "B", "db_path": db})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
