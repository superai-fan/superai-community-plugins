"""Unit tests for md-gloss-extract plugin."""

from __future__ import annotations

import json

import pytest

from src.md_gloss_extract import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_against_glossary,
    extract_candidate_terms,
    handle_tool_call,
    main,
    rank_terms_tfidf,
    render_glossary_stub,
)

SAMPLE_DOC = """# Gateway Architecture

The RateLimiter protects upstream nodes via token-bucket rules.
Our CircuitBreaker monitors SLA uptime and triggers fallback.
RateLimiter works together with CircuitBreaker and zero-trust checks.

```python
IgnoredSymbol = 123
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-gloss-extract"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_candidate_terms",
        "rank_terms_tfidf",
        "diff_against_glossary",
        "render_glossary_stub",
    }


def test_extract_candidate_terms_skips_code_fence() -> None:
    res = extract_candidate_terms(SAMPLE_DOC, min_count=1, top_k=20)
    names = {t["term"] for t in res["terms"]}
    assert "RateLimiter" in names
    assert "CircuitBreaker" in names
    assert "token-bucket" in names
    assert "SLA" in names
    assert "IgnoredSymbol" not in names


def test_rank_terms_tfidf() -> None:
    corpus = {
        "auth": "oauth token scope oauth refresh",
        "billing": "invoice quota invoice ledger refresh",
    }
    res = rank_terms_tfidf(corpus, top_k=3)
    assert res["document_count"] == 2
    assert res["top_terms_by_doc"]["auth"][0]["term"] == "oauth"
    assert res["top_terms_by_doc"]["billing"][0]["term"] == "invoice"


def test_diff_against_glossary() -> None:
    res = diff_against_glossary(SAMPLE_DOC, existing_terms=["SLA", "RateLimiter"])
    missing = {t["term"] for t in res["missing_terms"]}
    assert "CircuitBreaker" in missing
    assert "RateLimiter" not in missing
    assert res["covered_count"] >= 2


def test_render_glossary_stub() -> None:
    out = render_glossary_stub(SAMPLE_DOC, top_k=5, heading="## Terms")
    assert "## Terms" in out["markdown"]
    assert "| **RateLimiter** |" in out["markdown"]
    assert "_TBD_" in out["markdown"]


def test_cjk_extraction() -> None:
    res = extract_candidate_terms("网关限流保护核心服务，网关限流防止雪崩。")
    terms = {t["term"]: t["kind"] for t in res["terms"]}
    assert any(k == "cjk" for k in terms.values())


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="min_count"):
        extract_candidate_terms("hello", min_count=0)
    with pytest.raises(ValueError, match="non-empty dict"):
        rank_terms_tfidf({})


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_candidate_terms", {"markdown": SAMPLE_DOC, "top_k": 5})
    assert res["returned_count"] == 5
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
