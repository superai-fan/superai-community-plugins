"""Tests for markov-text-stats plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import markov_text_stats as mod

PROSE = (
    "Simple clear prose helps readers understand ideas quickly. "
    "Good structure makes every paragraph easy to scan. "
    "Short sentences work well, and clear examples help even more."
)


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-markov-text-stats"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_ngram_profile_word_and_char() -> None:
    res = mod.ngram_profile("to be or not to be", n=2, mode="word")
    assert res["top_ngrams"][0]["ngram"] == "to be"
    assert res["top_ngrams"][0]["count"] == 2
    assert res["entropy_bits"] > 0

    ch = mod.ngram_profile("ababab", n=2, mode="char")
    assert ch["unique_ngrams"] == 2


def test_zipf_analysis_negative_slope() -> None:
    text = ("the " * 12) + ("and " * 6) + ("code " * 4) + ("test " * 2) + "run fast clear pure"
    res = mod.zipf_analysis(text)
    assert res["zipf_slope"] < 0
    assert res["ranked_terms"][0]["term"] == "the"


def test_readability_scores() -> None:
    easy = mod.readability_scores("The cat sat on the mat. The dog ran fast.")
    hard = mod.readability_scores("Epistemological presuppositions necessitate interdisciplinary methodological triangulation.")
    assert easy["flesch_reading_ease"] > hard["flesch_reading_ease"]
    assert easy["flesch_kincaid_grade"] < hard["flesch_kincaid_grade"]


def test_lexical_diversity() -> None:
    diverse = mod.lexical_diversity("one two three four five six seven eight nine ten")
    repetitive = mod.lexical_diversity("go go go go go go go go go go")
    assert diverse["ttr"] == 1.0
    assert repetitive["ttr"] == 0.1
    assert diverse["hapax_ratio"] == 1.0


def test_term_burstiness() -> None:
    bursty = "spike spike spike " + " ".join(f"w{i}" for i in range(40)) + " spike"
    res = mod.term_burstiness(bursty, min_count=3)
    assert res["term_count"] == 1
    assert res["terms"][0]["term"] == "spike"
    assert res["terms"][0]["burstiness"] > 0


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("ngram_profile", {"text": "a", "n": 0})["ok"] is False
    assert mod.handle_tool("ngram_profile", {"text": "a", "mode": "byte"})["ok"] is False
    assert mod.handle_tool("lexical_diversity", {"text": "a", "ttr_threshold": 0.05})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("readability_scores", {"text": PROSE})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "readability_scores"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"text": "alpha beta alpha"})
    assert mod.main(["--tool", "zipf_analysis", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["word_count"] == 3
