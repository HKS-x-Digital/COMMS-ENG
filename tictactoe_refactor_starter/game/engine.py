from __future__ import annotations

from .models import Actor, GameConfig, GameState


def new_board() -> list[list[str]]:
    return [[' ' for _ in range(3)] for _ in range(3)]


def create_initial_state(config: GameConfig) -> GameState:
    return GameState(
        config=config,
        board=new_board(),
        turn=config.first_turn,
    )


def reset_round(state: GameState) -> None:
    state.board = new_board()
    state.turn = state.config.first_turn
    state.selected_row = 0
    state.selected_col = 0
    state.game_over = False
    state.winner = None
    state.result_code = None
    state.move_number = 0
    state.session = None


def get_symbol_for_actor(state: GameState, actor: Actor) -> str:
    if actor == 'player1':
        return state.config.player1_symbol
    if actor == 'player2':
        return state.config.player2_symbol
    return state.config.ai_symbol


def get_actor_label(state: GameState, actor: Actor) -> str:
    if actor == 'player1':
        return f"PLAYER 1 ({state.config.player1_name})"
    if actor == 'player2':
        return f"PLAYER 2 ({state.config.player2_name})"
    return 'AI'


def check_winner(board: list[list[str]], symbol: str) -> bool:
    for r in range(3):
        if board[r][0] == board[r][1] == board[r][2] == symbol:
            return True

    for c in range(3):
        if board[0][c] == board[1][c] == board[2][c] == symbol:
            return True

    if board[0][0] == board[1][1] == board[2][2] == symbol:
        return True

    if board[0][2] == board[1][1] == board[2][0] == symbol:
        return True

    return False


def check_draw(board: list[list[str]]) -> bool:
    return all(board[r][c] != ' ' for r in range(3) for c in range(3))


def get_empty_cells(board: list[list[str]]) -> list[tuple[int, int]]:
    return [(r, c) for r in range(3) for c in range(3) if board[r][c] == ' ']


def is_legal_move(board: list[list[str]], row: int, col: int) -> bool:
    return 0 <= row < 3 and 0 <= col < 3 and board[row][col] == ' '


def place_symbol(board: list[list[str]], row: int, col: int, symbol: str) -> None:
    if not is_legal_move(board, row, col):
        raise ValueError(f'Illegal move at ({row}, {col}).')
    board[row][col] = symbol


def move_cursor(state: GameState, direction: str) -> tuple[int, int]:
    if direction == 'up' and state.selected_row > 0:
        state.selected_row -= 1
    elif direction == 'down' and state.selected_row < 2:
        state.selected_row += 1
    elif direction == 'left' and state.selected_col > 0:
        state.selected_col -= 1
    elif direction == 'right' and state.selected_col < 2:
        state.selected_col += 1

    return state.selected_row, state.selected_col
