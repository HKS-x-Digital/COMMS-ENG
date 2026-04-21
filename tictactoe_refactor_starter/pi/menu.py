from __future__ import annotations

import random
import string
from dataclasses import dataclass, field
from typing import Callable

from game.models import GameConfig


@dataclass
class MenuState:
    """Finite-state menu model extracted from the original Project7 menu flow."""

    stage: int = 0
    name_options: list[str] = field(default_factory=list)
    name_index: int = 0
    symbol_index: int = 0
    mode_index: int = 0
    ai_index: int = 0
    turn_index: int = 0
    player1_id: int | None = None
    player2_id: int | None = None
    player1_display_name: str = 'P1'
    player2_display_name: str = 'P2'
    symbols: list[str] = field(default_factory=lambda: ['X', 'O'])
    game_modes: list[str] = field(default_factory=lambda: ['AI', 'HUMAN'])
    ai_modes: list[str] = field(default_factory=lambda: ['WEAK', 'SMART'])


class MenuController:
    """Finite-state menu controller for Pi runtime configuration."""

    def __init__(self):
        self.state = MenuState()
        self.generate_name_options()

    def reset(self) -> None:
        self.state.stage = 0
        self.state.name_index = 0
        self.state.symbol_index = 0
        self.state.mode_index = 0
        self.state.ai_index = 0
        self.state.turn_index = 0
        self.state.player2_id = None
        self.state.player2_display_name = 'P2'
        self.generate_name_options()

    def set_player1(self, player_id: int, display_name: str) -> None:
        self.state.player1_id = player_id
        self.state.player1_display_name = display_name or 'P1'

    def generate_name_options(self) -> None:
        self.state.name_options = random.sample(list(string.ascii_uppercase), 4)
        self.state.name_index = 0

    def get_turn_options(self, mode: str) -> list[str]:
        return ['PLAYER1', 'AI'] if mode == 'AI' else ['PLAYER1', 'PLAYER2']

    def rotate_option(self, direction: str) -> None:
        delta = 1 if direction == 'right' else -1
        stage = self.state.stage

        if stage == 0:
            self.state.name_index = (self.state.name_index + delta) % len(self.state.name_options)
        elif stage == 1:
            self.state.symbol_index = (self.state.symbol_index + delta) % len(self.state.symbols)
        elif stage == 2:
            self.state.mode_index = (self.state.mode_index + delta) % len(self.state.game_modes)
            self.state.turn_index = 0
        elif stage == 3:
            self.state.ai_index = (self.state.ai_index + delta) % len(self.state.ai_modes)
        elif stage == 4:
            options = self.get_turn_options(self.current_mode)
            self.state.turn_index = (self.state.turn_index + delta) % len(options)

    @property
    def current_mode(self) -> str:
        return self.state.game_modes[self.state.mode_index]

    @property
    def current_player1_initial(self) -> str:
        return self.state.name_options[self.state.name_index]

    def confirm_selection(self, authenticate_player2: Callable[[], tuple[int, str]] | None = None) -> tuple[bool, str]:
        stage = self.state.stage

        if stage == 0:
            self.state.player1_display_name = self.current_player1_initial
            self.state.stage = 1
            return False, f'Player 1 name set to {self.state.player1_display_name}.'

        if stage == 1:
            self.state.stage = 2
            return False, f'Player 1 symbol set to {self.state.symbols[self.state.symbol_index]}.'

        if stage == 2:
            if self.current_mode == 'HUMAN' and authenticate_player2 is not None:
                player2_id, player2_name = authenticate_player2()
                self.state.player2_id = player2_id
                self.state.player2_display_name = player2_name
                self.state.stage = 4
                self.state.turn_index = 0
                return False, f'Game mode set to HUMAN. Player 2 is {player2_name}.'

            self.state.player2_id = None
            self.state.player2_display_name = 'AI'
            self.state.stage = 3
            self.state.turn_index = 0
            return False, 'Game mode set to AI.'

        if stage == 3:
            self.state.stage = 4
            self.state.turn_index = 0
            return False, f'AI difficulty set to {self.state.ai_modes[self.state.ai_index]}.'

        if stage == 4:
            first_turn = self.build_config().first_turn
            self.state.stage = 5
            label = {'player1': 'PLAYER 1', 'player2': 'PLAYER 2', 'ai': 'AI'}[first_turn]
            return False, f'First turn set to {label}.'

        return True, 'Starting game.'

    def build_config(self) -> GameConfig:
        player1_symbol = self.state.symbols[self.state.symbol_index]
        opponent_symbol = 'O' if player1_symbol == 'X' else 'X'
        mode = self.current_mode
        turn_options = self.get_turn_options(mode)
        selected_turn = turn_options[self.state.turn_index]
        first_turn = {'PLAYER1': 'player1', 'PLAYER2': 'player2', 'AI': 'ai'}[selected_turn]

        player2_name = 'AI' if mode == 'AI' else self.state.player2_display_name
        player2_id = None if mode == 'AI' else self.state.player2_id

        return GameConfig(
            player1_name=self.state.player1_display_name,
            player2_name=player2_name,
            player1_id=self.state.player1_id,
            player2_id=player2_id,
            player1_symbol=player1_symbol,
            player2_symbol=opponent_symbol,
            ai_symbol=opponent_symbol,
            game_mode=mode,  # type: ignore[arg-type]
            ai_mode=self.state.ai_modes[self.state.ai_index].lower(),  # type: ignore[arg-type]
            first_turn=first_turn,  # type: ignore[arg-type]
        )

    def get_shell_lines(self) -> list[str]:
        stage = self.state.stage
        if stage == 0:
            return [
                'Menu Stage 0/5: Choose Player 1 name initial.',
                'LEFT/RIGHT = change option | MIDDLE = confirm | UP = reshuffle | DOWN = exit',
                f"Name choices: {' '.join(f'[{x}]' if i == self.state.name_index else x for i, x in enumerate(self.state.name_options))}",
            ]
        if stage == 1:
            return [
                'Menu Stage 1/5: Choose Player 1 symbol.',
                'LEFT/RIGHT = change symbol | MIDDLE = confirm',
                f'Current symbol: {self.state.symbols[self.state.symbol_index]}',
            ]
        if stage == 2:
            return [
                'Menu Stage 2/5: Choose game mode.',
                'LEFT/RIGHT = change mode | MIDDLE = confirm',
                f'Current mode: {self.current_mode}',
            ]
        if stage == 3:
            return [
                'Menu Stage 3/5: Choose AI difficulty.',
                'LEFT/RIGHT = change difficulty | MIDDLE = confirm',
                f'Current AI difficulty: {self.state.ai_modes[self.state.ai_index]}',
            ]
        if stage == 4:
            options = self.get_turn_options(self.current_mode)
            return [
                'Menu Stage 4/5: Choose who goes first.',
                'LEFT/RIGHT = change first turn | MIDDLE = confirm',
                f'Options: {options}',
                f'Current first turn selection: {options[self.state.turn_index]}',
            ]
        return [
            'Menu Stage 5/5: Start the game.',
            'MIDDLE or DOWN = start game',
        ]

    def get_led_message(self) -> str:
        stage = self.state.stage
        if stage == 0:
            return f'P1 {self.current_player1_initial}'
        if stage == 1:
            return f'SYMBOL {self.state.symbols[self.state.symbol_index]}'
        if stage == 2:
            return f'MODE {self.current_mode}'
        if stage == 3:
            return f'AI {self.state.ai_modes[self.state.ai_index]}'
        if stage == 4:
            return f'FIRST {self.get_turn_options(self.current_mode)[self.state.turn_index]}'
        return 'START GAME'
