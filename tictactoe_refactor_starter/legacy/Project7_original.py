"""
Sense HAT Tic-Tac-Toe with:
- Finite-state-menu configuration flow
- Human vs AI mode
- Human vs Human mode
- Weak AI (random choice)
- Smart AI (minimax with alpha-beta pruning)
- Verbose shell logging for debugging/demo purposes

This version keeps the repaired gameplay logic intact and adds detailed,
assignment-quality comments so the program is easier to read, explain, and
maintain.
"""

from __future__ import annotations

import random
import string
import time
import getpass

from db import (
    DBConfig,
    GameSessionContext,
    TicTacToeDB,
    TicTacToeDBError,
    ValidationError,
    NotFoundError,
    AuthenticationError,
    AccountLockedError,
)

db = TicTacToeDB(
    DBConfig(
        host="localhost",
        port=3306,
        user="tictactoe_app",
        password="StrongPassword123!",
        database="tictactoe_bus_project",
    )
)

try:
    # The real hardware API used on the Raspberry Pi.
    from sense_hat import SenseHat
except ImportError:
    # -----------------------------------------------------------------
    # FALLBACK MOCKS
    # -----------------------------------------------------------------
    # These lightweight classes let the file be imported and syntax-checked
    # on systems that do not have a Sense HAT attached. This is useful for:
    # - static code review on a laptop
    # - running simple logic checks in a normal Python environment
    # - verifying that edits did not introduce syntax errors
    #
    # The mock versions intentionally do as little as possible. They only
    # implement the methods this project actually calls.
    # -----------------------------------------------------------------
    class _MockEvent:
        """Simple stand-in for a joystick event object."""

        def __init__(self, direction="middle", action="released"):
            self.direction = direction
            self.action = action

    class _MockStick:
        """Provides an empty event list so the main loop remains idle."""

        def get_events(self):
            return []

    class SenseHat:  # type: ignore
        """Fallback Sense HAT interface used when hardware is unavailable."""

        def __init__(self):
            self.stick = _MockStick()

        def clear(self, *args, **kwargs):
            pass

        def set_pixel(self, *args, **kwargs):
            pass

        def show_message(self, message, text_colour=None, scroll_speed=0.05):
            print(f"[LED] {message}")


# =========================================================
# HARDWARE SETUP
# =========================================================
# Create one shared Sense HAT instance for the entire program.
# The LED matrix is cleared immediately so the program starts with a clean
# display regardless of what was shown previously.
sense = SenseHat()
sense.clear()


# =========================================================
# COLOUR CONSTANTS
# =========================================================
# These RGB tuples are used to color the LED matrix.
BLACK = (0, 0, 0)      # background / empty LED
GREEN = (0, 255, 0)    # grid lines
BLUE = (0, 0, 255)     # Player 1 pieces
ORANGE = (255, 165, 0) # Player 2 or AI pieces
YELLOW = (255, 255, 0) # current cursor highlight
WHITE = (255, 255, 255)# neutral text / draw messages
RED = (255, 0, 0)      # warnings, such as invalid move feedback


# =========================================================
# DEBUG / TRACE FLAGS
# =========================================================
# These switches control how much minimax detail is printed to the shell.
# Keeping them as variables makes it easy to reduce output later if needed.
MINIMAX_TRACE = True
MINIMAX_TRACE_BOARD = True


# =========================================================
# GAME STATE VARIABLES
# =========================================================
# The board is a 3x3 matrix of strings. A space means the cell is empty.
board = [[" ", " ", " "],
         [" ", " ", " "],
         [" ", " ", " "]]

# Symbols used by the different participants.
player_symbol = "X"
player2_symbol = "O"
ai_symbol = "O"

# Configuration chosen through the menu.
ai_mode = "weak"          # valid values: "weak" or "smart"
game_mode = "AI"          # valid values: "AI" or "HUMAN"
first_turn = "player1"    # valid values: "player1", "player2", or "ai"
turn = "player1"          # current active turn in the live match

# High-level state flags.
game_over = False
menu_stage = 0             # 0=name, 1=symbol, 2=mode, 3=ai difficulty,
                           # 4=first turn, 5=start, 6=gameplay

# Cursor position on the 3x3 logical board.
selected_row = 0
selected_col = 0

# Running score totals across rounds.
player1_score = 0
player2_score = 0
ai_score = 0

# =========================================================
# DATABASE / PERSISTENCE STATE
# =========================================================
DB_ENABLED = True

current_session: GameSessionContext | None = None
current_move_number = 0

# Temporary fixed test players from seed data.
# These should later come from real login/registration flow.
current_db_player1_id: int | None = 1
current_db_player2_id: int | None = 2

# Name-selection state.
# Player 1 picks a one-letter initial from four random choices.
player_name = ""
player2_name = "P2"
name_options: list[str] = []
name_index = 0

# Menu indices used to cycle options with left/right input.
symbol_index = 0
mode_index = 0
ai_index = 0
turn_index = 0

# Option lists shown in the menu.
symbols = ["X", "O"]
game_modes = ["AI", "HUMAN"]
ai_modes = ["WEAK", "SMART"]


