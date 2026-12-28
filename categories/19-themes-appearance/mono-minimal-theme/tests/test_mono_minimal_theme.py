"""Unit tests for mono-minimal-theme plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import mono_minimal_theme as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mono-minimal-theme"
    assert manifest["slug"] == "mono-minimal-theme"
    assert manifest["category"] == "主题与外观"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_generate_mono_theme_defaults() -> None:
    res = mod.handle_tool("generate_mono_theme", {"preset": "pure", "density": "compact", "radius": "sharp"})
    assert res["ok"] is True
    payload = res["result"]
    assert payload["tokens"]["light"]["bg-canvas"] == "#FFFFFF"
    assert payload["tokens"]["dark"]["bg-canvas"] == "#000000"
    assert "--mono-bg-canvas: #FFFFFF;" in payload["css"]
    assert '[data-theme="dark"]' in payload["css"]
    assert payload["tokens"]["layout"]["radius-sm"] == "0px"


def test_contrast_ratio_math() -> None:
    assert mod.contrast_ratio("#000000", "#FFFFFF") == 21.0
    assert mod.contrast_ratio("#FFFFFF", "#FFFFFF") == 1.0
    assert mod.contrast_ratio("#333", "#FFF") > 12.0


def test_audit_mono_contrast_all_presets() -> None:
    for preset in ("pure", "soft", "swiss"):
        res = mod.handle_tool("audit_mono_contrast", {"preset": preset, "min_ratio": 4.5})
        assert res["ok"] is True
        assert res["result"]["all_pass"] is True
        assert res["result"]["failing_count"] == 0
        assert len(res["result"]["modes"]["light"]) == len(mod.CONTRAST_PAIRS)


def test_render_mono_preview_self_contained_and_escaped() -> None:
    res = mod.handle_tool("render_mono_preview", {"preset": "swiss", "title": 'Test <b>&"Title"'})
    assert res["ok"] is True
    html_out = res["result"]["html"]
    assert "Test &lt;b&gt;&amp;&quot;Title&quot;" in html_out
    assert "<script" not in html_out.lower()
    assert "<link" not in html_out.lower()
    assert "<iframe" not in html_out.lower()
    assert "fonts.googleapis" not in html_out.lower()


def test_invalid_inputs_and_unknown_tool() -> None:
    assert mod.handle_tool("missing_tool", {})["ok"] is False
    assert mod.handle_tool("generate_mono_theme", {"preset": "neon"})["ok"] is False
    assert mod.handle_tool("generate_mono_theme", {"density": "huge"})["ok"] is False
    assert mod.handle_tool("generate_mono_theme", {"prefix": "!!!"})["ok"] is False
    assert mod.handle_tool("audit_mono_contrast", {"min_ratio": 99})["ok"] is False


def test_main_cli(capsys) -> None:
    rc_list = mod.main(["--list-tools"])
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc_call = mod.main(["--tool", "audit_mono_contrast", "--args", '{"preset":"soft"}'])
    assert rc_call == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["all_pass"] is True

    rc_bad = mod.main(["--tool", "generate_mono_theme", "--args", "{bad"])
    assert rc_bad == 1
