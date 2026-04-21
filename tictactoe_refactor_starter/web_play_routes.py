from __future__ import annotations

import uuid
from typing import Any

from flask import Blueprint, current_app, jsonify, render_template_string, request, session

from config import AppConfig
from game.models import GameConfig
from game.service import ServiceDependencies, TicTacToeService

web_play_bp = Blueprint("web_play", __name__)

# Demo-grade in-memory session store.
# Good enough for a course project demo.
WEB_GAMES: dict[str, Any] = {}


def get_service() -> TicTacToeService:
    db_client = current_app.config.get("DB_CLIENT")
    cloud_sync = current_app.config.get("CLOUD_SYNC")
    app_cfg = AppConfig()

    return TicTacToeService(
        ServiceDependencies(
            db=db_client,
            cloud_sync=cloud_sync,
            enable_db=app_cfg.enable_db,
            enable_cloud_sync=cloud_sync is not None,
        )
    )


def serialize_state(state) -> dict[str, Any]:
    return {
        "board": state.board,
        "turn": state.turn,
        "game_over": state.game_over,
        "winner": state.winner,
        "result_code": state.result_code,
        "move_number": state.move_number,
        "player1_name": state.config.player1_name,
        "player2_name": state.config.player2_name,
        "player1_symbol": state.config.player1_symbol,
        "player2_symbol": state.config.player2_symbol,
        "ai_symbol": state.config.ai_symbol,
        "game_mode": state.config.game_mode,
        "ai_mode": state.config.ai_mode,
        "first_turn": state.config.first_turn,
    }

@web_play_bp.route("/cloud-scores")
def cloud_scores():
    sync = current_app.config.get("CLOUD_SYNC")
    if sync is None:
        return "<h2>Cloud sync is not enabled.</h2>", 200

    rows = sync.fetch_cloud_rows()

    html = """
    <!doctype html>
    <html>
    <head>
      <title>Cloud Scores</title>
      <style>
        body { font-family: Arial, sans-serif; margin: 24px; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border: 1px solid #bbb; padding: 8px; text-align: left; }
        th { background: #f3f3f3; }
      </style>
    </head>
    <body>
      <h1>Cloud Scores (Google Sheets)</h1>
      {% if rows %}
      <table>
        <tr>
          {% for key in rows[0].keys() %}
            <th>{{ key }}</th>
          {% endfor %}
        </tr>
        {% for row in rows %}
        <tr>
          {% for value in row.values() %}
            <td>{{ value }}</td>
          {% endfor %}
        </tr>
        {% endfor %}
      </table>
      {% else %}
      <p>No cloud rows found yet.</p>
      {% endif %}
      <p><a href="/play">Play on the Web</a></p>
    </body>
    </html>
    """
    return render_template_string(html, rows=rows)