# =========================================================
# LED GRID MAPPING
# =========================================================
# The Sense HAT LED matrix is 8x8, but Tic-Tac-Toe only needs a 3x3 board.
# Each logical cell is therefore expanded into a 2x2 LED block, with row/col
# separators in between. This mapping lets the rest of the game reason in
# normal 3x3 coordinates while the renderer translates them to LED pixels.
cells = {
    (0, 0): [(0, 0), (1, 0), (0, 1), (1, 1)],
    (0, 1): [(3, 0), (4, 0), (3, 1), (4, 1)],
    (0, 2): [(6, 0), (7, 0), (6, 1), (7, 1)],
    (1, 0): [(0, 3), (1, 3), (0, 4), (1, 4)],
    (1, 1): [(3, 3), (4, 3), (3, 4), (4, 4)],
    (1, 2): [(6, 3), (7, 3), (6, 4), (7, 4)],
    (2, 0): [(0, 6), (1, 6), (0, 7), (1, 7)],
    (2, 1): [(3, 6), (4, 6), (3, 7), (4, 7)],
    (2, 2): [(6, 6), (7, 6), (6, 7), (7, 7)]
}

# LED columns/rows that form the visible grid separators.
grid_lines = [2, 5]


# =========================================================
# SHELL OUTPUT HELPERS
# =========================================================
def shell(message: str, level: str = "INFO"):
    """Print a consistently formatted shell message.

    Centralizing shell output makes the program's text feedback cleaner and
    easier to update. Every major event in the game goes through this helper.
    """
    print(f"[{level}] {message}")


def divider(title: str = ""):
    """Print a visual divider to make the shell output easier to scan."""
    if title:
        print(f"\n========== {title} ==========")
    else:
        print("\n" + "=" * 40)


def board_as_string(indent: str = "") -> str:
    """Return the current 3x3 board as an ASCII string.

    Empty cells are displayed as '.' so it is easy to distinguish them from
    whitespace when printed in the shell or inside minimax traces.
    """
    rows = []
    for r in range(3):
        row = " | ".join(board[r][c] if board[r][c] != " " else "." for c in range(3))
        rows.append(f"{indent}{row}")
        if r < 2:
            rows.append(f"{indent}---------")
    return "\n".join(rows)


def print_board(context: str = "CURRENT BOARD"):
    """Print a labeled snapshot of the current board."""
    divider(context)
    print(board_as_string())


# =========================================================
# LABEL / LOOKUP HELPERS
# =========================================================
def get_turn_options() -> list[str]:
    """Return valid first-turn options for the current game mode.

    AI games only need PLAYER1 or AI.
    Human-vs-human games need PLAYER1 or PLAYER2.
    """
    return ["PLAYER1", "AI"] if game_mode == "AI" else ["PLAYER1", "PLAYER2"]


def get_actor_label(actor: str) -> str:
    """Convert an internal actor id into a readable label for shell output."""
    if actor == "player1":
        return f"PLAYER 1 ({player_name})" if player_name else "PLAYER 1"
    if actor == "player2":
        return f"PLAYER 2 ({player2_name})"
    if actor == "ai":
        return "AI"
    return actor.upper()


def get_symbol_for_turn(actor: str) -> str:
    """Return the correct symbol for the active actor."""
    if actor == "player1":
        return player_symbol
    if actor == "player2":
        return player2_symbol
    return ai_symbol


def get_opponent_symbol() -> str:
    """Return the non-player1 symbol currently used on the board.

    In AI mode, the opponent is the AI. In HUMAN mode, the opponent is
    Player 2. This helper keeps the rendering code independent of mode.
    """
    return ai_symbol if game_mode == "AI" else player2_symbol


def get_actor_colour(actor: str):
    """Return the LED colour associated with the given actor.

    This helper is currently mostly for readability / future expansion.
    """
    return BLUE if actor == "player1" else ORANGE


def score_summary() -> str:
    """Return a human-readable score line appropriate to the current mode."""
    if game_mode == "AI":
        return f"Score -> P1: {player1_score} | AI: {ai_score}"
    return f"Score -> P1: {player1_score} | P2: {player2_score}"

def get_db_first_turn_type() -> str:
    """Translate internal first_turn state into the database enum format."""
    mapping = {
        "player1": "PLAYER1",
        "player2": "PLAYER2",
        "ai": "AI",
    }
    return mapping[first_turn]


def get_db_player_ids_for_current_game() -> tuple[int, int | None]:
    """Return the database player IDs for the current match."""
    if current_db_player1_id is None:
        raise ValueError("Player 1 database ID is not set.")

    if game_mode == "AI":
        return current_db_player1_id, None

    if current_db_player2_id is None:
        raise ValueError("Player 2 database ID is not set for HUMAN mode.")

    return current_db_player1_id, current_db_player2_id

# =========================================================
# MENU HELPERS
# =========================================================
def format_name_choices() -> str:
    """Return the name choices as a string with the current choice highlighted."""
    formatted = []
    for i, option in enumerate(name_options):
        if i == name_index:
            formatted.append(f"[{option}]")
        else:
            formatted.append(option)
    return " ".join(formatted)


def generate_name_options():
    """Generate four unique random uppercase letters for Player 1 to choose from."""
    global name_options, name_index
    name_options = random.sample(list(string.ascii_uppercase), 4)
    name_index = 0
    shell(f"Generated player name choices: {', '.join(name_options)}")


def show_name_selection():
    """Display the Player 1 name-initial selection screen."""
    # Safety fallback: ensure choices exist before trying to display them.
    if not name_options:
        generate_name_options()

    shell("Menu Stage 0/5: Choose Player 1 name initial.")
    shell("LEFT/RIGHT = change option | MIDDLE = confirm | UP = reshuffle | DOWN = exit")
    shell(f"Name choices: {format_name_choices()}")
    sense.show_message(f"P1 {name_options[name_index]}", text_colour=WHITE, scroll_speed=0.05)


