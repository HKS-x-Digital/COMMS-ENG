from __future__ import annotations

from flask import Flask

from config import AppConfig, load_db_config, load_google_sheets_config
from db import TicTacToeDB
from cloud_sync import GoogleSheetsSync
from web.routes import web_bp
from web_play_routes import web_play_bp


def create_app() -> Flask:
    config = AppConfig()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = config.secret_key

    db_client = TicTacToeDB(load_db_config())
    app.config["DB_CLIENT"] = db_client

    cloud_sync = None
    sheets_cfg = load_google_sheets_config()
    if config.enable_cloud_sync and sheets_cfg is not None:
        cloud_sync = GoogleSheetsSync(db_client=db_client, config=sheets_cfg)

    app.config["CLOUD_SYNC"] = cloud_sync

    app.register_blueprint(web_bp)
    app.register_blueprint(web_play_bp)

    return app


app = create_app()


if __name__ == "__main__":
    cfg = AppConfig()
    app.run(host=cfg.host, port=cfg.port, debug=cfg.debug)