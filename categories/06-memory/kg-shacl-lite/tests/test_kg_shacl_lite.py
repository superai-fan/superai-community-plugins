import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


TRIPLES = [
    ["u1", "type", "Person"],
    ["u1", "name", "Alice"],
    ["u1", "age", 30],
    ["u1", "role", "admin"],
    ["u1", "works_at", "org1"],
    ["u2", "type", "Person"],
    ["u2", "age", -3],
    ["u2", "role", "guest"],
    ["org1", "type", "Org"],
]

SHAPES = [
    {
        "id": "PersonShape",
        "targetClass": "Person",
        "properties": [
            {"path": "name", "minCount": 1, "maxCount": 1, "datatype": "string"},
            {"path": "age", "minCount": 1, "datatype": "int", "minInclusive": 0, "maxInclusive": 130},
            {"path": "role", "in": ["admin", "member"]},
            {"path": "works_at", "class": "Org"},
        ],
    }
]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-kg-shacl-lite"
    assert data["slug"] == "kg-shacl-lite"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_validate_graph_catches_violations():
    resp = handle_tool("validate_graph", {"triples": TRIPLES, "shapes": SHAPES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["conforms"] is False
    constraints = {v["constraint"] for v in res["violations"]}
    assert {"minCount", "minInclusive", "in"}.issubset(constraints)


def test_validate_node_conforms_and_fails():
    ok = handle_tool("validate_node", {"triples": TRIPLES, "focus_node": "u1", "shape": SHAPES[0]})
    assert ok["ok"] is True and ok["result"]["conforms"] is True

    bad = handle_tool("validate_node", {"triples": TRIPLES, "focus_node": "u2", "shape": SHAPES[0]})
    assert bad["ok"] is True and bad["result"]["conforms"] is False


def test_pattern_length_and_class_constraints():
    triples = [
        ["item1", "type", "Item"],
        ["item1", "code", "bad"],
        ["item1", "owner", "org1"],
    ]
    shape = {
        "id": "ItemShape",
        "targetClass": "Item",
        "properties": [
            {"path": "code", "pattern": r"^[A-Z]{3}-\d+$", "minLength": 5},
            {"path": "owner", "class": "Org"},
        ],
    }
    resp = handle_tool("validate_graph", {"triples": triples, "shapes": [shape]})
    assert resp["ok"] is True
    cs = {v["constraint"] for v in resp["result"]["violations"]}
    assert cs == {"pattern", "minLength", "class"}


def test_infer_shapes():
    resp = handle_tool("infer_shapes", {"triples": TRIPLES})
    assert resp["ok"] is True
    ids = [s["id"] for s in resp["result"]["shapes"]]
    assert "PersonShape" in ids and "OrgShape" in ids


def test_diff_reports():
    r1 = handle_tool("validate_graph", {"triples": TRIPLES[:5] + [TRIPLES[8]], "shapes": SHAPES})["result"]
    r2 = handle_tool("validate_graph", {"triples": TRIPLES, "shapes": SHAPES})["result"]
    diff = handle_tool("diff_reports", {"baseline_report": r1, "current_report": r2})
    assert diff["ok"] is True
    assert diff["result"]["regressed"] is True
    assert len(diff["result"]["new_violations"]) == 3


def test_audit_shape_coverage():
    resp = handle_tool("audit_shape_coverage", {"triples": TRIPLES, "shapes": SHAPES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["class_coverage"] == 0.5
    assert res["uncovered_classes"] == ["Org"]
    assert res["predicate_coverage"] == 1.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("validate_graph", {"triples": "bad", "shapes": []})["ok"] is False
    assert handle_tool("validate_node", {"triples": [], "focus_node": "", "shape": {}})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "infer_shapes", "--args", json.dumps({"triples": TRIPLES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "infer_shapes", "--args", "{bad"])
    assert rc_bad == 2
