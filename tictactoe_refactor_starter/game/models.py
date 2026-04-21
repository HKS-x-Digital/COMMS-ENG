from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from db import GameSessionContext

Actor = Literal['player1', 'player2', 'ai']
GameMode = Literal['AI', 'HUMAN']
Difficulty = Literal['weak', 'smart']
ResultCode = Literal['PLAYER1_WIN', 'PLAYER2_WIN', 'AI_WIN', 'DRAW']


@dataclass
class GameConfig:
    """Static settings chosen before a round starts."""

    player1_name: str = 'P1'
    player2_name: str = 'P2'
    player1_id: int | None = None
    player2_id: int | None = None
    player1_symbol: str = 'X'
    player2_symbol: str = 'O'
    ai_symbol: str = 'O'
    game_mode: GameMode = 'AI'
    ai_mode: Difficulty = 'weak'
    first_turn: Actor = 'player1'


@dataclass
class GameState:
    """Mutable per-round state shared by Pi and web clients."""

    config: GameConfig
    board: list[list[str]] = field(default_factory=lambda: [[' ' for _ in range(3)] for _ in range(3)])
    turn: Actor = 'player1'
    selected_row: int = 0
    selected_col: int = 0
    game_over: bool = False
    winner: Actor | None = None
    result_code: ResultCode | None = None
    move_number: int = 0
    session: GameSessionContext | None = None

    def clone_board(self) -> list[list[str]]:
        return [row[:] for row in self.board]


@dataclass
class MoveOutcome:
    """Structured result returned after a human or AI action."""

    accepted: bool
    actor: Actor | None = None
    symbol: str | None = None
    row: int | None = None
    col: int | None = None
    message: str = ''
    game_over: bool = False
    winner: Actor | None = None
    result_code: ResultCode | None = None
    next_turn: Actor | None = None
