"""Unit tests for superai-print-css-studio."""

from __future__ import annotations

import json

import pytest

from src.print_css_studio import (
    PLUGIN_ID,
    audit_print_css,
    compute_printable_area,
    generate_print_css,
    handle_tool_call,
    list_print_presets,
    main,
)


def test_compute_printable_area_presets_and_units() -> None:
    a4 = compute_printable_area("A4", "normal")
    assert a4["printable_mm"]["width"] == pytest.approx(182.0, abs=0.1)
    assert a4["printable_mm"]["height"] == pytest.approx(263.0, abs=0.1)

    letter_in = compute_printable_area("LETTER", "0.5in 1in")
    assert letter_in["margins_mm"]["top"] == pytest.approx(12.7, abs=0.05)
    assert letter_in["margins_mm"]["left"] == pytest.approx(25.4, abs=0.05)


def test_compute_printable_area_rejects_excessive_margins() -> None:
    with pytest.raises(ValueError):
        compute_printable_area("A5", "100mm")
    with pytest.raises(ValueError):
        compute_printable_area("A4", "15")  # missing unit


def test_generate_print_css_contains_core_rules() -> None:
    res = generate_print_css(
        paper="A4",
        margin="report",
        header_left="Quarterly Report",
        header_right="Confidential",
        footer_left="Internal Copy",
        show_page_numbers=True,
        ink_saver=True,
        print_link_urls=True,
        orphans=3,
        widows=4,
    )
    css = res["css"]
    assert "size: A4 portrait;" in css
    assert 'content: "Quarterly Report";' in css
    assert "counter(page)" in css and "counter(pages)" in css
    assert "orphans: 3;" in css and "widows: 4;" in css
    assert "display: table-header-group;" in css
    assert "background: #ffffff !important;" in css
    assert 'a[href^="https://"]::after' in css


def test_generate_print_css_slide_no_ink_saver() -> None:
    res = generate_print_css(
        paper="SLIDE_16_9",
        margin="bleedless",
        show_page_numbers=False,
        ink_saver=False,
    )
    assert "size: 297mm 167mm;" in res["css"]
    assert "print-color-adjust: exact;" in res["css"]
    assert "counter(page)" not in res["css"]


def test_audit_print_css_good_vs_problematic() -> None:
    generated = generate_print_css()["css"]
    good = audit_print_css(generated)
    assert good["score"] == 100
    assert good["print_ready"] is True

    bad_css = ".nav { position: fixed; height: 100vh; overflow: hidden; box-shadow: 0 2px 4px #000; }"
    bad = audit_print_css(bad_css)
    codes = {f["code"] for f in bad["findings"]}
    assert "missing_at_page" in codes
    assert "fixed_positioning" in codes
    assert "overflow_hidden" in codes
    assert "viewport_height_unit" in codes
    assert bad["print_ready"] is False


def test_escape_css_quotes_in_headers() -> None:
    res = generate_print_css(header_left='Spec "v2"\nDraft')
    assert r'content: "Spec \"v2\" Draft";' in res["css"]


def test_list_presets_and_invalid_args() -> None:
    presets = list_print_presets()
    assert "SLIDE_16_9" in presets["papers"]
    assert "compact" in presets["margins_mm"]
    with pytest.raises(ValueError):
        generate_print_css(base_font_pt=4.0)
    with pytest.raises(ValueError):
        generate_print_css(orphans=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compute_printable_area", {"paper": "A4_LANDSCAPE", "margin": "compact"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
