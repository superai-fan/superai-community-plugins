"""Unit tests for board-chess-referee plugin."""

from __future__ import annotations

import pytest

from src.board_chess_referee import (
    PLUGIN_ID,
    STARTING_FEN,
    TOOL_SPEC,
    analyze_chess_position,
    analyze_gomoku_board,
    annotate_pgn,
    handle_tool_call,
    validate_chess_move,
)


def test_starting_position_has_twenty_legal_moves() -> None:
    res = analyze_chess_position(STARTING_FEN)
    assert res["legal_move_count"] == 20
    assert res["status"] == "active"
    assert res["turn"] == "white"
    assert res["material"]["balance_white"] == 0
    assert "a   b   c   d   e   f   g   h" in res["board"]


def test_validate_san_and_uci_opening_moves() -> None:
    san_res = validate_chess_move("e4", STARTING_FEN)
    assert san_res["legal"] is True
    assert san_res["san"] == "e4"
    assert san_res["uci"] == "e2e4"
    assert san_res["fen_after"] == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"

    uci_res = validate_chess_move("g8f6", san_res["fen_after"])
    assert uci_res["legal"] is True
    assert uci_res["san"] == "Nf6"


def test_illegal_move_and_pinned_piece_rejected() -> None:
    bad = validate_chess_move("e5", STARTING_FEN)
    assert bad["legal"] is False
    assert "error" in bad

    pinned_fen = "4k3/8/8/8/8/8/4R3/4K3 b - - 0 1"
    in_check_res = analyze_chess_position(pinned_fen)
    assert in_check_res["in_check"] is True
    assert in_check_res["status"] == "check"

    pin_fen = "4r3/8/8/8/8/8/4N3/4K3 w - - 0 1"
    pinned_move = validate_chess_move("Nc3", pin_fen)
    assert pinned_move["legal"] is False


def test_castling_and_en_passant_and_promotion() -> None:
    castle_fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
    castle = validate_chess_move("O-O", castle_fen)
    assert castle["legal"] is True
    assert castle["is_castling"] is True
    assert "K" not in castle["fen_after"].split()[2]

    ep_fen = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"
    ep = validate_chess_move("exd6", ep_fen)
    assert ep["legal"] is True
    assert ep["is_en_passant"] is True
    assert ep["is_capture"] is True

    promo_fen = "4k3/P7/8/8/8/8/8/4K3 w - - 0 1"
    promo = validate_chess_move("a8=Q", promo_fen)
    assert promo["legal"] is True
    assert promo["promotion"] == "Q"
    assert promo["gives_check"] is True


def test_fools_mate_and_stalemate_detection() -> None:
    fools_pgn = "1. f3 e5 2. g4 Qh4#"
    res = annotate_pgn(fools_pgn)
    assert res["valid"] is True
    assert res["final_status"] == "checkmate"
    assert res["computed_result"] == "0-1"

    stalemate_fen = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"
    sm = analyze_chess_position(stalemate_fen)
    assert sm["is_stalemate"] is True
    assert sm["is_checkmate"] is False
    assert sm["legal_move_count"] == 0


def test_gomoku_win_and_open_four_threat() -> None:
    win_moves = [["B", 7, 3], ["W", 8, 3], ["B", 7, 4], ["W", 8, 4], ["B", 7, 5], ["W", 8, 5], ["B", 7, 6], ["W", 8, 6], ["B", 7, 7]]
    res = analyze_gomoku_board(moves=win_moves)
    assert res["winner"] == "B"
    assert len(res["winning_line"]) == 5

    threat_moves = [["B", 7, 4], ["B", 7, 5], ["B", 7, 6], ["B", 7, 7], ["W", 0, 0]]
    tres = analyze_gomoku_board(moves=threat_moves)
    assert tres["winner"] is None
    assert tres["threats"]["B"]["open_four"] == 1
    assert [7, 3] in tres["threats"]["B"]["winning_moves"]
    assert [7, 8] in tres["threats"]["B"]["winning_moves"]


def test_pgn_annotation_with_comments_and_error() -> None:
    pgn = '[Event "Demo"]\n[White "Alice"]\n[Black "Bob"]\n1. e4 {center} e5 (1... c5) 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0'
    res = annotate_pgn(pgn, unicode=True)
    assert res["valid"] is True
    assert res["headers"]["Event"] == "Demo"
    assert res["computed_result"] == "1-0"
    assert res["ply_count"] == 7
    assert "checkmate" in res["moves"][-1]["tags"]
    assert "\u2655" in res["board"]

    bad_pgn = "1. e4 e5 2. Nf3 Nxe4"
    bad_res = annotate_pgn(bad_pgn)
    assert bad_res["valid"] is False
    assert bad_res["errors"][0]["token"] == "Nxe4"


def test_handle_tool_call_dispatch_and_errors() -> None:
    assert PLUGIN_ID == "superai-board-chess-referee"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("validate_chess_move", {"move": "d4"})
    assert out["legal"] is True
    assert out["san"] == "d4"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})
    with pytest.raises(ValueError, match="FEN"):
        analyze_chess_position("invalid/fen")


def test_gomoku_board_validation_and_unicode_board() -> None:
    grid_rows = ["." * 15 for _ in range(15)]
    grid_rows[7] = ".....BBB......."
    out = handle_tool_call("analyze_gomoku_board", {"board": grid_rows})
    assert out["threats"]["B"]["open_three"] == 1
    assert out["is_draw"] is False
    with pytest.raises(ValueError, match="occupied"):
        analyze_gomoku_board(moves=[["B", 1, 1], ["W", 1, 1]])
