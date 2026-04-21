from __future__ import annotations

import time

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cloud_sync import GoogleSheetsSync
from config import AppConfig, load_db_config, load_google_sheets_config
from db import TicTacToeDB, TicTacToeDBError
from game.engine import move_cursor
from game.service import ServiceDependencies, TicTacToeService
from pi.auth import PlayerAuthenticator
from pi.menu import MenuController
from pi.renderer import PiBoardRenderer
from pi.sense_adapter import SenseHat


class PiClient:
    """Raspberry Pi entry point using the refactored menu, service, and sync layers."""

    def __init__(self):
        app_config = AppConfig()
        db_client = TicTacToeDB(load_db_config()) if app_config.enable_db else None

        cloud_sync = None
        if app_config.enable_cloud_sync and db_client is not None:
            sheets_config = load_google_sheets_config()
            if sheets_config is not None:
                cloud_sync = GoogleSheetsSync(db_client=db_client, config=sheets_config)
            else:
                print('[WARN] Cloud sync enabled, but Google Sheets settings are incomplete. Sync disabled.')

        self.app_config = app_config
        self.db_client = db_client
        self.auth = PlayerAuthenticator(db_client)
        self.sense = SenseHat()
        self.renderer = PiBoardRenderer(self.sense)
        self.menu = MenuController()
        self.service = TicTacToeService(
            ServiceDependencies(
                db=db_client,
                cloud_sync=cloud_sync,
                enable_db=app_config.enable_db,
                enable_cloud_sync=cloud_sync is not None,
            )
        )
        self.state = None
        self.in_gameplay = False

    def bootstrap(self) -> None:
        print('[INFO] SYSTEM STARTED')
        print('[INFO] Tic-Tac-Toe initialized.')
        print('[INFO] Menu controls: LEFT/RIGHT = change option | MIDDLE = confirm | UP = reshuffle name choices')
        print('[INFO] Menu quit: DOWN at the first menu screen exits the program')
        print('[INFO] Gameplay controls: UP/DOWN/LEFT/RIGHT = move cursor | MIDDLE = place symbol')
        print('[INFO] Game-over controls: MIDDLE = play again | DOWN = return to menu | UP = quit')

        player1 = self.auth.prompt_player_auth('Player 1', 1)
        self.menu.set_player1(player1.player_id, player1.display_name)
        self.menu.reset()
        self.renderer.show_menu(self.menu)

    def authenticate_player2(self) -> tuple[int, str]:
        player2 = self.auth.prompt_player_auth('Player 2', 2)
        return player2.player_id, player2.display_name

    def start_round_from_menu(self) -> None:
        config = self.menu.build_config()
        self.state = self.service.start_game(config)
        self.in_gameplay = True
        print('[INFO] NEW GAME')
        print(f'[INFO] P1={config.player1_name} ({config.player1_symbol}) | Mode={config.game_mode} | First={config.first_turn}')
        self.renderer.draw_board(self.state)
        if self.state.turn == 'ai':
            outcome = self.service.apply_ai_turn(self.state)
            self.renderer.draw_board(self.state)
            self.renderer.show_outcome(outcome)

    def replay_same_settings(self) -> None:
        print('[INFO] Restarting with the same settings.')
        self.start_round_from_menu()

    def return_to_menu(self) -> None:
        print('[INFO] Returning to main menu.')
        self.state = None
        self.in_gameplay = False
        self.menu.reset()
        self.renderer.show_menu(self.menu)

    def graceful_shutdown(self) -> None:
        print('[INFO] Exiting Tic-Tac-Toe cleanly.')
        self.sense.clear()
        raise SystemExit

    def handle_menu_event(self, direction: str) -> None:
        if self.menu.state.stage == 0 and direction == 'down':
            self.graceful_shutdown()
        elif self.menu.state.stage == 0 and direction == 'up':
            print('[INFO] Reshuffling Player 1 name choices.')
            self.menu.generate_name_options()
            self.renderer.show_menu(self.menu)
        elif direction in {'left', 'right'}:
            self.menu.rotate_option(direction)
            self.renderer.show_menu(self.menu)
        elif direction == 'middle':
            should_start, message = self.menu.confirm_selection(authenticate_player2=self.authenticate_player2)
            print(f'[INFO] {message}')
            if should_start:
                self.start_round_from_menu()
            else:
                self.renderer.show_menu(self.menu)
        elif direction == 'down' and self.menu.state.stage == 5:
            self.start_round_from_menu()

    def handle_gameplay_event(self, direction: str) -> None:
        if self.state is None:
            return

        if self.state.game_over:
            if direction == 'middle':
                self.replay_same_settings()
            elif direction == 'down':
                self.return_to_menu()
            elif direction == 'up':
                self.graceful_shutdown()
            return

        if self.state.turn in {'player1', 'player2'}:
            if direction in {'up', 'down', 'left', 'right'}:
                move_cursor(self.state, direction)
                self.renderer.draw_board(self.state)
            elif direction == 'middle':
                outcome = self.service.apply_human_move(self.state, self.state.selected_row, self.state.selected_col)
                self.renderer.draw_board(self.state)
                self.renderer.show_outcome(outcome)
                if outcome.accepted and self.state.turn == 'ai' and not self.state.game_over:
                    ai_outcome = self.service.apply_ai_turn(self.state)
                    self.renderer.draw_board(self.state)
                    self.renderer.show_outcome(ai_outcome)

    def run(self):
        self.bootstrap()
        try:
            while True:
                for event in self.sense.stick.get_events():
                    if event.action != 'pressed':
                        continue

                    if self.in_gameplay:
                        self.handle_gameplay_event(event.direction)
                    else:
                        self.handle_menu_event(event.direction)

                time.sleep(0.05)
        except KeyboardInterrupt:
            print('[INFO] Ctrl+C received. Shutting down cleanly.')
            self.sense.clear()
        except TicTacToeDBError as exc:
            print(f'[ERROR] Fatal database error: {exc}')
            self.renderer.show_status('DB FATAL')
            self.sense.clear()


if __name__ == '__main__':
    PiClient().run()