def show_menu():
    """Render the current menu stage on both the shell and the LED display.

    The menu acts like a finite state machine. The variable menu_stage tells us
    which configuration screen should currently be shown.
    """
    if menu_stage == 0:
        show_name_selection()

    elif menu_stage == 1:
        shell("Menu Stage 1/5: Choose Player 1 symbol.")
        shell("LEFT/RIGHT = change symbol | MIDDLE = confirm")
        shell(f"Current symbol: {symbols[symbol_index]}")
        sense.show_message(f"SYMBOL {symbols[symbol_index]}", text_colour=BLUE, scroll_speed=0.05)

    elif menu_stage == 2:
        shell("Menu Stage 2/5: Choose game mode.")
        shell("LEFT/RIGHT = change mode | MIDDLE = confirm")
        shell(f"Current mode: {game_modes[mode_index]}")
        sense.show_message(f"MODE {game_modes[mode_index]}", text_colour=WHITE, scroll_speed=0.05)

    elif menu_stage == 3:
        # This stage only matters in AI mode. HUMAN mode skips directly from
        # mode selection to first-turn selection.
        shell("Menu Stage 3/5: Choose AI difficulty.")
        shell("LEFT/RIGHT = change difficulty | MIDDLE = confirm")
        shell(f"Current AI difficulty: {ai_modes[ai_index]}")
        sense.show_message(f"AI {ai_modes[ai_index]}", text_colour=ORANGE, scroll_speed=0.05)

    elif menu_stage == 4:
        options = get_turn_options()
        shell("Menu Stage 4/5: Choose who goes first.")
        shell("LEFT/RIGHT = change first turn | MIDDLE = confirm")
        shell(f"Options: {options}")
        shell(f"Current first turn selection: {options[turn_index]}")
        sense.show_message(f"FIRST {options[turn_index]}", text_colour=WHITE, scroll_speed=0.05)

    elif menu_stage == 5:
        shell("Menu Stage 5/5: Start the game.")
        shell("MIDDLE or DOWN = start game")
        sense.show_message("START GAME", text_colour=GREEN, scroll_speed=0.05)


def change_option(direction: str):
    """Handle LEFT/RIGHT menu input by cycling the current stage's options."""
    global name_index, symbol_index, mode_index, ai_index, turn_index

    # Moving right means +1 through the option list. Moving left means -1.
    delta = 1 if direction == "right" else -1

    if menu_stage == 0:
        if not name_options:
            generate_name_options()
        name_index = (name_index + delta) % len(name_options)
        shell(f"Selected Player 1 name initial: {name_options[name_index]}")

    elif menu_stage == 1:
        symbol_index = (symbol_index + delta) % len(symbols)
        shell(f"Selected symbol: {symbols[symbol_index]}")

    elif menu_stage == 2:
        mode_index = (mode_index + delta) % len(game_modes)
        shell(f"Selected game mode: {game_modes[mode_index]}")

    elif menu_stage == 3:
        ai_index = (ai_index + delta) % len(ai_modes)
        shell(f"Selected AI difficulty: {ai_modes[ai_index]}")

    elif menu_stage == 4:
        options = get_turn_options()
        turn_index = (turn_index + delta) % len(options)
        shell(f"Selected first turn: {options[turn_index]}")

    show_menu()


def confirm_option():
    """Apply the currently highlighted menu choice and advance the FSM.

    This function is the heart of the menu finite state machine. Each stage:
    1. commits the current selection
    2. updates the relevant configuration variable(s)
    3. moves to the next stage
    """
    global menu_stage, player_name, player_symbol, player2_symbol, ai_symbol
    global game_mode, ai_mode, first_turn, turn_index

    if menu_stage == 0:
        if not name_options:
            generate_name_options()
        player_name = name_options[name_index]
        shell(f"Player 1 name confirmed: {player_name}")
        menu_stage = 1

    elif menu_stage == 1:
        # Player 1 chooses a symbol, and the other participant automatically
        # receives the opposite symbol.
        player_symbol = symbols[symbol_index]
        opponent_symbol = "O" if player_symbol == "X" else "X"
        player2_symbol = opponent_symbol
        ai_symbol = opponent_symbol
        shell(f"Player 1 symbol confirmed: {player_symbol}")
        shell(f"Opponent symbol automatically set to: {opponent_symbol}")
        menu_stage = 2

    elif menu_stage == 2:
        game_mode = game_modes[mode_index]
        global current_db_player2_id
        if game_mode == "HUMAN":
            current_db_player2_id = prompt_player_auth("Player 2", 2)
        turn_index = 0
        shell(f"Game mode confirmed: {game_mode}")

        # In HUMAN mode, AI difficulty is irrelevant, so the FSM skips that menu.
        if game_mode == "AI":
            menu_stage = 3
        else:
            menu_stage = 4

    elif menu_stage == 3:
        ai_mode = ai_modes[ai_index].lower()
        turn_index = 0
        shell(f"AI difficulty confirmed: {ai_mode.upper()}")
        menu_stage = 4

    elif menu_stage == 4:
        selected_turn = get_turn_options()[turn_index]
        if selected_turn == "PLAYER1":
            first_turn = "player1"
        elif selected_turn == "PLAYER2":
            first_turn = "player2"
        else:
            first_turn = "ai"

        shell(f"First turn confirmed: {get_actor_label(first_turn)}")
        menu_stage = 5

    show_menu()


