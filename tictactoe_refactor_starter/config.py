from __future__ import annotations

import os
from dataclasses import dataclass

from db import DBConfig


@dataclass(frozen=True)
class AppConfig:
    """Application-level configuration loaded from environment variables."""

    secret_key: str = os.getenv('TICTACTOE_SECRET_KEY', 'dev-secret-change-me')
    debug: bool = os.getenv('TICTACTOE_DEBUG', '0') == '1'
    host: str = os.getenv('TICTACTOE_HOST', '0.0.0.0')
    port: int = int(os.getenv('TICTACTOE_PORT', '5000'))
    enable_db: bool = os.getenv('TICTACTOE_ENABLE_DB', '1') == '1'
    enable_cloud_sync: bool = os.getenv('TICTACTOE_ENABLE_CLOUD_SYNC', '0') == '1'
    cloud_spreadsheet_name: str = os.getenv('TICTACTOE_SHEETS_NAME', '')
    cloud_worksheet_name: str = os.getenv('TICTACTOE_SHEETS_WORKSHEET', 'scores')
    cloud_credentials_path: str = os.getenv('TICTACTOE_GOOGLE_CREDENTIALS', 'service_account.json')


def load_db_config() -> DBConfig:
    """Build the DB config without hardcoding credentials in application code."""
    return DBConfig(
        host=os.getenv('TICTACTOE_DB_HOST', 'localhost'),
        port=int(os.getenv('TICTACTOE_DB_PORT', '3306')),
        user=os.getenv('TICTACTOE_DB_USER', 'tictactoe_app'),
        password=os.getenv('TICTACTOE_DB_PASSWORD', 'StrongPassword123!'),
        database=os.getenv('TICTACTOE_DB_NAME', 'tictactoe_bus_project'),
    )


def load_google_sheets_config():
    """Return a Google Sheets sync config only when the required values are present."""
    if not os.getenv('TICTACTOE_SHEETS_NAME'):
        return None

    from cloud_sync import GoogleSheetsConfig

    return GoogleSheetsConfig(
        spreadsheet_name=os.getenv('TICTACTOE_SHEETS_NAME', ''),
        worksheet_name=os.getenv('TICTACTOE_SHEETS_WORKSHEET', 'scores'),
        credentials_path=os.getenv('TICTACTOE_GOOGLE_CREDENTIALS', 'service_account.json'),
    )
