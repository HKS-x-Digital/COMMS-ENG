# Tic-Tac-Toe BUS Project Refactor Starter

This package is a controlled refactor of your current Raspberry Pi Tic-Tac-Toe project.
It keeps the working database layer and breaks the monolithic app into reusable pieces
for Raspberry Pi, Flask, and cloud-sync work.

## Run the Flask dashboard
```bash
pip install -r requirements.txt
python app.py
```

## Run the Raspberry Pi client
```bash
python -m pi.client
```

## Environment variables
- `TICTACTOE_DB_HOST`
- `TICTACTOE_DB_PORT`
- `TICTACTOE_DB_USER`
- `TICTACTOE_DB_PASSWORD`
- `TICTACTOE_DB_NAME`
- `TICTACTOE_SECRET_KEY`
- `TICTACTOE_DEBUG`

## Notes
- `db.py` is kept intact from your current project.
- `cloud_sync.py` starts with end-of-game batch sync, which is the safest path for the rubric.
- `legacy/Project7_original.py` is included so you can compare the old and new structure.


## Web dashboard

Run `python app.py` to start the Flask dashboard.

New page added:
- `/completed-games` shows the same export row shape that is written to Google Sheets after each completed game.


## Raspberry Pi setup checklist

See `PI_SETUP_CHECKLIST.md` and `.env.pi.example` for the exact Pi setup and run order.