def return_to_menu():
    """Return from gameplay to the first menu screen."""
    global menu_stage, game_over, turn_index, current_session, current_move_number

    divider("RETURN TO MENU")
    shell("Returning to main menu and generating a fresh set of name choices.")
    menu_stage = 0
    game_over = False
    turn_index = 0
    current_session = None
    current_move_number = 0
    generate_name_options()
    show_menu()

def graceful_shutdown():
    """Exit the program cleanly."""
    divider("SHUTDOWN")
    shell("Exiting Tic-Tac-Toe cleanly.")
    sense.clear()
    raise SystemExit

def prompt_player_auth(player_label: str, default_demo_id: int) -> int:
    """Authenticate or register a player through the terminal."""
    divider(f"{player_label} AUTH")

    while True:
        print(f"\n{player_label} account options:")
        print("1. Login")
        print("2. Register")
        print("3. Use demo account")

        choice = input("Choose 1, 2, or 3: ").strip()

        if choice == "1":
            email = input("Email: ").strip()
            password = getpass.getpass("Password: ")

            try:
                player = db.authenticate_player(email=email, password=password)
                shell(f"{player_label} authenticated as {player['display_name']}.")
                return int(player["player_id"])

            except AccountLockedError as exc:
                shell(f"Account locked: {exc}", level="ERROR")

            except AuthenticationError as exc:
                shell(f"Login failed: {exc}", level="ERROR")

            except ValidationError as exc:
                shell(f"Invalid login input: {exc}", level="ERROR")

            except TicTacToeDBError as exc:
                shell(f"Database error during login: {exc}", level="ERROR")

        elif choice == "2":
            display_name = input("Display name: ").strip()
            email = input("Email: ").strip()
            password = getpass.getpass("Password: ")

            try:
                player_id = db.register_player(
                    display_name=display_name,
                    email=email,
                    password=password,
                )
                shell(f"{player_label} registered successfully with player_id={player_id}.")
                return int(player_id)

            except ValidationError as exc:
                shell(f"Registration failed: {exc}", level="ERROR")

            except TicTacToeDBError as exc:
                shell(f"Database error during registration: {exc}", level="ERROR")

        elif choice == "3":
            shell(f"{player_label} using demo account ID {default_demo_id}.")
            return default_demo_id

        else:
            shell("Invalid choice. Please enter 1, 2, or 3.", level="WARN")

# =========================================================
# CORE BOARD LOGIC
# =========================================================
def reset_board():
    """Reset the logical board and round state for a new match."""
    global board, selected_row, selected_col, game_over, turn

    board = [[" ", " ", " "],
             [" ", " ", " "],
             [" ", " ", " "]]

    selected_row = 0
    selected_col = 0
    game_over = False
    turn = first_turn

    shell("Board reset completed.")
    shell("Cursor reset to (0, 0).")
    shell(f"Opening turn: {get_actor_label(turn)}")


def draw_board():
    """Render the current board state on the Sense HAT LED matrix.

    Rendering rules:
    - green lines show the grid
    - blue blocks show Player 1 moves
    - orange blocks show Player 2 / AI moves
    - yellow block shows the active cursor if the selected cell is empty
    """
    sense.clear(BLACK)

    # Draw vertical grid lines.
    for x in grid_lines:
        for y in range(8):
            sense.set_pixel(x, y, GREEN)

    # Draw horizontal grid lines.
    for y in grid_lines:
        for x in range(8):
            sense.set_pixel(x, y, GREEN)

    opponent_symbol = get_opponent_symbol()

    # Draw occupied cells.
    for row in range(3):
        for col in range(3):
            if board[row][col] == player_symbol:
                for x, y in cells[(row, col)]:
                    sense.set_pixel(x, y, BLUE)
            elif board[row][col] == opponent_symbol:
                for x, y in cells[(row, col)]:
                    sense.set_pixel(x, y, ORANGE)

    # Only show the cursor during active play, and only when the selected cell
    # is still open. This keeps the display less confusing after game over.
    if not game_over and board[selected_row][selected_col] == " ":
        for x, y in cells[(selected_row, selected_col)]:
            sense.set_pixel(x, y, YELLOW)


# =========================================================
# WIN / DRAW CHECKS
# =========================================================
def check_winner(symbol: str) -> bool:
    """Return True if the given symbol currently has a winning line."""
    # Check all rows.
    for r in range(3):
        if board[r][0] == board[r][1] == board[r][2] == symbol:
            return True

    # Check all columns.
    for c in range(3):
        if board[0][c] == board[1][c] == board[2][c] == symbol:
            return True

    # Check both diagonals.
    if board[0][0] == board[1][1] == board[2][2] == symbol:
        return True

    if board[0][2] == board[1][1] == board[2][0] == symbol:
        return True

    return False


def check_draw() -> bool:
    """Return True when no empty cells remain on the board."""
    return all(board[r][c] != " " for r in range(3) for c in range(3))


def get_empty_cells() -> list[tuple[int, int]]:
    """Return a list of all currently legal moves."""
    return [(r, c) for r in range(3) for c in range(3) if board[r][c] == " "]


# =========================================================
# MINIMAX HELPERS
# =========================================================
def trace_minimax(message: str, depth: int = 0):
    """Print an indented minimax trace line when tracing is enabled."""
    if MINIMAX_TRACE:
        print(f"{'  ' * depth}{message}")


def trace_board(depth: int = 0):
    """Print the board under the current minimax node when enabled."""
    if MINIMAX_TRACE and MINIMAX_TRACE_BOARD:
        indent = "  " * depth
        print(board_as_string(indent=indent))


