# Refactor Map

This starter reorganizes your existing project instead of rewriting it from zero.

## Kept directly
- `db.py` is copied as-is because it already contains the main persistence layer.
- Original project files are preserved in `legacy/` for comparison.

## Moved from `Project7.py`
- `check_winner`, `check_draw`, `get_empty_cells`, and cursor movement -> `game/engine.py`
- `weak_ai_move`, `smart_ai_move`, and `minimax` -> `game/ai.py`
- `start_game`, move persistence flow, game finalization flow -> `game/service.py`
- Sense HAT import/fallback -> `pi/sense_adapter.py`
- LED rendering and colors -> `pi/renderer.py`
- Menu state and option rotation -> `pi/menu.py`
- Main Pi runtime shell -> `pi/client.py`

## Added for the networking/web objective
- `app.py` -> Flask dashboard entry point
- `web/routes.py` -> read-only leaderboard/history/game detail pages
- `cloud_sync.py` -> batch Google Sheets sync for completed games
- `config.py` -> pulls credentials/settings out of the main code

## Recommended implementation order
1. Verify the Flask dashboard works with your MariaDB data.
2. Hook `GoogleSheetsSync.sync_completed_game()` after successful `finish_game()`.
3. Move more of the menu/auth flow into dedicated Pi modules.
4. Only after that, consider browser-based play or live per-move sync.
