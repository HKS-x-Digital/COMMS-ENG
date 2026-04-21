from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from db import TicTacToeDB


@dataclass
class GoogleSheetsConfig:
    spreadsheet_name: str
    worksheet_name: str = 'scores'
    credentials_path: str = 'service_account.json'


def _display_name_for_participant(participant: dict[str, Any]) -> str:
    if participant.get('display_name'):
        return str(participant['display_name'])
    return str(participant.get('participant_type', 'UNKNOWN'))


def build_completed_game_record(
    summary: dict[str, Any],
    moves: list[dict[str, Any]],
    participants: list[dict[str, Any]],
) -> dict[str, Any]:
    participant_by_slot = {int(row['participant_slot']): row for row in participants}
    slot1 = participant_by_slot.get(1, {})
    slot2 = participant_by_slot.get(2, {})
    winner_slot = summary.get('winner_slot')
    winner = participant_by_slot.get(int(winner_slot), {}) if winner_slot is not None else {}

    return {
        'game_id': summary['game_id'],
        'started_at': summary['started_at'],
        'ended_at': summary['ended_at'],
        'duration_seconds': summary['duration_seconds'],
        'game_mode': summary['game_mode'],
        'difficulty_level': summary['difficulty_level'],
        'result_code': summary['result_code'],
        'winner_slot': winner_slot,
        'winner_name': _display_name_for_participant(winner) if winner else 'Draw',
        'player1_name': _display_name_for_participant(slot1) if slot1 else 'Player 1',
        'player1_symbol': slot1.get('assigned_symbol', '-'),
        'player2_name': _display_name_for_participant(slot2) if slot2 else 'Player 2',
        'player2_symbol': slot2.get('assigned_symbol', '-'),
        'move_count': len(moves),
    }


class GoogleSheetsSync:
    """Cloud sync adapter for the project brief's scoreboard requirement."""

    def __init__(self, db_client: TicTacToeDB, config: GoogleSheetsConfig):
        self.db = db_client
        self.config = config

    def export_completed_game_record(self, game_id: int) -> dict[str, Any]:
        summary = self.db.fetch_game_summary(game_id)
        moves = self.db.fetch_game_moves(game_id)
        participants = self.db.fetch_game_participants(game_id)
        return build_completed_game_record(summary=summary, moves=moves, participants=participants)

    def sync_completed_game(self, game_id: int) -> None:
        try:
            import gspread
            from google.oauth2.service_account import Credentials
        except ImportError as exc:
            raise RuntimeError('Install gspread and google-auth to enable Google Sheets sync.') from exc

        row = self.export_completed_game_record(game_id)

        scopes = [
            'https://www.googleapis.com/auth/spreadsheets',
            'https://www.googleapis.com/auth/drive',
        ]

        credentials = Credentials.from_service_account_file(
            self.config.credentials_path,
            scopes=scopes,
        )

        client = gspread.authorize(credentials)
        spreadsheet = client.open(self.config.spreadsheet_name)
        worksheet = self._get_or_create_worksheet(spreadsheet)
        self._ensure_header(worksheet, list(row.keys()))
        result = worksheet.append_row([str(value) for value in row.values()])
        return result

    def _get_or_create_worksheet(self, spreadsheet):
        try:
            return spreadsheet.worksheet(self.config.worksheet_name)
        except Exception:
            return spreadsheet.add_worksheet(title=self.config.worksheet_name, rows=1000, cols=20)

    def _ensure_header(self, worksheet, headers: list[str]) -> None:
        first_row = worksheet.row_values(1)
        if first_row != headers:
            worksheet.update('A1', [headers])
            
    def _build_client(self):
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]

        credentials = Credentials.from_service_account_file(
            self.config.credentials_path,
            scopes=scopes,
        )
        return gspread.authorize(credentials)

    def fetch_cloud_rows(self) -> list[dict[str, Any]]:
        client = self._build_client()
        spreadsheet = client.open(self.config.spreadsheet_name)
        worksheet = self._get_or_create_worksheet(spreadsheet)
        return worksheet.get_all_records()

    def sync_completed_game(self, game_id: int) -> None:
        row = self.export_completed_game_record(game_id)

        client = self._build_client()
        spreadsheet = client.open(self.config.spreadsheet_name)
        worksheet = self._get_or_create_worksheet(spreadsheet)
        self._ensure_header(worksheet, list(row.keys()))
        worksheet.append_row([str(value) for value in row.values()])