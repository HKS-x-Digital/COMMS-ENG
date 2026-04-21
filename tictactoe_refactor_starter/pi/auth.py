from __future__ import annotations

import getpass
from dataclasses import dataclass

from db import (
    AccountLockedError,
    AuthenticationError,
    TicTacToeDB,
    TicTacToeDBError,
    ValidationError,
)


@dataclass(frozen=True)
class AuthenticatedPlayer:
    player_id: int
    display_name: str


class PlayerAuthenticator:
    """Terminal-based auth flow reused by the Pi client.

    This keeps login/register prompts out of the game engine and service layer.
    """

    def __init__(self, db_client: TicTacToeDB | None):
        self.db = db_client

    def prompt_player_auth(self, player_label: str, default_demo_id: int) -> AuthenticatedPlayer:
        if self.db is None:
            return AuthenticatedPlayer(default_demo_id, f'{player_label} Demo')

        while True:
            print(f'\n{player_label} account options:')
            print('1. Login')
            print('2. Register')
            print('3. Use demo account')

            choice = input('Choose 1, 2, or 3: ').strip()

            if choice == '1':
                email = input('Email: ').strip()
                password = getpass.getpass('Password: ')
                try:
                    player = self.db.authenticate_player(email=email, password=password)
                    print(f"[INFO] {player_label} authenticated as {player['display_name']}.")
                    return AuthenticatedPlayer(int(player['player_id']), str(player['display_name']))
                except AccountLockedError as exc:
                    print(f'[ERROR] Account locked: {exc}')
                except AuthenticationError as exc:
                    print(f'[ERROR] Login failed: {exc}')
                except ValidationError as exc:
                    print(f'[ERROR] Invalid login input: {exc}')
                except TicTacToeDBError as exc:
                    print(f'[ERROR] Database error during login: {exc}')

            elif choice == '2':
                display_name = input('Display name: ').strip()
                email = input('Email: ').strip()
                password = getpass.getpass('Password: ')
                try:
                    player_id = self.db.register_player(
                        display_name=display_name,
                        email=email,
                        password=password,
                    )
                    print(f'[INFO] {player_label} registered successfully.')
                    return AuthenticatedPlayer(int(player_id), display_name)
                except ValidationError as exc:
                    print(f'[ERROR] Registration failed: {exc}')
                except TicTacToeDBError as exc:
                    print(f'[ERROR] Database error during registration: {exc}')

            elif choice == '3':
                print(f'[INFO] {player_label} using demo account ID {default_demo_id}.')
                return AuthenticatedPlayer(default_demo_id, f'{player_label} Demo')

            else:
                print('[WARN] Invalid choice. Please enter 1, 2, or 3.')
