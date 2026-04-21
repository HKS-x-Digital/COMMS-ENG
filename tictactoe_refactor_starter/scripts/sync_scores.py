from __future__ import annotations

from config import load_db_config
from cloud_sync import GoogleSheetsConfig, GoogleSheetsSync
from db import TicTacToeDB


def main(game_id: int) -> None:
    db_client = TicTacToeDB(load_db_config())
    sync = GoogleSheetsSync(
        db_client,
        GoogleSheetsConfig(
            spreadsheet_name='TicTacToe BUS Project',
            worksheet_name='scores',
            credentials_path='service_account.json',
        ),
    )
    sync.sync_completed_game(game_id)


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python scripts/sync_scores.py <game_id>')
    main(int(sys.argv[1]))
