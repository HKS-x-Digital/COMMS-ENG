from __future__ import annotations

from game.models import GameState, MoveOutcome

BLACK = (0, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
ORANGE = (255, 165, 0)
YELLOW = (255, 255, 0)
WHITE = (255, 255, 255)
RED = (255, 0, 0)

CELLS = {
    (0, 0): [(0, 0), (1, 0), (0, 1), (1, 1)],
    (0, 1): [(3, 0), (4, 0), (3, 1), (4, 1)],
    (0, 2): [(6, 0), (7, 0), (6, 1), (7, 1)],
    (1, 0): [(0, 3), (1, 3), (0, 4), (1, 4)],
    (1, 1): [(3, 3), (4, 3), (3, 4), (4, 4)],
    (1, 2): [(6, 3), (7, 3), (6, 4), (7, 4)],
    (2, 0): [(0, 6), (1, 6), (0, 7), (1, 7)],
    (2, 1): [(3, 6), (4, 6), (3, 7), (4, 7)],
    (2, 2): [(6, 6), (7, 6), (6, 7), (7, 7)],
}
GRID_LINES = [2, 5]


class PiBoardRenderer:
    """Sense HAT board renderer extracted from the original draw_board logic."""

    def __init__(self, sense):
        self.sense = sense

    def draw_board(self, state: GameState) -> None:
        self.sense.clear(BLACK)

        for x in GRID_LINES:
            for y in range(8):
                self.sense.set_pixel(x, y, GREEN)

        for y in GRID_LINES:
            for x in range(8):
                self.sense.set_pixel(x, y, GREEN)

        player1_symbol = state.config.player1_symbol
        opponent_symbol = state.config.ai_symbol if state.config.game_mode == 'AI' else state.config.player2_symbol

        for row in range(3):
            for col in range(3):
                if state.board[row][col] == player1_symbol:
                    for x, y in CELLS[(row, col)]:
                        self.sense.set_pixel(x, y, BLUE)
                elif state.board[row][col] == opponent_symbol:
                    for x, y in CELLS[(row, col)]:
                        self.sense.set_pixel(x, y, ORANGE)

        if not state.game_over and state.board[state.selected_row][state.selected_col] == ' ':
            for x, y in CELLS[(state.selected_row, state.selected_col)]:
                self.sense.set_pixel(x, y, YELLOW)

    def show_status(self, message: str, colour=WHITE, scroll_speed: float = 0.05) -> None:
        self.sense.show_message(message, text_colour=colour, scroll_speed=scroll_speed)

    def show_menu(self, menu_controller) -> None:
        for line in menu_controller.get_shell_lines():
            print(f'[INFO] {line}')
        self.show_status(menu_controller.get_led_message(), colour=WHITE)

    def show_outcome(self, outcome: MoveOutcome) -> None:
        colour = RED if not outcome.accepted else WHITE
        print(f"[INFO] {outcome.message}")
        if outcome.game_over:
            self.show_status(outcome.message, colour=WHITE)
        elif not outcome.accepted:
            self.show_status(outcome.message, colour=colour)
