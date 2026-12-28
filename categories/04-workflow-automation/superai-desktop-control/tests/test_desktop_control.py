"""Unit tests for SuperAI Desktop Control."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import desktop_control as mod


def test_dpi_mapping_and_macro_guard() -> None:
    m = mod.map_screen_coordinates(0.5, 0.25, screen_width=2000, screen_height=1000, dpi_scale=2.0, normalized=True)
    assert m["ok"] is True and m["logical_x"] == 1000 and m["physical_x"] == 2000

    safe_plan = mod.simulate_gui_plan([
        {"action": "click", "x": 100, "y": 200},
        {"action": "type_text", "text": "hello"},
    ], target_window="Editor")
    assert safe_plan["ok"] is True and safe_plan["requires_confirmation"] is False

    risky = mod.compile_gui_macro([{"action": "hotkey", "keys": ["Alt", "F4"]}], target_window="Editor")
    assert risky["ok"] is True and risky["requires_confirmation"] is True

    wallet = mod.compile_gui_macro([{"action": "click", "x": 10, "y": 10}], target_window="Password Vault")
    assert wallet["window_sensitive"] is True and wallet["requires_confirmation"] is True
