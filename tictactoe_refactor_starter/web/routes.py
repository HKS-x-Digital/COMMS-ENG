from __future__ import annotations

from flask import Blueprint, abort, current_app, render_template, request

from cloud_sync import build_completed_game_record
from db import NotFoundError, TicTacToeDBError

web_bp = Blueprint('web', __name__)


def _coerce_limit(raw_value: str | None, default: int = 10, max_limit: int = 50) -> int:
    try:
        value = int(raw_value or default)
    except (TypeError, ValueError):
        value = default
    return max(1, min(value, max_limit))


def _load_recent_completed_game_exports(db_client, limit: int) -> list[dict]:
    rows = db_client.fetch_recent_completed_game_ids(limit=limit)
    exports: list[dict] = []
    for row in rows:
        game_id = int(row['game_id'])
        summary = db_client.fetch_game_summary(game_id=game_id)
        moves = db_client.fetch_game_moves(game_id=game_id)
        participants = db_client.fetch_game_participants(game_id=game_id)
        exports.append(build_completed_game_record(summary=summary, moves=moves, participants=participants))
    return exports


@web_bp.get('/')
def index():
    db_client = current_app.config['DB_CLIENT']
    leaderboard_limit = _coerce_limit(request.args.get('leaderboard_limit'), default=10)
    completed_limit = _coerce_limit(request.args.get('completed_limit'), default=5)
    leaderboard = db_client.fetch_leaderboard(limit=leaderboard_limit)
    completed_games = _load_recent_completed_game_exports(db_client, limit=completed_limit)
    return render_template('index.html', leaderboard=leaderboard, completed_games=completed_games)


@web_bp.get('/leaderboard')
def leaderboard():
    db_client = current_app.config['DB_CLIENT']
    limit = _coerce_limit(request.args.get('limit'), default=10)
    rows = db_client.fetch_leaderboard(limit=limit)
    return render_template('leaderboard.html', leaderboard=rows)


@web_bp.get('/completed-games')
def completed_games():
    db_client = current_app.config['DB_CLIENT']
    limit = _coerce_limit(request.args.get('limit'), default=20)
    rows = _load_recent_completed_game_exports(db_client, limit=limit)
    return render_template('completed_games.html', completed_games=rows, limit=limit)


@web_bp.get('/history/<int:player_id>')
def history(player_id: int):
    db_client = current_app.config['DB_CLIENT']
    rows = db_client.fetch_player_history(player_id=player_id, limit=20)
    return render_template('history.html', history=rows, player_id=player_id)


@web_bp.get('/game/<int:game_id>')
def game_detail(game_id: int):
    db_client = current_app.config['DB_CLIENT']
    try:
        summary = db_client.fetch_game_summary(game_id=game_id)
        moves = db_client.fetch_game_moves(game_id=game_id)
        participants = db_client.fetch_game_participants(game_id=game_id)
    except NotFoundError:
        abort(404)
    except TicTacToeDBError as exc:
        abort(500, description=str(exc))

    export_row = build_completed_game_record(summary=summary, moves=moves, participants=participants)
    return render_template('game.html', summary=summary, moves=moves, participants=participants, export_row=export_row)