def minimax(depth: int, is_maximizing: bool, alpha: int, beta: int) -> int:
    """Evaluate the board recursively using minimax + alpha-beta pruning.

    Interpretation used in this program:
    - AI is the maximizing player
    - Player 1 is the minimizing player

    This is correct because minimax is only used in AI mode, where the AI always
    plays against Player 1. HUMAN mode never calls minimax.

    Scoring:
    - positive score = good for AI
    - negative score = good for Player 1
    - depth adjustment rewards faster wins and slower losses
    """
    node_type = "MAX" if is_maximizing else "MIN"
    trace_minimax(f"[MINIMAX] Enter depth={depth} node={node_type} alpha={alpha} beta={beta}", depth)
    trace_board(depth)

    # -----------------------------
    # Terminal board states
    # -----------------------------
    if check_winner(ai_symbol):
        score = 10 - depth
        trace_minimax(f"[MINIMAX] Terminal AI win -> return {score}", depth)
        return score

    if check_winner(player_symbol):
        score = depth - 10
        trace_minimax(f"[MINIMAX] Terminal Player 1 win -> return {score}", depth)
        return score

    if check_draw():
        trace_minimax("[MINIMAX] Terminal draw -> return 0", depth)
        return 0

    # -----------------------------
    # Maximizing step: AI's turn
    # -----------------------------
    if is_maximizing:
        max_eval = -999
        trace_minimax("[MINIMAX] AI is trying to maximize the score.", depth)

        for r, c in get_empty_cells():
            # Try the move.
            board[r][c] = ai_symbol
            trace_minimax(f"[MINIMAX] Try AI move at ({r}, {c})", depth)
            trace_board(depth)

            # Evaluate the reply from the minimizing side.
            evaluation = minimax(depth + 1, False, alpha, beta)

            # Undo the move so the next candidate starts from the same board.
            board[r][c] = " "
            max_eval = max(max_eval, evaluation)
            alpha = max(alpha, evaluation)

            trace_minimax(
                f"[MINIMAX] Undo AI move at ({r}, {c}) -> eval={evaluation}, max_eval={max_eval}, alpha={alpha}",
                depth,
            )

            # Alpha-beta pruning rule:
            # if alpha has caught up to or exceeded beta, this branch cannot
            # improve the parent's decision, so the remaining siblings are skipped.
            if beta <= alpha:
                trace_minimax(f"[MINIMAX] PRUNE at MAX because beta ({beta}) <= alpha ({alpha})", depth)
                break

        trace_minimax(f"[MINIMAX] Return {max_eval} from MAX node", depth)
        return max_eval

    # -----------------------------
    # Minimizing step: Player 1's turn
    # -----------------------------
    min_eval = 999
    trace_minimax("[MINIMAX] Player 1 is trying to minimize the score.", depth)

    for r, c in get_empty_cells():
        board[r][c] = player_symbol
        trace_minimax(f"[MINIMAX] Try Player 1 move at ({r}, {c})", depth)
        trace_board(depth)

        evaluation = minimax(depth + 1, True, alpha, beta)

        board[r][c] = " "
        min_eval = min(min_eval, evaluation)
        beta = min(beta, evaluation)

        trace_minimax(
            f"[MINIMAX] Undo Player 1 move at ({r}, {c}) -> eval={evaluation}, min_eval={min_eval}, beta={beta}",
            depth,
        )

        if beta <= alpha:
            trace_minimax(f"[MINIMAX] PRUNE at MIN because beta ({beta}) <= alpha ({alpha})", depth)
            break

    trace_minimax(f"[MINIMAX] Return {min_eval} from MIN node", depth)
    return min_eval


# =========================================================
# AI MOVES
# =========================================================
def weak_ai_move():
    """Choose a random legal move for the weak AI."""
    empty_cells = get_empty_cells()
    if not empty_cells:
        shell("Weak AI found no available moves.", level="WARN")
        return

    move = random.choice(empty_cells)
    board[move[0]][move[1]] = ai_symbol
    shell(f"Weak AI chose move {move} at random.")


def smart_ai_move():
    """Choose the best legal move using minimax search."""
    divider("SMART AI SEARCH")
    shell("Smart AI is evaluating every legal move with minimax + alpha-beta pruning.")
    print_board("BOARD BEFORE AI SEARCH")

    best_score = -999
    best_move = None

    # Evaluate every legal move independently, keeping the highest score.
    for r, c in get_empty_cells():
        divider(f"EVALUATING CANDIDATE MOVE ({r}, {c})")
        board[r][c] = ai_symbol
        print_board("BOARD WITH TENTATIVE AI MOVE")
        score = minimax(0, False, -999, 999)
        board[r][c] = " "

        shell(f"Candidate move ({r}, {c}) received score {score}.")

        if score > best_score:
            best_score = score
            best_move = (r, c)
            shell(f"New best move found: {best_move} with score {best_score}.")

    if best_move is None:
        shell("Smart AI could not find a legal move.", level="WARN")
        return

    board[best_move[0]][best_move[1]] = ai_symbol
    shell(f"Smart AI selected final move {best_move} with best score {best_score}.")


def ai_move():
    """Dispatch to the correct AI strategy based on the chosen difficulty."""
    if ai_mode == "weak":
        weak_ai_move()
    else:
        smart_ai_move()