@web_play_bp.route("/play")
def play_page():
    html = """
    <!doctype html>
    <html>
    <head>
      <title>Web Tic-Tac-Toe</title>
      <style>
        body { font-family: Arial, sans-serif; margin: 24px; }
        h1, h2 { margin-bottom: 8px; }
        .layout { display: grid; grid-template-columns: 360px 320px; gap: 28px; align-items: start; }
        .panel { border: 1px solid #ccc; border-radius: 8px; padding: 16px; }
        .row { margin-bottom: 12px; }
        label { display: block; margin-bottom: 4px; font-weight: bold; }
        input, select, button { padding: 8px; font-size: 14px; }
        .board { display: grid; grid-template-columns: repeat(3, 90px); gap: 8px; margin-top: 12px; }
        button.cell { width: 90px; height: 90px; font-size: 30px; cursor: pointer; }
        .status { margin: 12px 0; font-weight: bold; min-height: 24px; }
        .meta { font-size: 14px; color: #333; margin-top: 8px; }
      </style>
    </head>
    <body>
      <h1>Web Tic-Tac-Toe</h1>
      <p>This version adds most of the Pi game setup flow to the browser. HUMAN mode is hot-seat in one browser, and AI mode supports weak or smart difficulty.</p>

      <div class="layout">
        <div class="panel">
          <h2>Game Setup</h2>

          <div class="row">
            <label for="player1_name">Player 1 Name</label>
            <input id="player1_name" value="WebPlayer" />
          </div>

          <div class="row">
            <label for="player2_name">Player 2 Name (used in HUMAN mode)</label>
            <input id="player2_name" value="Player2" />
          </div>

          <div class="row">
            <label for="player1_symbol">Player 1 Symbol</label>
            <select id="player1_symbol">
              <option value="X" selected>X</option>
              <option value="O">O</option>
            </select>
          </div>

          <div class="row">
            <label for="game_mode">Game Mode</label>
            <select id="game_mode" onchange="syncModeFields()">
              <option value="AI" selected>AI</option>
              <option value="HUMAN">HUMAN</option>
            </select>
          </div>

          <div class="row">
            <label for="ai_mode">AI Difficulty</label>
            <select id="ai_mode">
              <option value="weak" selected>WEAK</option>
              <option value="smart">SMART</option>
            </select>
          </div>

          <div class="row">
            <label for="first_turn">First Turn</label>
            <select id="first_turn"></select>
          </div>

          <div class="row">
            <button onclick="startGame()">Start New Web Game</button>
            <button onclick="resetGame()">Reset Current Game</button>
          </div>

          <div class="meta">
            <div><strong>Notes:</strong></div>
            <div>- AI mode supports Player 1 vs AI.</div>
            <div>- HUMAN mode is hot-seat in one browser.</div>
            <div>- Completed games still save to the DB and can sync to Google Sheets if enabled.</div>
          </div>
        </div>

        <div class="panel">
          <h2>Game Board</h2>
          <div class="status" id="status">Choose your settings and start a game.</div>
          <div class="meta" id="turnInfo"></div>
          <div class="board" id="board"></div>
        </div>
      </div>
      
      <script>
        function syncModeFields() {
          const mode = document.getElementById('game_mode').value;
          const aiMode = document.getElementById('ai_mode');
          const firstTurn = document.getElementById('first_turn');

          aiMode.disabled = mode !== 'AI';
          firstTurn.innerHTML = '';

          const options = mode === 'AI'
            ? [['player1', 'PLAYER1'], ['ai', 'AI']]
            : [['player1', 'PLAYER1'], ['player2', 'PLAYER2']];

          options.forEach(([value, label]) => {
            const opt = document.createElement('option');
            opt.value = value;
            opt.textContent = label;
            firstTurn.appendChild(opt);
          });
        }

        async function startGame() {
          const payload = {
            player1_name: document.getElementById('player1_name').value || 'WebPlayer',
            player2_name: document.getElementById('player2_name').value || 'Player2',
            player1_symbol: document.getElementById('player1_symbol').value,
            game_mode: document.getElementById('game_mode').value,
            ai_mode: document.getElementById('ai_mode').value,
            first_turn: document.getElementById('first_turn').value,
          };

          const res = await fetch('/api/web-game/new', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });

          const data = await res.json();
          render(data.state, data.message);
        }

        async function makeMove(row, col) {
          const res = await fetch('/api/web-game/move', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ row, col }),
          });

          const data = await res.json();
          render(data.state, data.message);
        }

        async function resetGame() {
          const res = await fetch('/api/web-game/reset', { method: 'POST' });
          const data = await res.json();
          document.getElementById('status').innerText = data.message;
          document.getElementById('turnInfo').innerText = '';
          document.getElementById('board').innerHTML = '';
        }

        function render(state, message) {
          document.getElementById('status').innerText = message || '';

          const turnLabels = {
            player1: `${state.player1_name} (${state.player1_symbol})`,
            player2: `${state.player2_name} (${state.player2_symbol})`,
            ai: `AI (${state.ai_symbol})`,
          };

          let info = `Mode: ${state.game_mode}`;
          if (state.game_mode === 'AI') info += ` | AI: ${state.ai_mode.toUpperCase()}`;
          info += ` | Turn: ${turnLabels[state.turn] || state.turn}`;
          if (state.game_over) {
            if (state.winner === 'player1') info += ` | Winner: ${state.player1_name}`;
            else if (state.winner === 'player2') info += ` | Winner: ${state.player2_name}`;
            else if (state.winner === 'ai') info += ` | Winner: AI`;
            else info += ` | Result: DRAW`;
          }
          document.getElementById('turnInfo').innerText = info;

          const board = document.getElementById('board');
          board.innerHTML = '';

          state.board.forEach((row, r) => {
            row.forEach((cell, c) => {
              const btn = document.createElement('button');
              btn.className = 'cell';
              btn.innerText = cell === ' ' ? '' : cell;
              btn.disabled = state.game_over || cell !== ' ';
              btn.onclick = () => makeMove(r, c);
              board.appendChild(btn);
            });
          });
        }

        syncModeFields();
      </script>
    </body>
    </html>
    """
    return render_template_string(html)

