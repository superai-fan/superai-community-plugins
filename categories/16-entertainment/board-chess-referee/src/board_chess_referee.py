"""Pure-Python chess (FEN/SAN/UCI) and 15x15 Gomoku referee plugin."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-board-chess-referee"
STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

FILES = "abcdefgh"
RANKS = "12345678"
PIECE_VALUES = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9, "K": 0}
UNICODE_PIECES = {
    "K": "\u2654",
    "Q": "\u2655",
    "R": "\u2656",
    "B": "\u2657",
    "N": "\u2658",
    "P": "\u2659",
    "k": "\u265a",
    "q": "\u265b",
    "r": "\u265c",
    "b": "\u265d",
    "n": "\u265e",
    "p": "\u265f",
}
KNIGHT_DELTAS = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]
KING_DELTAS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
BISHOP_DIRS = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
ROOK_DIRS = [(-1, 0), (1, 0), (0, -1), (0, 1)]
GOMOKU_SIZE = 15
GOMOKU_DIRS = [(0, 1), (1, 0), (1, 1), (1, -1)]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_chess_move",
        "description": "Validate a UCI or SAN chess move against a FEN position and return the resulting state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fen": {"type": "string", "description": "FEN string. Defaults to standard starting position."},
                "move": {"type": "string", "description": "Chess move in SAN (e.g. Nf3, O-O, exd5) or UCI (e.g. e2e4)."},
                "render_unicode": {"type": "boolean", "description": "Render pieces with Unicode chess glyphs."},
            },
            "required": ["move"],
        },
    },
    {
        "name": "analyze_chess_position",
        "description": "Analyze a FEN chess position: legal moves, check/mate/stalemate flags, material balance, and board diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fen": {"type": "string", "description": "FEN string. Defaults to standard starting position."},
                "unicode": {"type": "boolean", "description": "Use Unicode glyphs instead of ASCII letters."},
                "include_san": {"type": "boolean", "description": "Include SAN notation for every legal move."},
            },
        },
    },
    {
        "name": "analyze_gomoku_board",
        "description": "Analyze a 15x15 Gomoku board for five-in-a-row wins, open/closed fours, open threes, and immediate winning threats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "board": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "15 strings of length 15 using '.', 'B'/'X', 'W'/'O'.",
                },
                "moves": {
                    "type": "array",
                    "items": {"type": "array"},
                    "description": "Optional move list such as [['B', 7, 7], ['W', 7, 8]].",
                },
                "size": {"type": "integer", "description": "Board size (default 15)."},
            },
        },
    },
    {
        "name": "annotate_pgn",
        "description": "Parse, validate, and annotate a PGN game string with move-by-move status and final board diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pgn": {"type": "string", "description": "PGN text including optional tag pairs and movetext."},
                "unicode": {"type": "boolean", "description": "Render final board with Unicode glyphs."},
            },
            "required": ["pgn"],
        },
    },
]


@dataclass(frozen=True)
class Move:
    src: tuple[int, int]
    dst: tuple[int, int]
    promotion: str | None = None
    is_castling: bool = False
    is_en_passant: bool = False

    def to_uci(self) -> str:
        return square_name(self.src) + square_name(self.dst) + (self.promotion.lower() if self.promotion else "")


@dataclass
class ChessState:
    board: list[list[str | None]]
    turn: str
    castling: str
    en_passant: tuple[int, int] | None
    halfmove: int
    fullmove: int

    def clone(self) -> ChessState:
        return ChessState(
            board=[row[:] for row in self.board],
            turn=self.turn,
            castling=self.castling,
            en_passant=self.en_passant,
            halfmove=self.halfmove,
            fullmove=self.fullmove,
        )

    def to_fen(self) -> str:
        rows: list[str] = []
        for r in range(8):
            empty = 0
            chunks: list[str] = []
            for c in range(8):
                piece = self.board[r][c]
                if piece is None:
                    empty += 1
                else:
                    if empty:
                        chunks.append(str(empty))
                        empty = 0
                    chunks.append(piece)
            if empty:
                chunks.append(str(empty))
            rows.append("".join(chunks))
        ep = square_name(self.en_passant) if self.en_passant is not None else "-"
        castling = self.castling if self.castling else "-"
        return f"{'/'.join(rows)} {self.turn} {castling} {ep} {self.halfmove} {self.fullmove}"


def square_name(sq: tuple[int, int]) -> str:
    row, col = sq
    return f"{FILES[col]}{8 - row}"


def parse_square(name: str) -> tuple[int, int]:
    if len(name) != 2 or name[0] not in FILES or name[1] not in RANKS:
        raise ValueError(f"Invalid square: {name!r}")
    col = FILES.index(name[0])
    row = 8 - int(name[1])
    return (row, col)


def piece_color(piece: str) -> str:
    return "w" if piece.isupper() else "b"


def opposite_color(color: str) -> str:
    return "b" if color == "w" else "w"


def parse_fen(fen: str) -> ChessState:
    parts = fen.strip().split()
    if len(parts) < 4:
        raise ValueError(f"FEN must have at least 4 fields, got {len(parts)}: {fen!r}")
    placement, turn, castling, ep_text = parts[:4]
    halfmove = int(parts[4]) if len(parts) > 4 else 0
    fullmove = int(parts[5]) if len(parts) > 5 else 1
    rank_strs = placement.split("/")
    if len(rank_strs) != 8:
        raise ValueError("FEN board placement must have 8 ranks.")
    board: list[list[str | None]] = []
    valid_pieces = set("PNBRQKpnbrqk")
    for rank_str in rank_strs:
        row: list[str | None] = []
        for ch in rank_str:
            if ch.isdigit():
                row.extend([None] * int(ch))
            elif ch in valid_pieces:
                row.append(ch)
            else:
                raise ValueError(f"Invalid piece token in FEN: {ch!r}")
        if len(row) != 8:
            raise ValueError(f"FEN rank does not have 8 squares: {rank_str!r}")
        board.append(row)
    if turn not in {"w", "b"}:
        raise ValueError(f"Invalid active color in FEN: {turn!r}")
    castling_clean = "" if castling == "-" else castling
    if any(ch not in "KQkq" for ch in castling_clean):
        raise ValueError(f"Invalid castling field in FEN: {castling!r}")
    en_passant = None if ep_text == "-" else parse_square(ep_text)
    if halfmove < 0 or fullmove < 1:
        raise ValueError("FEN halfmove must be >= 0 and fullmove must be >= 1.")
    return ChessState(board=board, turn=turn, castling=castling_clean, en_passant=en_passant, halfmove=halfmove, fullmove=fullmove)


def find_king(state: ChessState, color: str) -> tuple[int, int] | None:
    target = "K" if color == "w" else "k"
    for r in range(8):
        for c in range(8):
            if state.board[r][c] == target:
                return (r, c)
    return None


def is_square_attacked(state: ChessState, sq: tuple[int, int], by_color: str) -> bool:
    tr, tc = sq
    pawn = "P" if by_color == "w" else "p"
    pawn_row = tr + 1 if by_color == "w" else tr - 1
    if 0 <= pawn_row < 8:
        for dc in (-1, 1):
            pc = tc + dc
            if 0 <= pc < 8 and state.board[pawn_row][pc] == pawn:
                return True
    knight = "N" if by_color == "w" else "n"
    for dr, dc in KNIGHT_DELTAS:
        nr, nc = tr + dr, tc + dc
        if 0 <= nr < 8 and 0 <= nc < 8 and state.board[nr][nc] == knight:
            return True
    king = "K" if by_color == "w" else "k"
    for dr, dc in KING_DELTAS:
        nr, nc = tr + dr, tc + dc
        if 0 <= nr < 8 and 0 <= nc < 8 and state.board[nr][nc] == king:
            return True
    bishops = {"B", "Q"} if by_color == "w" else {"b", "q"}
    for dr, dc in BISHOP_DIRS:
        nr, nc = tr + dr, tc + dc
        while 0 <= nr < 8 and 0 <= nc < 8:
            occupant = state.board[nr][nc]
            if occupant is not None:
                if occupant in bishops:
                    return True
                break
            nr += dr
            nc += dc
    rooks = {"R", "Q"} if by_color == "w" else {"r", "q"}
    for dr, dc in ROOK_DIRS:
        nr, nc = tr + dr, tc + dc
        while 0 <= nr < 8 and 0 <= nc < 8:
            occupant = state.board[nr][nc]
            if occupant is not None:
                if occupant in rooks:
                    return True
                break
            nr += dr
            nc += dc
    return False


def is_in_check(state: ChessState, color: str) -> bool:
    king_sq = find_king(state, color)
    if king_sq is None:
        return False
    return is_square_attacked(state, king_sq, opposite_color(color))


def _generate_pseudo_moves(state: ChessState) -> list[Move]:
    moves: list[Move] = []
    color = state.turn
    enemy = opposite_color(color)
    for r in range(8):
        for c in range(8):
            piece = state.board[r][c]
            if piece is None or piece_color(piece) != color:
                continue
            kind = piece.upper()
            if kind == "P":
                direction = -1 if color == "w" else 1
                start_row = 6 if color == "w" else 1
                promo_row = 0 if color == "w" else 7
                one_ahead = r + direction
                if 0 <= one_ahead < 8 and state.board[one_ahead][c] is None:
                    if one_ahead == promo_row:
                        for promo in ("Q", "R", "B", "N"):
                            moves.append(Move((r, c), (one_ahead, c), promotion=promo))
                    else:
                        moves.append(Move((r, c), (one_ahead, c)))
                        two_ahead = r + 2 * direction
                        if r == start_row and state.board[two_ahead][c] is None:
                            moves.append(Move((r, c), (two_ahead, c)))
                for dc in (-1, 1):
                    nc = c + dc
                    if 0 <= one_ahead < 8 and 0 <= nc < 8:
                        target = state.board[one_ahead][nc]
                        if target is not None and piece_color(target) == enemy:
                            if one_ahead == promo_row:
                                for promo in ("Q", "R", "B", "N"):
                                    moves.append(Move((r, c), (one_ahead, nc), promotion=promo))
                            else:
                                moves.append(Move((r, c), (one_ahead, nc)))
                        elif state.en_passant == (one_ahead, nc):
                            moves.append(Move((r, c), (one_ahead, nc), is_en_passant=True))
            elif kind == "N":
                for dr, dc in KNIGHT_DELTAS:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < 8 and 0 <= nc < 8:
                        target = state.board[nr][nc]
                        if target is None or piece_color(target) == enemy:
                            moves.append(Move((r, c), (nr, nc)))
            elif kind in ("B", "R", "Q"):
                dirs = BISHOP_DIRS if kind == "B" else (ROOK_DIRS if kind == "R" else BISHOP_DIRS + ROOK_DIRS)
                for dr, dc in dirs:
                    nr, nc = r + dr, c + dc
                    while 0 <= nr < 8 and 0 <= nc < 8:
                        target = state.board[nr][nc]
                        if target is None:
                            moves.append(Move((r, c), (nr, nc)))
                        else:
                            if piece_color(target) == enemy:
                                moves.append(Move((r, c), (nr, nc)))
                            break
                        nr += dr
                        nc += dc
            elif kind == "K":
                for dr, dc in KING_DELTAS:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < 8 and 0 <= nc < 8:
                        target = state.board[nr][nc]
                        if target is None or piece_color(target) == enemy:
                            moves.append(Move((r, c), (nr, nc)))
                home_row = 7 if color == "w" else 0
                if (r, c) == (home_row, 4) and not is_square_attacked(state, (home_row, 4), enemy):
                    k_flag = "K" if color == "w" else "k"
                    q_flag = "Q" if color == "w" else "q"
                    rook_char = "R" if color == "w" else "r"
                    if (
                        k_flag in state.castling
                        and state.board[home_row][5] is None
                        and state.board[home_row][6] is None
                        and state.board[home_row][7] == rook_char
                        and not is_square_attacked(state, (home_row, 5), enemy)
                        and not is_square_attacked(state, (home_row, 6), enemy)
                    ):
                        moves.append(Move((home_row, 4), (home_row, 6), is_castling=True))
                    if (
                        q_flag in state.castling
                        and state.board[home_row][3] is None
                        and state.board[home_row][2] is None
                        and state.board[home_row][1] is None
                        and state.board[home_row][0] == rook_char
                        and not is_square_attacked(state, (home_row, 3), enemy)
                        and not is_square_attacked(state, (home_row, 2), enemy)
                    ):
                        moves.append(Move((home_row, 4), (home_row, 2), is_castling=True))
    return moves


def apply_move(state: ChessState, move: Move) -> ChessState:
    nxt = state.clone()
    sr, sc = move.src
    dr, dc = move.dst
    piece = nxt.board[sr][sc]
    if piece is None:
        raise ValueError(f"No piece at source square {square_name(move.src)}")
    captured = nxt.board[dr][dc]
    nxt.board[sr][sc] = None
    if move.is_en_passant:
        nxt.board[sr][dc] = None
        captured = "p" if nxt.turn == "w" else "P"
    if move.promotion:
        nxt.board[dr][dc] = move.promotion.upper() if nxt.turn == "w" else move.promotion.lower()
    else:
        nxt.board[dr][dc] = piece
    if move.is_castling:
        if dc == 6:
            nxt.board[dr][5] = nxt.board[dr][7]
            nxt.board[dr][7] = None
        elif dc == 2:
            nxt.board[dr][3] = nxt.board[dr][0]
            nxt.board[dr][0] = None
    new_castling = set(nxt.castling)
    if piece == "K":
        new_castling.difference_update({"K", "Q"})
    elif piece == "k":
        new_castling.difference_update({"k", "q"})
    corner_flags = {(7, 7): "K", (7, 0): "Q", (0, 7): "k", (0, 0): "q"}
    for sq in (move.src, move.dst):
        if sq in corner_flags:
            new_castling.discard(corner_flags[sq])
    nxt.castling = "".join(ch for ch in "KQkq" if ch in new_castling)
    if piece.upper() == "P" and abs(dr - sr) == 2:
        nxt.en_passant = ((sr + dr) // 2, sc)
    else:
        nxt.en_passant = None
    nxt.halfmove = 0 if (piece.upper() == "P" or captured is not None) else nxt.halfmove + 1
    if nxt.turn == "b":
        nxt.fullmove += 1
    nxt.turn = opposite_color(nxt.turn)
    return nxt


def generate_legal_moves(state: ChessState) -> list[Move]:
    legal: list[Move] = []
    for move in _generate_pseudo_moves(state):
        nxt = apply_move(state, move)
        if not is_in_check(nxt, state.turn):
            legal.append(move)
    return legal


def is_insufficient_material(state: ChessState) -> bool:
    pieces: list[tuple[str, int, int]] = []
    for r in range(8):
        for c in range(8):
            p = state.board[r][c]
            if p is not None and p.upper() != "K":
                pieces.append((p.upper(), r, c))
    if not pieces:
        return True
    if len(pieces) == 1 and pieces[0][0] in {"B", "N"}:
        return True
    if len(pieces) == 2 and all(p[0] == "B" for p in pieces):
        sq_colors = {(p[1] + p[2]) % 2 for p in pieces}
        return len(sq_colors) == 1
    return False


def move_to_san(state: ChessState, move: Move, legal_moves: list[Move] | None = None) -> str:
    if legal_moves is None:
        legal_moves = generate_legal_moves(state)
    piece = state.board[move.src[0]][move.src[1]]
    if piece is None:
        raise ValueError("Invalid move source square.")
    kind = piece.upper()
    is_capture = state.board[move.dst[0]][move.dst[1]] is not None or move.is_en_passant
    if move.is_castling:
        base = "O-O" if move.dst[1] == 6 else "O-O-O"
    elif kind == "P":
        prefix = f"{FILES[move.src[1]]}x" if is_capture else ""
        promo = f"={move.promotion.upper()}" if move.promotion else ""
        base = f"{prefix}{square_name(move.dst)}{promo}"
    else:
        ambiguous = [
            m
            for m in legal_moves
            if m.dst == move.dst
            and m.src != move.src
            and state.board[m.src[0]][m.src[1]] == piece
        ]
        disambig = ""
        if ambiguous:
            same_file = any(m.src[1] == move.src[1] for m in ambiguous)
            same_rank = any(m.src[0] == move.src[0] for m in ambiguous)
            if not same_file:
                disambig = FILES[move.src[1]]
            elif not same_rank:
                disambig = str(8 - move.src[0])
            else:
                disambig = square_name(move.src)
        cap_str = "x" if is_capture else ""
        base = f"{kind}{disambig}{cap_str}{square_name(move.dst)}"
    nxt = apply_move(state, move)
    if is_in_check(nxt, nxt.turn):
        nxt_legal = generate_legal_moves(nxt)
        base += "#" if not nxt_legal else "+"
    return base


def _resolve_move(state: ChessState, token: str, legal_moves: list[Move]) -> Move:
    cleaned = token.strip().replace("0-0-0", "O-O-O").replace("0-0", "O-O")
    stripped = cleaned.rstrip("+#!?")
    if re.fullmatch(r"[a-h][1-8][a-h][1-8][qrbnQRBN]?", stripped):
        uci = stripped.lower()
        for mv in legal_moves:
            if mv.to_uci() == uci:
                return mv
        raise ValueError(f"Illegal UCI move {token!r} in position {state.to_fen()}")
    for mv in legal_moves:
        san = move_to_san(state, mv, legal_moves).rstrip("+#")
        if san == stripped:
            return mv
    raise ValueError(f"Illegal or unrecognized move {token!r} in position {state.to_fen()}")


def render_chess_board(state: ChessState, use_unicode: bool = False) -> str:
    lines = ["  +---+---+---+---+---+---+---+---+"]
    for r in range(8):
        cells: list[str] = []
        for c in range(8):
            piece = state.board[r][c]
            if piece is None:
                cells.append(" ")
            elif use_unicode:
                cells.append(UNICODE_PIECES[piece])
            else:
                cells.append(piece)
        lines.append(f"{8 - r} | {' | '.join(cells)} |")
        lines.append("  +---+---+---+---+---+---+---+---+")
    lines.append("    a   b   c   d   e   f   g   h")
    return "\n".join(lines)


def _material_summary(state: ChessState) -> dict[str, Any]:
    counts: dict[str, int] = {k: 0 for k in "PNBRQKpnbrqk"}
    white_score = 0
    black_score = 0
    for r in range(8):
        for c in range(8):
            p = state.board[r][c]
            if p is not None:
                counts[p] += 1
                if p.isupper():
                    white_score += PIECE_VALUES[p]
                else:
                    black_score += PIECE_VALUES[p.upper()]
    return {
        "white_material": white_score,
        "black_material": black_score,
        "balance_white": white_score - black_score,
        "piece_counts": {k: v for k, v in counts.items() if v > 0},
    }


def analyze_chess_position(
    fen: str = STARTING_FEN,
    unicode: bool = False,
    include_san: bool = True,
) -> dict[str, Any]:
    """Analyze a FEN position and report legal moves, status, material, and diagram."""
    state = parse_fen(fen)
    legal_moves = generate_legal_moves(state)
    in_check = is_in_check(state, state.turn)
    is_checkmate = in_check and len(legal_moves) == 0
    is_stalemate = (not in_check) and len(legal_moves) == 0
    insufficient = is_insufficient_material(state)
    status = "active"
    if is_checkmate:
        status = "checkmate"
    elif is_stalemate:
        status = "stalemate"
    elif state.halfmove >= 100:
        status = "draw_50_move"
    elif insufficient:
        status = "draw_insufficient_material"
    elif in_check:
        status = "check"
    move_entries: list[dict[str, str]] = []
    for mv in legal_moves:
        entry = {"uci": mv.to_uci()}
        if include_san:
            entry["san"] = move_to_san(state, mv, legal_moves)
        move_entries.append(entry)
    return {
        "fen": state.to_fen(),
        "turn": "white" if state.turn == "w" else "black",
        "status": status,
        "in_check": in_check,
        "is_checkmate": is_checkmate,
        "is_stalemate": is_stalemate,
        "is_insufficient_material": insufficient,
        "legal_move_count": len(legal_moves),
        "legal_moves": move_entries,
        "material": _material_summary(state),
        "board": render_chess_board(state, use_unicode=unicode),
    }


def validate_chess_move(
    move: str,
    fen: str = STARTING_FEN,
    render_unicode: bool = False,
) -> dict[str, Any]:
    """Validate a single SAN or UCI move against a FEN position."""
    state = parse_fen(fen)
    legal_moves = generate_legal_moves(state)
    try:
        resolved = _resolve_move(state, move, legal_moves)
    except ValueError as exc:
        return {
            "legal": False,
            "input_move": move,
            "fen_before": state.to_fen(),
            "error": str(exc),
        }
    san = move_to_san(state, resolved, legal_moves)
    is_capture = state.board[resolved.dst[0]][resolved.dst[1]] is not None or resolved.is_en_passant
    nxt = apply_move(state, resolved)
    nxt_legal = generate_legal_moves(nxt)
    in_check = is_in_check(nxt, nxt.turn)
    return {
        "legal": True,
        "input_move": move,
        "san": san,
        "uci": resolved.to_uci(),
        "is_capture": is_capture,
        "is_castling": resolved.is_castling,
        "is_en_passant": resolved.is_en_passant,
        "promotion": resolved.promotion,
        "gives_check": in_check,
        "is_checkmate": in_check and len(nxt_legal) == 0,
        "is_stalemate": (not in_check) and len(nxt_legal) == 0,
        "fen_before": state.to_fen(),
        "fen_after": nxt.to_fen(),
        "board": render_chess_board(nxt, use_unicode=render_unicode),
    }


def _normalize_gomoku_cell(ch: str) -> str:
    upper = ch.strip().upper()
    if upper in {"B", "X", "1"}:
        return "B"
    if upper in {"W", "O", "2"}:
        return "W"
    return "."


def _build_gomoku_grid(
    board: list[str] | None = None,
    moves: list[list[Any]] | None = None,
    size: int = GOMOKU_SIZE,
) -> list[list[str]]:
    if size < 5 or size > 25:
        raise ValueError("Gomoku board size must be between 5 and 25.")
    grid = [["." for _ in range(size)] for _ in range(size)]
    if board is not None:
        if len(board) != size:
            raise ValueError(f"Expected {size} board rows, got {len(board)}.")
        for r, row_str in enumerate(board):
            if len(row_str) != size:
                raise ValueError(f"Row {r} must have length {size}, got {len(row_str)}.")
            for c, ch in enumerate(row_str):
                grid[r][c] = _normalize_gomoku_cell(ch)
    if moves is not None:
        for item in moves:
            if len(item) != 3:
                raise ValueError(f"Each Gomoku move must be [color, row, col], got {item!r}.")
            color = _normalize_gomoku_cell(str(item[0]))
            r, c = int(item[1]), int(item[2])
            if color not in {"B", "W"}:
                raise ValueError(f"Invalid Gomoku stone color: {item[0]!r}.")
            if not (0 <= r < size and 0 <= c < size):
                raise ValueError(f"Gomoku move out of bounds: ({r}, {c}).")
            if grid[r][c] != ".":
                raise ValueError(f"Square ({r}, {c}) is already occupied.")
            grid[r][c] = color
    return grid


def _gomoku_line_info(grid: list[list[str]], r: int, c: int, dr: int, dc: int, color: str) -> tuple[int, int, list[list[int]]]:
    size = len(grid)
    cells = [[r, c]]
    open_ends = 0
    nr, nc = r + dr, c + dc
    while 0 <= nr < size and 0 <= nc < size and grid[nr][nc] == color:
        cells.append([nr, nc])
        nr += dr
        nc += dc
    if 0 <= nr < size and 0 <= nc < size and grid[nr][nc] == ".":
        open_ends += 1
    pr, pc = r - dr, c - dc
    while 0 <= pr < size and 0 <= pc < size and grid[pr][pc] == color:
        cells.insert(0, [pr, pc])
        pr -= dr
        pc -= dc
    if 0 <= pr < size and 0 <= pc < size and grid[pr][pc] == ".":
        open_ends += 1
    return len(cells), open_ends, cells


def _render_gomoku_board(grid: list[list[str]]) -> str:
    size = len(grid)
    header = "   " + " ".join(f"{c:X}" if c >= 10 else str(c) for c in range(size))
    lines = [header]
    for r, row in enumerate(grid):
        lines.append(f"{r:2d} " + " ".join(row))
    return "\n".join(lines)


def analyze_gomoku_board(
    board: list[str] | None = None,
    moves: list[list[Any]] | None = None,
    size: int = GOMOKU_SIZE,
) -> dict[str, Any]:
    """Analyze a Gomoku board for wins, open/closed fours, open threes, and winning moves."""
    grid = _build_gomoku_grid(board=board, moves=moves, size=size)
    winner: str | None = None
    winning_line: list[list[int]] = []
    threats: dict[str, dict[str, Any]] = {
        "B": {"open_four": 0, "closed_four": 0, "open_three": 0, "winning_moves": []},
        "W": {"open_four": 0, "closed_four": 0, "open_three": 0, "winning_moves": []},
    }
    seen_segments: set[tuple[str, int, int, int, int]] = set()
    black_stones = 0
    white_stones = 0
    for r in range(size):
        for c in range(size):
            color = grid[r][c]
            if color == ".":
                continue
            if color == "B":
                black_stones += 1
            else:
                white_stones += 1
            for dr, dc in GOMOKU_DIRS:
                pr, pc = r - dr, c - dc
                if 0 <= pr < size and 0 <= pc < size and grid[pr][pc] == color:
                    continue
                length, open_ends, cells = _gomoku_line_info(grid, r, c, dr, dc, color)
                seg_key = (color, r, c, dr, dc)
                if seg_key in seen_segments:
                    continue
                seen_segments.add(seg_key)
                if length >= 5 and winner is None:
                    winner = color
                    winning_line = cells
                elif length == 4 and open_ends == 2:
                    threats[color]["open_four"] += 1
                elif length == 4 and open_ends == 1:
                    threats[color]["closed_four"] += 1
                elif length == 3 and open_ends == 2:
                    threats[color]["open_three"] += 1
    if winner is None:
        for color in ("B", "W"):
            win_pts: list[list[int]] = []
            for r in range(size):
                for c in range(size):
                    if grid[r][c] != ".":
                        continue
                    grid[r][c] = color
                    is_win = any(_gomoku_line_info(grid, r, c, dr, dc, color)[0] >= 5 for dr, dc in GOMOKU_DIRS)
                    grid[r][c] = "."
                    if is_win:
                        win_pts.append([r, c])
            threats[color]["winning_moves"] = win_pts
    return {
        "size": size,
        "stones": {"B": black_stones, "W": white_stones},
        "winner": winner,
        "winning_line": winning_line,
        "threats": threats,
        "is_draw": winner is None and (black_stones + white_stones == size * size),
        "board": _render_gomoku_board(grid),
    }


def _strip_pgn_comments_and_variations(movetext: str) -> str:
    no_braces = re.sub(r"\{[^}]*\}", " ", movetext)
    no_semi = re.sub(r";[^\n]*", " ", no_braces)
    cleaned = no_semi
    while "(" in cleaned and ")" in cleaned:
        updated = re.sub(r"\([^()]*\)", " ", cleaned)
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned


def annotate_pgn(pgn: str, unicode: bool = False) -> dict[str, Any]:
    """Parse, validate, and annotate a PGN game string."""
    headers: dict[str, str] = {}
    body_lines: list[str] = []
    for line in pgn.splitlines():
        stripped = line.strip()
        match = re.fullmatch(r'\[([A-Za-z0-9_]+)\s+"([^"]*)"\]', stripped)
        if match:
            headers[match.group(1)] = match.group(2)
        else:
            body_lines.append(line)
    start_fen = headers.get("FEN", STARTING_FEN)
    state = parse_fen(start_fen)
    raw_movetext = _strip_pgn_comments_and_variations(" ".join(body_lines))
    result_tokens = {"1-0", "0-1", "1/2-1/2", "*"}
    declared_result: str | None = None
    tokens: list[str] = []
    for tok in raw_movetext.split():
        if tok in result_tokens:
            declared_result = tok
            continue
        if re.fullmatch(r"\d+\.+", tok):
            continue
        if re.fullmatch(r"\$\d+", tok):
            continue
        tok_clean = re.sub(r"^\d+\.+", "", tok)
        if tok_clean:
            tokens.append(tok_clean)
    annotated_moves: list[dict[str, Any]] = []
    pgn_chunks: list[str] = []
    errors: list[dict[str, Any]] = []
    for ply, tok in enumerate(tokens, start=1):
        legal = generate_legal_moves(state)
        try:
            mv = _resolve_move(state, tok, legal)
        except ValueError as exc:
            errors.append({"ply": ply, "token": tok, "error": str(exc)})
            break
        san = move_to_san(state, mv, legal)
        tags: list[str] = []
        if state.board[mv.dst[0]][mv.dst[1]] is not None or mv.is_en_passant:
            tags.append("capture")
        if mv.is_castling:
            tags.append("castling")
        if mv.promotion:
            tags.append(f"promotion:{mv.promotion}")
        if san.endswith("#"):
            tags.append("checkmate")
        elif san.endswith("+"):
            tags.append("check")
        move_no = state.fullmove
        side = "white" if state.turn == "w" else "black"
        state = apply_move(state, mv)
        annotated_moves.append(
            {
                "ply": ply,
                "move_number": move_no,
                "side": side,
                "san": san,
                "uci": mv.to_uci(),
                "tags": tags,
                "fen_after": state.to_fen(),
            }
        )
        prefix = f"{move_no}. " if side == "white" else ""
        note = f" {{{', '.join(tags)}}}" if tags else ""
        pgn_chunks.append(f"{prefix}{san}{note}")
    final_analysis = analyze_chess_position(state.to_fen(), unicode=unicode, include_san=False)
    computed_result = "*"
    if final_analysis["is_checkmate"]:
        computed_result = "1-0" if state.turn == "b" else "0-1"
    elif final_analysis["is_stalemate"] or final_analysis["is_insufficient_material"]:
        computed_result = "1/2-1/2"
    return {
        "valid": len(errors) == 0,
        "headers": headers,
        "ply_count": len(annotated_moves),
        "moves": annotated_moves,
        "annotated_pgn": " ".join(pgn_chunks) + (f" {computed_result}" if pgn_chunks else ""),
        "declared_result": declared_result,
        "computed_result": computed_result,
        "final_fen": state.to_fen(),
        "final_status": final_analysis["status"],
        "errors": errors,
        "board": final_analysis["board"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding referee function."""
    args = arguments or {}
    if name == "validate_chess_move":
        return validate_chess_move(
            move=str(args["move"]),
            fen=str(args.get("fen", STARTING_FEN)),
            render_unicode=bool(args.get("render_unicode", False)),
        )
    if name == "analyze_chess_position":
        return analyze_chess_position(
            fen=str(args.get("fen", STARTING_FEN)),
            unicode=bool(args.get("unicode", False)),
            include_san=bool(args.get("include_san", True)),
        )
    if name == "analyze_gomoku_board":
        return analyze_gomoku_board(
            board=args.get("board"),
            moves=args.get("moves"),
            size=int(args.get("size", GOMOKU_SIZE)),
        )
    if name == "annotate_pgn":
        return annotate_pgn(
            pgn=str(args["pgn"]),
            unicode=bool(args.get("unicode", False)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Board & Chess Rules Referee CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(ns.args)
    result = handle_tool_call(ns.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