# =========================================================
# GAME FLOW HELPERS
# =========================================================
def announce_turn_instructions():
    """Print the controls and current actor for the active turn."""
    if game_over:
        return

    if turn == "ai":
        shell("Waiting for AI move. Human input is ignored during the AI turn.")
        return

    actor = get_actor_label(turn)
    symbol = get_symbol_for_turn(turn)
    shell(f"It is now {actor}'s turn using symbol '{symbol}'.")
    shell("Controls: UP/DOWN/LEFT/RIGHT = move cursor | MIDDLE = place symbol")
    shell(f"Cursor is currently at ({selected_row}, {selected_col}).")

def finish_game(winner: str | None = None):
    """Handle the end of a round, update score, show the result,
    and finalize the game in the database.

    winner values:
    - "player1"
    - "player2"
    - "ai"
    - None for a draw
    """
    global game_over, player1_score, player2_score, ai_score

    game_over = True

    # -----------------------------------------------------
    # DETERMINE DATABASE RESULT CODE / WINNER ACTOR
    # -----------------------------------------------------
    if winner == "player1":
        result_code = "PLAYER1_WIN"
        winner_actor = "player1"
        player1_score += 1

    elif winner == "player2":
        result_code = "PLAYER2_WIN"
        winner_actor = "player2"
        player2_score += 1

    elif winner == "ai":
        result_code = "AI_WIN"
        winner_actor = "ai"
        ai_score += 1

    else:
        result_code = "DRAW"
        winner_actor = None

    # -----------------------------------------------------
    # FINALIZE THE GAME IN THE DATABASE
    # -----------------------------------------------------
    if DB_ENABLED and current_session is not None:
        try:
            db.finish_game(
                session=current_session,
                result_code=result_code,
                winner_actor=winner_actor,
            )
            db.refresh_stats_for_game_players(current_session.game_id)

            shell(
                f"Game finalized in database successfully. "
                f"game_id={current_session.game_id}, result={result_code}"
            )
            shell(
                f"Player statistics refreshed successfully for game_id={current_session.game_id}"
            )

            summary_rows = db.fetch_stat_summary_for_game_players(current_session.game_id)

            if summary_rows:
                divider("UPDATED PLAYER STATISTICS")
                for row in summary_rows:
                    shell(
                        f"{row['display_name']} -> "
                        f"games={row['total_games']}, "
                        f"wins={row['wins']}, "
                        f"losses={row['losses']}, "
                        f"draws={row['draws']}, "
                        f"win_rate={row['win_rate']}%"
                    )
            else:
                shell("No player statistics were found to display.", level="WARN")

        except (ValidationError, NotFoundError, TicTacToeDBError) as exc:
            shell(f"Failed to finalize game in database: {exc}", level="ERROR")
            sense.show_message("DB FINISH ERR", text_colour=RED, scroll_speed=0.05)

    # -----------------------------------------------------
    # LOCAL RESULT MESSAGES
    # -----------------------------------------------------
    if winner == "player1":
        shell(f"{get_actor_label('player1')} wins the round!", level="RESULT")
        sense.show_message(f"{player_name or 'P1'} WINS", text_colour=BLUE, scroll_speed=0.05)

    elif winner == "player2":
        shell(f"{get_actor_label('player2')} wins the round!", level="RESULT")
        sense.show_message("P2 WINS", text_colour=ORANGE, scroll_speed=0.05)

    elif winner == "ai":
        shell("AI wins the round!", level="RESULT")
        sense.show_message("AI WINS", text_colour=ORANGE, scroll_speed=0.05)

    else:
        shell("The round ends in a draw.", level="RESULT")
        sense.show_message("DRAW", text_colour=WHITE, scroll_speed=0.05)

    print_board("FINAL BOARD")
    shell(score_summary())
    shell("Game over options: MIDDLE = play again | DOWN = return to menu, then DOWN again at the first menu = exit")


def evaluate_board_after_move(actor: str, symbol: str) -> bool:
    """Check whether a move ended the round.

    Returns True if the move produced either a win or a draw, so the caller can
    stop normal turn progression immediately.
    """
    if check_winner(symbol):
        finish_game(actor)
        return True

    if check_draw():
        finish_game(None)
        return True

    return False

def rollback_local_move(row: int, col: int):
    """Undo a local board move if DB persistence fails."""
    board[row][col] = " "
    draw_board()
    print_board("BOARD AFTER LOCAL ROLLBACK")
    
    
