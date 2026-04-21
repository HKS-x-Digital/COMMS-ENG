from __future__ import annotations

import random
from dataclasses import dataclass

from .engine import check_draw, check_winner, get_empty_cells, place_symbol


@dataclass
class AISettings:
    trace: bool = False
    trace_board: bool = False


class TicTacToeAI:
    """Reusable AI engine extracted from the original Project7 minimax logic."""

    def __init__(self, settings: AISettings | None = None):
        self.settings = settings or AISettings()

    def _trace(self, message: str, depth: int = 0) -> None:
        if self.settings.trace:
            print(f"{'  ' * depth}{message}")

    def _trace_board(self, board: list[list[str]], depth: int = 0) -> None:
        if not (self.settings.trace and self.settings.trace_board):
            return
        indent = '  ' * depth
        for r, row in enumerate(board):
            rendered = ' | '.join(cell if cell != ' ' else '.' for cell in row)
            print(f'{indent}{rendered}')
            if r < 2:
                print(f'{indent}---------')

    def choose_move(self, board: list[list[str]], ai_symbol: str, human_symbol: str, mode: str) -> tuple[int, int] | None:
        if mode == 'weak':
            return self.weak_move(board)
        return self.smart_move(board, ai_symbol=ai_symbol, human_symbol=human_symbol)

    def weak_move(self, board: list[list[str]]) -> tuple[int, int] | None:
        empty = get_empty_cells(board)
        return random.choice(empty) if empty else None

    def smart_move(self, board: list[list[str]], ai_symbol: str, human_symbol: str) -> tuple[int, int] | None:
        best_score = -999
        best_move: tuple[int, int] | None = None

        for row, col in get_empty_cells(board):
            board[row][col] = ai_symbol
            score = self._minimax(board, depth=0, is_maximizing=False, alpha=-999, beta=999, ai_symbol=ai_symbol, human_symbol=human_symbol)
            board[row][col] = ' '
            if score > best_score:
                best_score = score
                best_move = (row, col)

        return best_move

    def _minimax(
        self,
        board: list[list[str]],
        depth: int,
        is_maximizing: bool,
        alpha: int,
        beta: int,
        ai_symbol: str,
        human_symbol: str,
    ) -> int:
        node_type = 'MAX' if is_maximizing else 'MIN'
        self._trace(f'[MINIMAX] depth={depth} node={node_type} alpha={alpha} beta={beta}', depth)
        self._trace_board(board, depth)

        if check_winner(board, ai_symbol):
            return 10 - depth
        if check_winner(board, human_symbol):
            return depth - 10
        if check_draw(board):
            return 0

        if is_maximizing:
            max_eval = -999
            for row, col in get_empty_cells(board):
                board[row][col] = ai_symbol
                evaluation = self._minimax(board, depth + 1, False, alpha, beta, ai_symbol, human_symbol)
                board[row][col] = ' '
                max_eval = max(max_eval, evaluation)
                alpha = max(alpha, evaluation)
                if beta <= alpha:
                    break
            return max_eval

        min_eval = 999
        for row, col in get_empty_cells(board):
            board[row][col] = human_symbol
            evaluation = self._minimax(board, depth + 1, True, alpha, beta, ai_symbol, human_symbol)
            board[row][col] = ' '
            min_eval = min(min_eval, evaluation)
            beta = min(beta, evaluation)
            if beta <= alpha:
                break
        return min_eval

    def apply_move(self, board: list[list[str]], move: tuple[int, int] | None, symbol: str) -> tuple[int, int] | None:
        if move is None:
            return None
        row, col = move
        place_symbol(board, row, col, symbol)
        return move
