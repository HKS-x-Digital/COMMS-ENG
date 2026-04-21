# Raspberry Pi End-to-End Setup Checklist

This checklist is for running the refactored Tic-Tac-Toe project on a Raspberry Pi
with MariaDB, Flask, and optional Google Sheets cloud sync.

## 1) Copy project to the Pi
```bash
cd ~
unzip tictactoe_refactor_starter_v3.zip -d ~/tictactoe_bus
cd ~/tictactoe_bus/tictactoe_refactor_starter
```

If you already have the folder copied another way:
```bash
cd ~/tictactoe_refactor_starter
```

## 2) Install system packages
```bash
sudo apt update
sudo apt install -y python3-pip python3-venv mariadb-server libmariadb-dev build-essential
```

If you are using the real Sense HAT hardware:
```bash
sudo apt install -y sense-hat
```

## 3) Create and activate a virtual environment
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4) Start and secure MariaDB
```bash
sudo systemctl enable mariadb
sudo systemctl start mariadb
sudo mysql_secure_installation
```

## 5) Create the database and app user
Open MariaDB:
```bash
sudo mysql
```

Run:
```sql
CREATE DATABASE IF NOT EXISTS tictactoe_bus_project;
CREATE USER IF NOT EXISTS 'tictactoe_app'@'localhost' IDENTIFIED BY 'StrongPassword123!';
GRANT ALL PRIVILEGES ON tictactoe_bus_project.* TO 'tictactoe_app'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

## 6) Load your project schema/data
Use your own SQL schema files from the BUS database part. For example:
```bash
mysql -u tictactoe_app -p tictactoe_bus_project < schema.sql
mysql -u tictactoe_app -p tictactoe_bus_project < seed_data.sql
```

## 7) Create the environment file
Create `.env.pi`:
```bash
cat > .env.pi <<'ENVEOF'
export TICTACTOE_DB_HOST=localhost
export TICTACTOE_DB_PORT=3306
export TICTACTOE_DB_USER=tictactoe_app
export TICTACTOE_DB_PASSWORD=StrongPassword123!
export TICTACTOE_DB_NAME=tictactoe_bus_project
export TICTACTOE_SECRET_KEY=change-this-before-demo
export TICTACTOE_DEBUG=1
export TICTACTOE_ENABLE_DB=1
export TICTACTOE_ENABLE_CLOUD_SYNC=0
export TICTACTOE_HOST=0.0.0.0
export TICTACTOE_PORT=5000
# Fill these only after Google Sheets setup:
# export TICTACTOE_SHEETS_NAME=TicTacToe BUS Project
# export TICTACTOE_SHEETS_WORKSHEET=scores
# export TICTACTOE_GOOGLE_CREDENTIALS=/home/pi/tictactoe_refactor_starter/service_account.json
ENVEOF
```

Load it:
```bash
source .env.pi
```

## 8) Smoke-test the DB connection
```bash
python - <<'PY'
from config import load_db_config
from db import TicTacToeDB

db = TicTacToeDB(load_db_config())
print('DB OK:', db.test_connection())
PY
```

## 9) Run the Flask dashboard
```bash
source .venv/bin/activate
source .env.pi
python app.py
```

Open in a browser on the same network:
```text
http://<PI_IP_ADDRESS>:5000/
```

## 10) Run the Raspberry Pi client
In a second terminal:
```bash
cd ~/tictactoe_refactor_starter
source .venv/bin/activate
source .env.pi
python -m pi.client
```

## 11) Google Sheets cloud sync setup
1. Create a Google Sheet.
2. Create a Google Cloud project.
3. Enable the Google Sheets API.
4. Create a service account key in JSON format.
5. Download the JSON key onto the Pi.
6. Share the Google Sheet with the service account email.

Place the key at:
```bash
mv ~/Downloads/service_account.json ~/tictactoe_refactor_starter/service_account.json
chmod 600 ~/tictactoe_refactor_starter/service_account.json
```

Enable sync:
```bash
sed -i 's/export TICTACTOE_ENABLE_CLOUD_SYNC=0/export TICTACTOE_ENABLE_CLOUD_SYNC=1/' .env.pi
printf '\nexport TICTACTOE_SHEETS_NAME="TicTacToe BUS Project"\n' >> .env.pi
printf 'export TICTACTOE_SHEETS_WORKSHEET="scores"\n' >> .env.pi
printf 'export TICTACTOE_GOOGLE_CREDENTIALS="%s/service_account.json"\n' "$PWD" >> .env.pi
source .env.pi
```

## 12) Test the end-to-end flow
1. Start Flask.
2. Start the Pi client.
3. Play and finish one full game.
4. Confirm the game appears:
   - in MariaDB
   - on `/completed-games`
   - in the Google Sheet

Helpful DB checks:
```bash
mysql -u tictactoe_app -p -e "USE tictactoe_bus_project; SELECT game_id,status_code,result_code,started_at,ended_at FROM game ORDER BY game_id DESC LIMIT 5;"
mysql -u tictactoe_app -p -e "USE tictactoe_bus_project; SELECT game_id,move_number,row_position,col_position FROM move_history ORDER BY move_id DESC LIMIT 10;"
```

## 13) Optional manual sync for a completed game
```bash
source .venv/bin/activate
source .env.pi
python scripts/sync_scores.py <game_id>
```

## 14) Capture Wireshark evidence
Run Wireshark on the Pi or another machine observing the Pi traffic, then capture while syncing to Google Sheets.
Suggested display filters:
```text
http or dns or tcp
```
If the traffic is encrypted, DNS plus connection timing still helps support your analysis.

## 15) Demo order
1. Show the Flask home page.
2. Start the Pi game.
3. Play one complete match.
4. Show the completed game in MariaDB.
5. Show the same game on `/completed-games`.
6. Show the same row in Google Sheets.
7. Show Wireshark capture / measurements.