def player_move():
    """Execute a human move and persist it to the database.

    This function is used by both:
    - Player 1 in AI mode
    - Player 1 and Player 2 in HUMAN mode

    Order of operations:
    1. validate move
    2. place symbol locally
    3. persist move to DB
    4. if DB fails, undo local move
    5. evaluate win/draw
    6. perform turn transition
    """
    global turn, current_move_number

    actor = turn
    symbol = get_symbol_for_turn(actor)
    actor_label = get_actor_label(actor)

    shell(f"{actor_label} pressed MIDDLE at cell ({selected_row}, {selected_col}).")

    # -----------------------------------------------------
    # 1) REJECT ILLEGAL MOVES BEFORE ALTERING THE BOARD
    # -----------------------------------------------------
    if board[selected_row][selected_col] != " ":
        shell(
            f"Illegal move rejected. Cell ({selected_row}, {selected_col}) already contains "
            f"'{board[selected_row][selected_col]}'.",
            level="WARN",
        )
        sense.show_message("CELL BUSY", text_colour=RED, scroll_speed=0.05)
        return

    # -----------------------------------------------------
    # 2) PLACE THE MOVE LOCALLY FIRST
    # -----------------------------------------------------
    board[selected_row][selected_col] = symbol
    shell(f"{actor_label} placed '{symbol}' at ({selected_row}, {selected_col}).")
    draw_board()
    print_board(f"BOARD AFTER {actor_label} MOVE")
    time.sleep(0.15)

    # -----------------------------------------------------
    # 3) PERSIST THE MOVE TO THE DATABASE
    # -----------------------------------------------------
    if DB_ENABLED:
        if current_session is None:
            shell("No active DB session exists for this game.", level="ERROR")
            rollback_local_move(selected_row, selected_col)
            sense.show_message("DB SESSION", text_colour=RED, scroll_speed=0.05)
            return

        next_move_number = current_move_number + 1

        try:
            db.insert_move(
                session=current_session,
                actor=actor,
                move_number=next_move_number,
                row_position=selected_row,
                col_position=selected_col,
            )
            current_move_number = next_move_number
            shell(
                f"Move persisted successfully. "
                f"game_id={current_session.game_id}, move_number={current_move_number}"
            )

        except (ValidationError, NotFoundError, TicTacToeDBError) as exc:
            shell(f"Failed to persist move to database: {exc}", level="ERROR")
            rollback_local_move(selected_row, selected_col)
            sense.show_message("DB MOVE ERR", text_colour=RED, scroll_speed=0.05)
            return

    # -----------------------------------------------------
    # 4) STOP IMMEDIATELY IF THE MOVE ENDED THE ROUND
    # -----------------------------------------------------
    if evaluate_board_after_move(actor, symbol):
        return

    # -----------------------------------------------------
    # 5) NORMAL TURN TRANSITION
    # -----------------------------------------------------
    if game_mode == "HUMAN":
        turn = "player2" if actor == "player1" else "player1"
        shell(f"Turn passes from {actor_label} to {get_actor_label(turn)}.")
        announce_turn_instructions()
        return

    # AI mode: human move finishes, then AI acts
    turn = "ai"
    shell(f"Turn passes from {actor_label} to AI.")
    announce_turn_instructions()
    ai_turn()

def find_new_move(before_board, after_board):
    """Return the (row, col) cell that changed between two board states."""
    for r in range(3):
        for c in range(3):
            if before_board[r][c] != after_board[r][c]:
                return r, c
    return None

def ai_turn():
    """Execute the AI turn when the game is in AI mode and persist the move."""
    global turn, current_move_number

    if game_mode != "AI" or game_over or turn != "ai":
        return

    divider("AI TURN")
    shell(f"AI difficulty: {ai_mode.upper()}")
    shell("AI is thinking...")
    time.sleep(0.35)

    # Snapshot board before the AI acts
    before_board = [row[:] for row in board]

    # AI makes its move locally
    ai_move()

    # Detect which cell changed
    changed_cell = find_new_move(before_board, board)
    if changed_cell is None:
        shell("AI move could not be determined from board diff.", level="ERROR")
        sense.show_message("AI MOVE ERR", text_colour=RED, scroll_speed=0.05)
        return

    ai_row, ai_col = changed_cell

    # Persist AI move to DB
    if DB_ENABLED:
        if current_session is None:
            shell("No active DB session exists for this game.", level="ERROR")
            sense.show_message("DB SESSION", text_colour=RED, scroll_speed=0.05)
            return

        next_move_number = current_move_number + 1

        try:
            db.insert_move(
                session=current_session,
                actor="ai",
                move_number=next_move_number,
                row_position=ai_row,
                col_position=ai_col,
            )
            current_move_number = next_move_number
            shell(
                f"AI move persisted successfully. "
                f"game_id={current_session.game_id}, move_number={current_move_number}"
            )
        except (ValidationError, NotFoundError, TicTacToeDBError) as exc:
            shell(f"Failed to persist AI move to database: {exc}", level="ERROR")
            sense.show_message("DB AI ERR", text_colour=RED, scroll_speed=0.05)
            return

    draw_board()
    print_board("BOARD AFTER AI MOVE")
    time.sleep(0.15)

    if evaluate_board_after_move("ai", ai_symbol):
        return

    turn = "player1"
    shell("AI turn complete. Control returns to Player 1.")
    announce_turn_instructions()


# =========================================================
# CURSOR CONTROL
# =========================================================
def move_cursor(direction: str):
    """Move the selection cursor within board boundaries.

    The cursor is clamped to the 3x3 board, so attempts to move beyond the edge
    are ignored and reported in the shell.
    """
    global selected_row, selected_col

    old_position = (selected_row, selected_col)

    if direction == "up" and selected_row > 0:
        selected_row -= 1
    elif direction == "down" and selected_row < 2:
        selected_row += 1
    elif direction == "left" and selected_col > 0:
        selected_col -= 1
    elif direction == "right" and selected_col < 2:
        selected_col += 1

    new_position = (selected_row, selected_col)

    if new_position == old_position:
        shell(f"Cursor stayed at {new_position}. That move would go out of bounds.", level="WARN")
    else:
        cell_value = board[selected_row][selected_col]
        readable_value = cell_value if cell_value != " " else "EMPTY"
        shell(f"Cursor moved from {old_position} to {new_position}. Cell status: {readable_value}")

    draw_board()


# =========================================================
# START / RESTART HELPERS
# =========================================================
def print_active_settings():
    """Print the currently selected settings before a round begins."""
    divider("ACTIVE SETTINGS")
    shell(f"Player 1 name: {player_name}")
    shell(f"Player 1 symbol: {player_symbol}")
    shell(f"Game mode: {game_mode}")

    if game_mode == "AI":
        shell(f"AI symbol: {ai_symbol}")
        shell(f"AI difficulty: {ai_mode.upper()}")
    else:
        shell(f"Player 2 symbol: {player2_symbol}")

    shell(f"First turn: {get_actor_label(first_turn)}")


