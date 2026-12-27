"""Unit tests for cipher-enigma-sim."""

import pytest

from src.cipher_enigma_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_settings,
    handle_tool_call,
    list_hardware,
    run_enigma,
    verify_reciprocity,
)


def test_plugin_metadata_and_hardware_integrity() -> None:
    assert PLUGIN_ID == "superai-cipher-enigma-sim"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_hardware",
        "run_enigma",
        "verify_reciprocity",
        "compare_settings",
    }
    hw = list_hardware()
    assert len(hw["rotors"]) == 5
    assert all(r["bijective"] for r in hw["rotors"])
    assert len(hw["reflectors"]) == 2
    assert all(rf["involution"] and rf["no_fixed_points"] for rf in hw["reflectors"])


def test_known_historical_enigma_vector() -> None:
    # Classic Enigma M3 I-II-III, UKW-B, rings AAA, pos AAA, no plugboard: AAAAA -> BDZGO
    res = run_enigma("AAAAA", rotors=["I", "II", "III"], reflector="UKW-B", rings="AAA", positions="AAA")
    assert res["output"] == "BDZGO"
    assert res["final_positions"] == "AAF"


def test_double_stepping_anomaly() -> None:
    # Rotors I(Q), II(E), III(V) starting at ADU:
    # Step 1: right U->V (not notch before) -> ADV
    # Step 2: right at V -> mid D->E, right V->W -> AEW
    # Step 3: mid at E -> DOUBLE STEP: left A->B, mid E->F, right W->X -> BFX
    res = run_enigma("AAA", rotors=["I", "II", "III"], positions="ADU", trace_steps=True)
    positions_seen = [step["positions"] for step in res["trace"]]
    assert positions_seen == ["ADV", "AEW", "BFX"]
    assert res["double_step_count"] == 1
    assert res["trace"][2]["double_step"] is True


def test_reciprocity_and_no_self_encryption() -> None:
    msg = "HISTORICALROTOREDUCATIONALSIMULATION"
    res = verify_reciprocity(
        msg,
        rotors=["II", "IV", "V"],
        reflector="UKW-C",
        rings="BGD",
        positions="QEV",
        plugboard=["AB", "CD", "EF", "GH"],
    )
    assert res["reciprocal"] is True
    assert res["roundtrip"] == msg
    assert res["no_self_encryption"] is True
    assert res["self_matches"] == []


def test_preserve_non_alpha_and_grouping() -> None:
    res = run_enigma("HELLO, WORLD!", preserve_non_alpha=True, group_size=5)
    assert "," in res["output"] and "!" in res["output"]
    assert " " in res["grouped_output"]
    assert len(res["grouped_output"].replace(" ", "")) == 10


def test_plugboard_validation_errors() -> None:
    with pytest.raises(ValueError, match="itself"):
        run_enigma("ABC", plugboard=["AA"])
    with pytest.raises(ValueError, match="reused"):
        run_enigma("ABC", plugboard=["AB", "BC"])
    with pytest.raises(ValueError, match="distinct"):
        run_enigma("ABC", rotors=["I", "I", "III"])


def test_compare_settings_sensitivity() -> None:
    msg = "THEQUICKBROWNFOXJUMPSOVERTHELAZYDOG"
    res = compare_settings(msg, positions="AAA", plugboard=["MN"])
    assert res["length"] == len(msg)
    assert len(res["comparisons"]) == 4
    for comp in res["comparisons"]:
        if comp["perturbation"] == "add_one_plugboard_pair":
            assert comp["hamming_distance"] >= 1
        else:
            assert comp["hamming_distance"] > 15
            assert comp["divergence_ratio"] > 0.5


def test_handle_tool_call_and_invalid_inputs() -> None:
    out = handle_tool_call("run_enigma", {"text": "AAAAA"})
    assert out["output"] == "BDZGO"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
    with pytest.raises(ValueError, match="at least one ASCII letter"):
        compare_settings("12345!!!")