@web_play_bp.route("/api/web-game/new", methods=["POST"])
def new_web_game():
    payload = request.get_json(force=True)

    player1_name = str(payload.get("player1_name", "WebPlayer")).strip() or "WebPlayer"
    player2_name = str(payload.get("player2_name", "Player2")).strip() or "Player2"
    player1_symbol = str(payload.get("player1_symbol", "X")).upper()
    game_mode = str(payload.get("game_mode", "AI")).upper()
    ai_mode = str(payload.get("ai_mode", "weak")).lower()
    first_turn = str(payload.get("first_turn", "player1")).lower()

    if player1_symbol not in {"X", "O"}:
        player1_symbol = "X"

    opponent_symbol = "O" if player1_symbol == "X" else "X"

    if game_mode not in {"AI", "HUMAN"}:
        game_mode = "AI"

    if ai_mode not in {"weak", "smart"}:
        ai_mode = "weak"

    valid_first_turns = {"AI": {"player1", "ai"}, "HUMAN": {"player1", "player2"}}
    if first_turn not in valid_first_turns[game_mode]:
        first_turn = "player1"

    config = GameConfig(
        player1_name=player1_name,
        player2_name=("AI" if game_mode == "AI" else player2_name),
        player1_id=1,                      # demo account for speed
        player2_id=(None if game_mode == "AI" else 2),
        player1_symbol=player1_symbol,
        player2_symbol=opponent_symbol,
        ai_symbol=opponent_symbol,
        game_mode=game_mode,
        ai_mode=ai_mode,
        first_turn=first_turn,
    )

    game_id = str(uuid.uuid4())
    session["web_game_id"] = game_id

    service = get_service()
    state = service.start_game(config)

    # If AI goes first, perform the AI move immediately.
    if state.turn == "ai" and not state.game_over:
        service.apply_ai_turn(state)

    WEB_GAMES[game_id] = state

    return jsonify({
        "message": "New web game started.",
        "state": serialize_state(state),
    })


@web_play_bp.route("/api/web-game/move", methods=["POST"])
def web_game_move():
    game_id = session.get("web_game_id")
    if not game_id or game_id not in WEB_GAMES:
        return jsonify({"message": "No active web game. Start a new one first."}), 400

    payload = request.get_json(force=True)
    row = int(payload["row"])
    col = int(payload["col"])

    state = WEB_GAMES[game_id]
    service = get_service()

    outcome = service.apply_human_move(state, row, col)
    message = outcome.message

    # Only auto-run AI if the game is in AI mode and AI now owns the turn.
    if outcome.accepted and not state.game_over and state.config.game_mode == "AI" and state.turn == "ai":
        ai_outcome = service.apply_ai_turn(state)
        message = message + " " + ai_outcome.message

    return jsonify({
        "message": message,
        "state": serialize_state(state),
    })


@web_play_bp.route("/api/web-game/reset", methods=["POST"])
def web_game_reset():
    game_id = session.pop("web_game_id", None)
    if game_id and game_id in WEB_GAMES:
        del WEB_GAMES[game_id]

    return jsonify({"message": "Web game reset. Start a new one whenever you are ready."})