def start_game():
    """Transition from the menu FSM into live gameplay and create a DB game session."""
    global menu_stage, current_session, current_move_number

    divider("NEW GAME")
    print_active_settings()
    reset_board()

    # Reset runtime DB tracking for the new round.
    current_session = None
    current_move_number = 0

    # -----------------------------------------------------
    # CREATE DATABASE GAME SESSION
    # -----------------------------------------------------
    if DB_ENABLED:
        try:
            player1_id, player2_id = get_db_player_ids_for_current_game()

            db_difficulty = ai_mode.upper() if game_mode == "AI" else None
            db_first_turn = get_db_first_turn_type()

            current_session = db.create_game(
                player1_id=player1_id,
                player1_symbol=player_symbol,
                game_mode=game_mode,
                first_turn_type=db_first_turn,
                difficulty_level=db_difficulty,
                player2_id=player2_id,
                board_size=3,
            )

            shell(
                f"Database game session created successfully. "
                f"game_id={current_session.game_id}, settings_id={current_session.settings_id}"
            )

        except (ValidationError, NotFoundError, TicTacToeDBError, ValueError) as exc:
            shell(f"Failed to create database game session: {exc}", level="ERROR")
            sense.show_message("DB ERROR", text_colour=RED, scroll_speed=0.05)

            # Do not enter live gameplay if the DB game row was not created.
            # This keeps the application state consistent.
            menu_stage = 5
            return

    # -----------------------------------------------------
    # ENTER LIVE GAMEPLAY ONLY AFTER DB SETUP SUCCEEDS
    # -----------------------------------------------------
    menu_stage = 6
    draw_board()
    print_board("EMPTY BOARD")
    announce_turn_instructions()

    # If the AI was selected to go first, trigger it immediately.
    if turn == "ai":
        ai_turn()


def replay_same_settings():
    """Start another round without changing any configuration settings."""
    divider("RESTART ROUND")
    shell("Restarting with the same settings.")
    start_game()


# =========================================================
# MAIN LOOP
# =========================================================
def main():
    """Run the event-driven application loop.

    Overall control structure:
    - menu_stage < 6  -> menu finite state machine is active
    - menu_stage == 6 -> gameplay is active

    Within gameplay:
    - if game_over is True, only restart/menu-return inputs are honored
    - otherwise, only the current human player's input is processed
    """
    divider("SYSTEM STARTED")
    shell("Tic-Tac-Toe initialized.")
    shell("Menu controls: LEFT/RIGHT = change option | MIDDLE = confirm | UP = reshuffle name choices")
    shell("Menu quit: DOWN at the first menu screen exits the program")
    shell("Gameplay controls: UP/DOWN/LEFT/RIGHT = move cursor | MIDDLE = place symbol")
    shell("Game-over controls: MIDDLE = play again | DOWN = return to menu | UP = quit")

    # Prepare the first menu screen.
    global current_db_player1_id, current_db_player2_id
    current_db_player1_id = prompt_player_auth("Player 1", 1)
    current_db_player2_id = 2
    generate_name_options()
    show_menu()

    while True:
        # Poll every joystick event accumulated since the previous iteration.
        events = sense.stick.get_events()

        for event in events:
            # Ignore "held" and "released" events. This program only reacts to
            # fresh button presses, which prevents repeated accidental input.
            if event.action != "pressed":
                continue

            # -------------------------------------------------
            # MENU STATE
            # -------------------------------------------------
            if menu_stage < 6:
                # DOWN at the very first menu screen exits the program.
                if menu_stage == 0 and event.direction == "down":
                    graceful_shutdown()

                # UP at the name screen reshuffles the available initials.
                elif menu_stage == 0 and event.direction == "up":
                    shell("Reshuffling Player 1 name choices.")
                    generate_name_options()
                    show_menu()

                elif event.direction in ["left", "right"]:
                    change_option(event.direction)

                elif event.direction == "middle":
                    # Stage 5 is the start screen, so middle begins the game.
                    if menu_stage == 5:
                        start_game()
                    else:
                        confirm_option()

                elif event.direction == "down" and menu_stage == 5:
                    start_game()

            # -------------------------------------------------
            # GAMEPLAY STATE
            # -------------------------------------------------
            else:
                # Once the round ends, gameplay inputs are disabled and only the
                # restart / return-to-menu commands remain active.
                if game_over:
                    if event.direction == "middle":
                        replay_same_settings()
                    elif event.direction == "down":
                        return_to_menu()
                    elif event.direction == "up":
                        graceful_shutdown()

                # During active play, only human-controlled turns accept input.
                else:
                    if turn in ["player1", "player2"]:
                        if event.direction == "up":
                            move_cursor("up")
                        elif event.direction == "down":
                            move_cursor("down")
                        elif event.direction == "left":
                            move_cursor("left")
                        elif event.direction == "right":
                            move_cursor("right")
                        elif event.direction == "middle":
                            player_move()

        # Small sleep prevents busy-waiting and reduces CPU usage.
        time.sleep(0.05)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        divider("KEYBOARD INTERRUPT")
        shell("Ctrl+C received. Shutting down cleanly.")
        sense.clear()
        print()
    except TicTacToeDBError as exc:
        divider("DATABASE ERROR")
        shell(f"Fatal database error: {exc}", level="ERROR")
        sense.show_message("DB FATAL", text_colour=RED, scroll_speed=0.05)
        sense.clear()
        print()
