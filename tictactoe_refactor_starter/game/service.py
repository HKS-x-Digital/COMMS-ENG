from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from db import NotFoundError, TicTacToeDB, TicTacToeDBError, ValidationError

from .ai import TicTacToeAI
from .engine import (
    check_draw,
    check_winner,
    create_initial_state,
    get_actor_label,
    get_symbol_for_actor,
    is_legal_move,
    place_symbol,
)
from .models import Actor, GameConfig, GameState, MoveOutcome


class CloudSyncProtocol(Protocol):
    def sync_completed_game(self, game_id: int) -> None: ...


@dataclass
class ServiceDependencies:
    db: TicTacToeDB | None = None
    ai: TicTacToeAI | None = None
    cloud_sync: CloudSyncProtocol | None = None
    enable_db: bool = True
    enable_cloud_sync: bool = False


class TicTacToeService:
    """Application service that coordinates rules, DB persistence, and sync hooks."""

    def __init__(self, deps: ServiceDependencies):
        self.db = deps.db
        self.ai = deps.ai or TicTacToeAI()
        self.cloud_sync = deps.cloud_sync
        self.enable_db = deps.enable_db
        self.enable_cloud_sync = deps.enable_cloud_sync

    def start_game(self, config: GameConfig) -> GameState:
        state = create_initial_state(config)

        if self.enable_db and self.db is not None:
            player2_id = None if config.game_mode == 'AI' else config.player2_id
            difficulty = config.ai_mode.upper() if config.game_mode == 'AI' else None
            first_turn_type = {'player1': 'PLAYER1', 'player2': 'PLAYER2', 'ai': 'AI'}[config.first_turn]

            state.session = self.db.create_game(
                player1_id=config.player1_id or 1,
                player1_symbol=config.player1_symbol,
                game_mode=config.game_mode,
                first_turn_type=first_turn_type,
                difficulty_level=difficulty,
                player2_id=player2_id,
                board_size=3,
            )

        return state

    def apply_human_move(self, state: GameState, row: int, col: int) -> MoveOutcome:
        actor = state.turn
        symbol = get_symbol_for_actor(state, actor)

        if state.game_over:
            return MoveOutcome(accepted=False, message='Game already ended.', next_turn=state.turn)

        if not is_legal_move(state.board, row, col):
            return MoveOutcome(accepted=False, actor=actor, row=row, col=col, message='Illegal move.', next_turn=state.turn)

        place_symbol(state.board, row, col, symbol)

        try:
            self._persist_move(state, actor, row, col)
        except (ValidationError, NotFoundError, TicTacToeDBError) as exc:
            state.board[row][col] = ' '
            return MoveOutcome(accepted=False, actor=actor, row=row, col=col, message=f'DB error: {exc}', next_turn=state.turn)

        return self._finalize_turn(state, actor, symbol, row, col)

    def apply_ai_turn(self, state: GameState) -> MoveOutcome:
        if state.config.game_mode != 'AI' or state.turn != 'ai' or state.game_over:
            return MoveOutcome(accepted=False, message='AI turn not available.', next_turn=state.turn)

        move = self.ai.choose_move(
            board=state.board,
            ai_symbol=state.config.ai_symbol,
            human_symbol=state.config.player1_symbol,
            mode=state.config.ai_mode,
        )
        if move is None:
            return MoveOutcome(accepted=False, actor='ai', message='No legal AI move available.', next_turn=state.turn)

        row, col = move
        place_symbol(state.board, row, col, state.config.ai_symbol)

        try:
            self._persist_move(state, 'ai', row, col)
        except (ValidationError, NotFoundError, TicTacToeDBError) as exc:
            state.board[row][col] = ' '
            return MoveOutcome(accepted=False, actor='ai', row=row, col=col, message=f'DB error: {exc}', next_turn=state.turn)

        return self._finalize_turn(state, 'ai', state.config.ai_symbol, row, col)

    def _persist_move(self, state: GameState, actor: Actor, row: int, col: int) -> None:
        if not (self.enable_db and self.db is not None and state.session is not None):
            state.move_number += 1
            return

        next_move_number = state.move_number + 1
        self.db.insert_move(
            session=state.session,
            actor=actor,
            move_number=next_move_number,
            row_position=row,
            col_position=col,
        )
        state.move_number = next_move_number

    def _finalize_turn(self, state: GameState, actor: Actor, symbol: str, row: int, col: int) -> MoveOutcome:
        if check_winner(state.board, symbol):
            return self._finish_game(state, winner=actor, row=row, col=col)

        if check_draw(state.board):
            return self._finish_game(state, winner=None, row=row, col=col)

        state.turn = self._next_turn(state, actor)
        return MoveOutcome(
            accepted=True,
            actor=actor,
            symbol=symbol,
            row=row,
            col=col,
            message=f"{get_actor_label(state, actor)} moved to ({row}, {col}).",
            next_turn=state.turn,
        )

    def _finish_game(self, state: GameState, winner: Actor | None, row: int, col: int) -> MoveOutcome:
        state.game_over = True
        state.winner = winner

        if winner == 'player1':
            result_code = 'PLAYER1_WIN'
            base_message = f"{state.config.player1_name} wins!"
        elif winner == 'player2':
            result_code = 'PLAYER2_WIN'
            base_message = f"{state.config.player2_name} wins!"
        elif winner == 'ai':
            result_code = 'AI_WIN'
            base_message = 'AI wins!'
        else:
            result_code = 'DRAW'
            base_message = 'Draw game.'
        state.result_code = result_code

        sync_note = ''
        if self.enable_db and self.db is not None and state.session is not None:
            self.db.finish_game(state.session, result_code=result_code, winner_actor=winner)
            self.db.refresh_stats_for_game_players(state.session.game_id)
            if self.enable_cloud_sync and self.cloud_sync is not None:
                try:
                    self.cloud_sync.sync_completed_game(state.session.game_id)
                    sync_note = ' Cloud sync OK.'
                except Exception as exc:  # pragma: no cover - depends on live credentials/services
                    sync_note = f' Cloud sync failed: {type(exc).__name__}: {repr(exc)}'

        return MoveOutcome(
            accepted=True,
            actor=winner if winner is not None else state.turn,
            symbol=None if winner is None else get_symbol_for_actor(state, winner),
            row=row,
            col=col,
            message=base_message + sync_note,
            game_over=True,
            winner=winner,
            result_code=result_code,
            next_turn=None,
        )

    def _next_turn(self, state: GameState, actor: Actor) -> Actor:
        if state.config.game_mode == 'HUMAN':
            return 'player2' if actor == 'player1' else 'player1'
        return 'ai' if actor == 'player1' else 'player1'
