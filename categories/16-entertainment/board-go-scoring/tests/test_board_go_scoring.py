"""Unit tests for board-go-scoring."""

import pytest

from src.board_go_scoring import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_position,
    handle_tool_call,
    play_moves,
    render_board,
    score_board,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-board-go-scoring"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_position",
        "play_moves",
        "score_board",
        "render_board",
    }


def test_analyze_position_liberties_and_atari() -> None:
    rows = ["." * 9 for _ in range(9)]
    # White stone at (4,4)=E5 surrounded on 3 sides by Black
    rows[3] = "....B...."
    rows[4] = "...BW...."
    rows[5] = "....B...."
    res = analyze_position(rows)
    assert res["valid"] is True
    assert res["atari_count"] == 1
    assert res["atari_groups"][0]["color"] == "W"
    assert res["atari_groups"][0]["liberties"] == ["F5"]


def test_play_moves_captures_center_stone() -> None:
    # Black surrounds White E5 and captures it on F5
    res = play_moves(["E6", "E5", "D5", "A1", "E4", "A2", "F5"])
    assert res["valid"] is True
    assert res["captures"]["B"] == 1
    assert res["history"][-1]["captured"] == ["E5"]


def test_play_moves_rejects_suicide_and_simple_ko() -> None:
    rows = ["." * 9 for _ in range(9)]
    rows[0] = ".W......."
    rows[1] = "W........"
    with pytest.raises(ValueError, match="suicide"):
        play_moves(["A9"], rows=rows, start_player="B")

    # Classic 1-stone simple-ko around B8 (1,1) and C8 (1,2)
    ko_live = [
        ".BW......",
        "BW.W.....",
        ".BW......",
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
    ]
    # Black plays C8 capturing W at B8; White cannot immediately recapture at B8
    with pytest.raises(ValueError, match="simple-ko"):
        play_moves(["C8", "B8"], rows=ko_live, start_player="B")


def test_score_board_chinese_and_japanese() -> None:
    rows = [
        "B.B...W.W",
        "BBB...WWW",
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
    ]
    res = score_board(rows=rows, komi=5.5, captures_b=2, captures_w=0)
    assert res["territory"]["B"] == 1
    assert res["territory"]["W"] == 1
    assert res["territory"]["dame"] == 69
    assert res["chinese_area"]["B"] == 6.0
    assert res["chinese_area"]["W"] == 11.5
    assert res["japanese_territory"]["B"] == 3.0
    assert res["japanese_territory"]["W"] == 6.5


def test_play_moves_double_pass_ends_game() -> None:
    res = play_moves(["E5", "pass", "pass"])
    assert res["ended_by_double_pass"] is True


def test_render_board_ascii_and_svg() -> None:
    out = render_board(moves=["E5", "C3", "G7"], format="both", title="Opening")
    assert "A B C D E F G H J" in out["ascii"]
    assert "+" in out["ascii"]
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("play_moves", {"moves": ["E5"]})
    assert out["next_player"] == "W"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Invalid Go coordinate"):
        play_moves(["I5"])
