"""Unit tests for bib-citation-fmt plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import bib_citation_fmt as mod  # noqa: E402

SAMPLE_BIB = """
@string{JCS = "Journal of Computer Systems"}

@article{smith2025ai,
  author = {Smith, Alice and Zhang, Wei},
  title = {{Structured} Verification of Agents},
  journal = JCS,
  volume = {12},
  number = {3},
  pages = {45--67},
  year = {2025},
  doi = {10.1000/xyz123}
}

@inproceedings{doe2024net,
  author = {Bob Doe},
  title = {Fast Packet Routing},
  booktitle = {Proc. NetConf},
  year = {2024},
  doi = {doi:10.1000/XYZ123}
}
"""


def test_parse_bibtex_macros_and_authors() -> None:
    res = mod.handle_tool("parse_bibtex", {"bibtex": SAMPLE_BIB})
    assert res["ok"] is True
    entries = res["result"]["entries"]
    assert len(entries) == 2
    first = entries[0]
    assert first["fields"]["journal"] == "Journal of Computer Systems"
    assert first["fields"]["title"] == "Structured Verification of Agents"
    assert len(first["authors"]) == 2
    assert first["authors"][0]["last"] == "Smith"
    assert entries[1]["authors"][0]["first"] == "Bob"


def test_format_citations_all_five_styles() -> None:
    expected_snippets = {
        "apa": "Smith, A., & Zhang, W. (2025).",
        "mla": 'Smith, Alice, and Wei Zhang. "Structured Verification of Agents."',
        "ieee": '[1] A. Smith and W. Zhang, "Structured Verification of Agents,"',
        "chicago": 'Smith, Alice, and Wei Zhang. "Structured Verification of Agents."',
        "gbt7714": "[1] SMITH A, ZHANG W. Structured Verification of Agents[J].",
    }
    for style, snippet in expected_snippets.items():
        res = mod.handle_tool("format_citations", {"bibtex": SAMPLE_BIB, "style": style})
        assert res["ok"] is True
        assert snippet in res["result"]["citations"][0]["text"]


def test_format_citations_sorting() -> None:
    res = mod.handle_tool("format_citations", {"bibtex": SAMPLE_BIB, "style": "ieee", "sort_by": "year"})
    assert res["ok"] is True
    keys = [c["key"] for c in res["result"]["citations"]]
    assert keys == ["doe2024net", "smith2025ai"]


def test_lint_bibliography_duplicates_and_missing_fields() -> None:
    bib = SAMPLE_BIB + """
@article{smith2025ai,
  title = {Structured Verification of Agents},
  year = {2025}
}
"""
    res = mod.handle_tool("lint_bibliography", {"bibtex": bib})
    assert res["ok"] is True
    rules = {i["rule"] for i in res["result"]["issues"]}
    assert "duplicate_key" in rules
    assert "duplicate_doi" in rules
    assert "duplicate_title" in rules
    assert "missing_required" in rules
    assert "missing_recommended" in rules


def test_error_handling() -> None:
    assert mod.handle_tool("nope", {})["ok"] is False
    assert mod.handle_tool("parse_bibtex", {"bibtex": 42})["ok"] is False
    assert mod.handle_tool("format_citations", {"bibtex": SAMPLE_BIB, "style": "bibtex"})["ok"] is False
    assert mod.handle_tool("format_citations", {"bibtex": SAMPLE_BIB, "sort_by": "random"})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    code = mod.main(["--tool", "parse_bibtex", "--args", json.dumps({"bibtex": SAMPLE_BIB})])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["entry_count"] == 2


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "bib-citation-fmt"
    assert manifest["category"] == "文档与渲染"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
