"""Unit tests for superai-motion-curve-studio."""

from __future__ import annotations

import json

import pytest

from src.motion_curve_studio import (
    PLUGIN_ID,
    bezier_value_at,
    emit_css_motion,
    export_motion_tokens,
    handle_tool_call,
    main,
    sample_bezier,
    solve_spring,
    spring_from_duration_bounce,
)


def test_bezier_endpoints_and_linear_identity() -> None:
    pts = (0.0, 0.0, 1.0, 1.0)
    assert bezier_value_at(0.0, pts) == 0.0
    assert bezier_value_at(1.0, pts) == 1.0
    for t in (0.1, 0.25, 0.5, 0.75, 0.9):
        assert bezier_value_at(t, pts) == pytest.approx(t, abs=1e-5)


def test_sample_bezier_overshoot_and_anticipation() -> None:
    over = sample_bezier(preset="overshoot", samples=20)
    assert over["metrics"]["overshoot_pct"] > 5.0
    assert over["metrics"]["monotonic"] is False
    assert over["css"].startswith("cubic-bezier(")

    anti = sample_bezier(preset="anticipate", samples=20)
    assert anti["metrics"]["undershoot_pct"] > 1.0


def test_bezier_invalid_x_bounds() -> None:
    with pytest.raises(ValueError):
        sample_bezier(points=[-0.1, 0.0, 0.5, 1.0])
    with pytest.raises(ValueError):
        sample_bezier(preset="nonexistent")


def test_solve_spring_all_three_damping_regimes() -> None:
    under = solve_spring(stiffness=250.0, damping=12.0, mass=1.0)
    assert under["physics"]["regime"] == "underdamped"
    assert under["physics"]["overshoot_pct"] > 10.0

    # Critical damping: c = 2 * sqrt(k * m) = 2 * sqrt(100) = 20
    crit = solve_spring(stiffness=100.0, damping=20.0, mass=1.0)
    assert crit["physics"]["regime"] == "critically_damped"
    assert crit["physics"]["damping_ratio"] == pytest.approx(1.0, abs=1e-4)
    assert crit["physics"]["overshoot_pct"] == pytest.approx(0.0, abs=0.2)

    over = solve_spring(stiffness=100.0, damping=40.0, mass=1.0)
    assert over["physics"]["regime"] == "overdamped"
    assert over["physics"]["damping_ratio"] > 1.0
    assert over["samples"][-1]["value"] == 1.0


def test_spring_from_duration_and_bounce() -> None:
    cfg = spring_from_duration_bounce(duration_ms=400.0, bounce=0.35)
    assert cfg["stiffness"] > 0
    assert cfg["damping"] > 0
    solved = solve_spring(duration_ms=400.0, bounce=0.35)
    assert solved["preset"] == "perceptual"
    assert solved["physics"]["regime"] == "underdamped"


def test_spring_invalid_parameters() -> None:
    with pytest.raises(ValueError):
        solve_spring(stiffness=0.0, damping=10.0, mass=1.0)
    with pytest.raises(ValueError):
        spring_from_duration_bounce(duration_ms=10.0, bounce=0.0)


def test_emit_css_motion_with_reduced_motion() -> None:
    out = emit_css_motion(
        mode="spring",
        preset="bouncy",
        stops=12,
        keyframe_name="Card Pop",
        template="scale",
        include_reduced_motion=True,
    )
    assert out["keyframe_name"] == "card-pop"
    assert out["linear_css"].startswith("linear(")
    assert "@keyframes card-pop" in out["css"]
    assert "prefers-reduced-motion: reduce" in out["css"]

    bez = emit_css_motion(mode="bezier", preset="emphasized", template="fade", duration_ms=200)
    assert "cubic-bezier(" in bez["easing_css"]


def test_export_motion_tokens_css_and_json() -> None:
    css = export_motion_tokens(export_format="css", prefix="ui", stops=10)
    assert "--ui-duration-normal: 220ms;" in css["output"]
    assert "--ui-spring-snappy: linear(" in css["output"]
    assert "@media (prefers-reduced-motion: reduce)" in css["output"]

    js = export_motion_tokens(export_format="json", stops=10)
    parsed = json.loads(js["output"])
    assert "springs" in parsed
    assert parsed["reduced_motion"]["easing"] == "linear"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("solve_spring", {"preset": "snappy", "samples": 10})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID
    assert ok["result"]["physics"]["settling_time_ms"] > 0

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    code = main(["--list-tools"])
    assert code == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    assert len(spec["tools"]) == 4
