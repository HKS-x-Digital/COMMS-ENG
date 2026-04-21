from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

import bcrypt
import mysql.connector
from mysql.connector import Error, IntegrityError


# =========================================================
# CUSTOM EXCEPTIONS
# =========================================================
class TicTacToeDBError(Exception):
    """Base exception for database-related errors."""


class ValidationError(TicTacToeDBError):
    """Raised when input data is invalid or violates business rules."""


class AuthenticationError(TicTacToeDBError):
    """Raised when login credentials are invalid."""

class AccountLockedError(AuthenticationError):
    """Raised when an account is temporarily locked."""


class NotFoundError(TicTacToeDBError):
    """Raised when a required database record does not exist."""


# =========================================================
# DATA CLASSES
# =========================================================
@dataclass(frozen=True)
class DBConfig:
    """Default database connection settings.

    These defaults use the restricted application account created in
    security_setup.sql. Specific runtime files may still override the
    password or other connection details if needed.
    """
    host: str = "localhost"
    port: int = 3306
    user: str = "tictactoe_app"
    password: str = "StrongPassword123!"
    database: str = "tictactoe_bus_project"


@dataclass(frozen=True)
class ParticipantContext:
    game_participant_id: int
    participant_slot: int
    participant_type: str
    player_id: Optional[int]
    assigned_symbol: str
    is_starting_player: bool


@dataclass(frozen=True)
class GameSessionContext:
    game_id: int
    settings_id: int
    game_mode: str
    difficulty_level: Optional[str]
    first_turn_type: str
    participants: dict[str, ParticipantContext]


# =========================================================
# MAIN DATABASE LAYER
# =========================================================
class TicTacToeDB:
    """
    Database integration layer for the Tic-Tac-Toe BUS project.

    Design goals:
    - keep SQL in one place
    - use parameterized queries everywhere
    - centralize transaction handling
    - return clean Python structures to the game layer
    - support authentication, game creation, move logging, game finalization,
      and report retrieval
    """

    def __init__(self, config: DBConfig):
        self.config = config

    # -----------------------------------------------------
    # CONNECTION / LOW-LEVEL HELPERS
    # -----------------------------------------------------
    def _get_connection(self):
        """Create and return a new MySQL connection."""
        try:
            return mysql.connector.connect(
                host=self.config.host,
                port=self.config.port,
                user=self.config.user,
                password=self.config.password,
                database=self.config.database,
                autocommit=False,
            )
        except Error as exc:
            raise TicTacToeDBError(f"Failed to connect to MySQL: {exc}") from exc

    @staticmethod
    def _normalize_game_mode(game_mode: str) -> str:
        value = game_mode.strip().upper()
        if value not in {"AI", "HUMAN"}:
            raise ValidationError("game_mode must be 'AI' or 'HUMAN'.")
        return value

    @staticmethod
    def _normalize_difficulty(difficulty_level: Optional[str]) -> Optional[str]:
        if difficulty_level is None:
            return None
        value = difficulty_level.strip().upper()
        if value not in {"WEAK", "SMART"}:
            raise ValidationError("difficulty_level must be 'WEAK', 'SMART', or None.")
        return value

    @staticmethod
    def _normalize_first_turn(first_turn_type: str) -> str:
        value = first_turn_type.strip().upper()
        if value not in {"PLAYER1", "PLAYER2", "AI"}:
            raise ValidationError("first_turn_type must be 'PLAYER1', 'PLAYER2', or 'AI'.")
        return value

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        value = symbol.strip().upper()
        if value not in {"X", "O"}:
            raise ValidationError("Symbols must be 'X' or 'O'.")
        return value

    @staticmethod
    def _normalize_result_code(result_code: str) -> str:
        value = result_code.strip().upper()
        allowed = {"PLAYER1_WIN", "PLAYER2_WIN", "AI_WIN", "DRAW"}
        if value not in allowed:
            raise ValidationError(
                "result_code must be one of: PLAYER1_WIN, PLAYER2_WIN, AI_WIN, DRAW."
            )
        return value

    @staticmethod
    def _validate_email(email: str) -> str:
        email = email.strip().lower()
        if not email or "@" not in email:
            raise ValidationError("A valid email address is required.")
        return email

    @staticmethod
    def _validate_display_name(display_name: str) -> str:
        display_name = display_name.strip()
        if not display_name:
            raise ValidationError("display_name cannot be empty.")
        if len(display_name) > 100:
            raise ValidationError("display_name must be 100 characters or fewer.")
        return display_name

    @staticmethod
    def _validate_password(password: str) -> str:
        if not password or len(password) < 6:
            raise ValidationError("Password must be at least 6 characters long.")
        return password

    @staticmethod
    def _hash_password(password: str) -> str:
        """
        Hash a plaintext password with bcrypt.

        The project guide recommends bcrypt and explicitly says not to store
        plain-text passwords.
        """
        hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
        return hashed.decode("utf-8")

    @staticmethod
    def _verify_password(password: str, password_hash: str) -> bool:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))

    @staticmethod
    def _dict_cursor(connection):
        return connection.cursor(dictionary=True)

    @staticmethod
    def _close_quietly(resource):
        try:
            if resource is not None:
                resource.close()
        except Exception:
            pass

    def test_connection(self) -> bool:
        """Simple health check to confirm the database is reachable."""
        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("select 1")
            cur.fetchone()
            return True
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    # -----------------------------------------------------
    # INTERNAL LOOKUP HELPERS
    # -----------------------------------------------------
    def _get_role_id(self, cursor, role_name: str) -> int:
        cursor.execute(
            """
            select role_id
            from app_role
            where role_name = %s
            """,
            (role_name,),
        )
        row = cursor.fetchone()
        if row is None:
            raise NotFoundError(f"Role '{role_name}' was not found.")
        return int(row["role_id"])

    def _require_active_player(self, cursor, player_id: int) -> dict[str, Any]:
        cursor.execute(
            """
            select player_id, display_name, email, is_active
            from player
            where player_id = %s
            """,
            (player_id,),
        )
        row = cursor.fetchone()
        if row is None:
            raise NotFoundError(f"Player with ID {player_id} does not exist.")
        if not row["is_active"]:
            raise ValidationError(f"Player with ID {player_id} is inactive.")
        return row

    def _insert_login_audit(
        self,
        cursor,
        player_id: int,
        event_type: str,
        ip_address: Optional[str] = None,
        note: Optional[str] = None,
    ) -> None:
        cursor.execute(
            """
            insert into login_audit (player_id, event_time, event_type, ip_address, note)
            values (%s, now(), %s, %s, %s)
            """,
            (player_id, event_type, ip_address, note),
        )

    def _increment_failed_login_count(self, cursor, player_id: int) -> int:
        """Increase failed_login_count by 1 and return the new value."""
        cursor.execute(
            """
            update player
            set failed_login_count = failed_login_count + 1
            where player_id = %s
            """,
            (player_id,),
        )

        cursor.execute(
            """
            select failed_login_count
            from player
            where player_id = %s
            """,
            (player_id,),
        )
        row = cursor.fetchone()
        if row is None:
            raise NotFoundError(f"Player with ID {player_id} does not exist.")
        return int(row["failed_login_count"])


    def _lock_account_until(self, cursor, player_id: int, until_time: datetime) -> None:
        """Lock an account until a specific datetime."""
        cursor.execute(
            """
            update player
            set locked_until = %s
            where player_id = %s
            """,
            (until_time, player_id),
        )


    def _reset_login_security_state(self, cursor, player_id: int) -> None:
        """Clear failed login counters and update last successful login time."""
        cursor.execute(
            """
            update player
            set failed_login_count = 0,
                locked_until = null,
                last_login_at = now()
            where player_id = %s
            """,
            (player_id,),
        )

    def _get_or_create_game_setting(
        self,
        cursor,
        board_size: int,
        game_mode: str,
        difficulty_level: Optional[str],
        first_turn_type: str,
    ) -> int:
        """
        Reuse an identical settings row if one already exists.
        Otherwise, create a new one.
        """
        cursor.execute(
            """
            select settings_id
            from game_setting
            where board_size = %s
              and game_mode = %s
              and (
                    (difficulty_level is null and %s is null)
                    or difficulty_level = %s
                  )
              and first_turn_type = %s
            limit 1
            """,
            (board_size, game_mode, difficulty_level, difficulty_level, first_turn_type),
        )
        row = cursor.fetchone()
        if row:
            return int(row["settings_id"])

        cursor.execute(
            """
            insert into game_setting
                (board_size, game_mode, difficulty_level, first_turn_type)
            values
                (%s, %s, %s, %s)
            """,
            (board_size, game_mode, difficulty_level, first_turn_type),
        )
        return int(cursor.lastrowid)

    def _get_game_started_at(self, cursor, game_id: int) -> datetime:
        cursor.execute(
            """
            select started_at
            from game
            where game_id = %s
            """,
            (game_id,),
        )
        row = cursor.fetchone()
        if row is None:
            raise NotFoundError(f"Game with ID {game_id} does not exist.")
        return row["started_at"]

    # -----------------------------------------------------
    # AUTH / PLAYER FUNCTIONS
    # -----------------------------------------------------
    def register_player(
        self,
        display_name: str,
        email: str,
        password: str,
        make_admin: bool = False,
    ) -> int:
        """
        Register a new player and assign the standard 'player' role.
        Optionally also assign the 'admin' role for testing/demo purposes.
        """
        display_name = self._validate_display_name(display_name)
        email = self._validate_email(email)
        password = self._validate_password(password)
        password_hash = self._hash_password(password)

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                """
                insert into player (display_name, email, password_hash, is_active)
                values (%s, %s, %s, true)
                """,
                (display_name, email, password_hash),
            )
            player_id = int(cur.lastrowid)

            player_role_id = self._get_role_id(cur, "player")
            cur.execute(
                """
                insert into player_role (player_id, role_id)
                values (%s, %s)
                """,
                (player_id, player_role_id),
            )

            if make_admin:
                admin_role_id = self._get_role_id(cur, "admin")
                cur.execute(
                    """
                    insert into player_role (player_id, role_id)
                    values (%s, %s)
                    """,
                    (player_id, admin_role_id),
                )

            conn.commit()
            return player_id

        except IntegrityError as exc:
            if conn:
                conn.rollback()
            raise ValidationError(
                "Player registration failed. The email may already exist."
            ) from exc
        except Error as exc:
            if conn:
                conn.rollback()
            raise TicTacToeDBError(f"register_player failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def authenticate_player(
        self,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Authenticate a player using email + password.

        Security behavior:
        - unknown email -> AuthenticationError
        - inactive account -> AuthenticationError + audit
        - locked account -> AccountLockedError + audit
        - wrong password -> increment failed count + audit
        - 5 failed attempts -> lock account for 15 minutes + audit
        - successful login -> reset failed count, clear lock, update last_login_at, audit
        """
        email = self._validate_email(email)
        password = self._validate_password(password)

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                """
                select
                    player_id,
                    display_name,
                    email,
                    password_hash,
                    is_active,
                    failed_login_count,
                    locked_until,
                    last_login_at
                from player
                where email = %s
                """,
                (email,),
            )
            row = cur.fetchone()

            if row is None:
                raise AuthenticationError("No account was found for that email address.")

            player_id = int(row["player_id"])
            now_time = datetime.now()

            # Inactive account
            if not row["is_active"]:
                self._insert_login_audit(
                    cur,
                    player_id,
                    "ACCOUNT_DEACTIVATED",
                    ip_address,
                    "Inactive account login attempt",
                )
                conn.commit()
                raise AuthenticationError("This account is inactive.")

            # Locked account
            if row["locked_until"] is not None and row["locked_until"] > now_time:
                self._insert_login_audit(
                    cur,
                    player_id,
                    "LOGIN_FAILURE",
                    ip_address,
                    "Login attempted while account is locked",
                )
                conn.commit()
                raise AccountLockedError(
                    f"Account is locked until {row['locked_until']}."
                )

            # Wrong password
            if not self._verify_password(password, row["password_hash"]):
                new_failed_count = self._increment_failed_login_count(cur, player_id)

                self._insert_login_audit(
                    cur,
                    player_id,
                    "LOGIN_FAILURE",
                    ip_address,
                    f"Incorrect password. Failed count = {new_failed_count}",
                )

                if new_failed_count >= 5:
                    locked_until = now_time + timedelta(minutes=15)
                    self._lock_account_until(cur, player_id, locked_until)

                    self._insert_login_audit(
                        cur,
                        player_id,
                        "ACCOUNT_LOCKED",
                        ip_address,
                        f"Account locked after {new_failed_count} failed login attempts",
                    )

                    conn.commit()
                    raise AccountLockedError(
                        f"Too many failed login attempts. Account locked until {locked_until}."
                    )

                conn.commit()
                raise AuthenticationError("Incorrect password.")

            # Successful login
            self._reset_login_security_state(cur, player_id)

            self._insert_login_audit(
                cur,
                player_id,
                "LOGIN_SUCCESS",
                ip_address,
                "Player authenticated successfully",
            )
            conn.commit()

            return {
                "player_id": player_id,
                "display_name": row["display_name"],
                "email": row["email"],
            }

        except (AuthenticationError, AccountLockedError, ValidationError):
            if conn:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise
        except Error as exc:
            if conn:
                conn.rollback()
            raise TicTacToeDBError(f"authenticate_player failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)
        
        
    # -----------------------------------------------------
    # GAME CREATION
    # -----------------------------------------------------
    def create_game(
        self,
        player1_id: int,
        player1_symbol: str,
        game_mode: str,
        first_turn_type: str,
        difficulty_level: Optional[str] = None,
        player2_id: Optional[int] = None,
        board_size: int = 3,
    ) -> GameSessionContext:
        """
        Create a new game, its settings row, and its two participant rows.

        Rules:
        - AI mode: slot 1 = HUMAN, slot 2 = AI
        - HUMAN mode: slot 1 = HUMAN, slot 2 = HUMAN
        - player1_symbol is chosen by player 1; slot 2 gets the opposite symbol
        """
        if board_size != 3:
            raise ValidationError("This project supports only 3x3 Tic-Tac-Toe.")

        game_mode = self._normalize_game_mode(game_mode)
        first_turn_type = self._normalize_first_turn(first_turn_type)
        difficulty_level = self._normalize_difficulty(difficulty_level)
        player1_symbol = self._normalize_symbol(player1_symbol)
        slot2_symbol = "O" if player1_symbol == "X" else "X"

        if game_mode == "AI":
            if difficulty_level is None:
                raise ValidationError("AI mode requires a difficulty level.")
            if player2_id is not None:
                raise ValidationError("AI mode must not have a second human player_id.")
            if first_turn_type not in {"PLAYER1", "AI"}:
                raise ValidationError("AI mode first_turn_type must be PLAYER1 or AI.")
        else:
            if difficulty_level is not None:
                raise ValidationError("HUMAN mode must not have a difficulty level.")
            if player2_id is None:
                raise ValidationError("HUMAN mode requires player2_id.")
            if player1_id == player2_id:
                raise ValidationError("player1_id and player2_id must be different.")
            if first_turn_type not in {"PLAYER1", "PLAYER2"}:
                raise ValidationError("HUMAN mode first_turn_type must be PLAYER1 or PLAYER2.")

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            self._require_active_player(cur, player1_id)
            if player2_id is not None:
                self._require_active_player(cur, player2_id)

            settings_id = self._get_or_create_game_setting(
                cur,
                board_size=board_size,
                game_mode=game_mode,
                difficulty_level=difficulty_level,
                first_turn_type=first_turn_type,
            )

            cur.execute(
                """
                insert into game
                    (settings_id, started_at, status_code, result_code, winner_slot)
                values
                    (%s, now(), 'IN_PROGRESS', 'UNFINISHED', null)
                """,
                (settings_id,),
            )
            game_id = int(cur.lastrowid)

            participants: dict[str, ParticipantContext] = {}

            # Slot 1: always Player 1
            is_p1_starter = first_turn_type == "PLAYER1"
            cur.execute(
                """
                insert into game_participant
                    (game_id, participant_slot, participant_type, player_id, assigned_symbol, is_starting_player)
                values
                    (%s, 1, 'HUMAN', %s, %s, %s)
                """,
                (game_id, player1_id, player1_symbol, is_p1_starter),
            )
            gp1_id = int(cur.lastrowid)
            participants["player1"] = ParticipantContext(
                game_participant_id=gp1_id,
                participant_slot=1,
                participant_type="HUMAN",
                player_id=player1_id,
                assigned_symbol=player1_symbol,
                is_starting_player=is_p1_starter,
            )

            if game_mode == "AI":
                is_ai_starter = first_turn_type == "AI"
                cur.execute(
                    """
                    insert into game_participant
                        (game_id, participant_slot, participant_type, player_id, assigned_symbol, is_starting_player)
                    values
                        (%s, 2, 'AI', null, %s, %s)
                    """,
                    (game_id, slot2_symbol, is_ai_starter),
                )
                gp2_id = int(cur.lastrowid)
                participants["ai"] = ParticipantContext(
                    game_participant_id=gp2_id,
                    participant_slot=2,
                    participant_type="AI",
                    player_id=None,
                    assigned_symbol=slot2_symbol,
                    is_starting_player=is_ai_starter,
                )
            else:
                is_p2_starter = first_turn_type == "PLAYER2"
                cur.execute(
                    """
                    insert into game_participant
                        (game_id, participant_slot, participant_type, player_id, assigned_symbol, is_starting_player)
                    values
                        (%s, 2, 'HUMAN', %s, %s, %s)
                    """,
                    (game_id, player2_id, slot2_symbol, is_p2_starter),
                )
                gp2_id = int(cur.lastrowid)
                participants["player2"] = ParticipantContext(
                    game_participant_id=gp2_id,
                    participant_slot=2,
                    participant_type="HUMAN",
                    player_id=player2_id,
                    assigned_symbol=slot2_symbol,
                    is_starting_player=is_p2_starter,
                )

            conn.commit()

            return GameSessionContext(
                game_id=game_id,
                settings_id=settings_id,
                game_mode=game_mode,
                difficulty_level=difficulty_level,
                first_turn_type=first_turn_type,
                participants=participants,
            )

        except Error as exc:
            if conn:
                conn.rollback()
            if isinstance(exc, (ValidationError, NotFoundError)):
                raise
            raise TicTacToeDBError(f"create_game failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def refresh_stats_for_game_players(self, game_id: int) -> None:
        """Refresh stored summary stats for all human players in a given game."""
        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                """
                select distinct player_id
                from game_participant
                where game_id = %s
                  and player_id is not null
                """,
                (game_id,),
            )
            rows = cur.fetchall()
            conn.commit()

        except Error as exc:
            if conn:
                conn.rollback()
            raise TicTacToeDBError(f"refresh_stats_for_game_players lookup failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

        for row in rows:
            self.refresh_player_stat_summary(int(row["player_id"]))

    def fetch_stat_summary_for_game_players(self, game_id: int) -> list[dict[str, Any]]:
        """Return stored summary statistics for all human players in a given game."""
        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                """
                select
                    p.player_id,
                    p.display_name,
                    s.total_games,
                    s.wins,
                    s.losses,
                    s.draws,
                    s.win_rate,
                    s.updated_at
                from game_participant gp
                join player p
                  on p.player_id = gp.player_id
                join player_stat_summary s
                  on s.player_id = p.player_id
                where gp.game_id = %s
                  and gp.player_id is not null
                group by
                    p.player_id,
                    p.display_name,
                    s.total_games,
                    s.wins,
                    s.losses,
                    s.draws,
                    s.win_rate,
                    s.updated_at
                order by gp.participant_slot
                """,
                (game_id,),
            )
            return cur.fetchall()

        except Error as exc:
            raise TicTacToeDBError(
                f"fetch_stat_summary_for_game_players failed: {exc}"
            ) from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)
        
    # -----------------------------------------------------
    # MOVE LOGGING
    # -----------------------------------------------------
    def insert_move(
        self,
        session: GameSessionContext,
        actor: str,
        move_number: int,
        row_position: int,
        col_position: int,
        move_timestamp: Optional[datetime] = None,
    ) -> int:
        """
        Record a move for the given actor.

        actor must be one of:
        - 'player1'
        - 'player2'
        - 'ai'
        """
        actor = actor.strip().lower()
        if actor not in session.participants:
            raise ValidationError(f"Actor '{actor}' is not part of this game session.")

        if move_number < 1 or move_number > 9:
            raise ValidationError("move_number must be between 1 and 9.")

        if row_position not in {0, 1, 2}:
            raise ValidationError("row_position must be 0, 1, or 2.")

        if col_position not in {0, 1, 2}:
            raise ValidationError("col_position must be 0, 1, or 2.")

        participant = session.participants[actor]

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            if move_timestamp is None:
                cur.execute(
                    """
                    insert into move_history
                        (game_id, game_participant_id, move_number, row_position, col_position, move_timestamp)
                    values
                        (%s, %s, %s, %s, %s, now())
                    """,
                    (
                        session.game_id,
                        participant.game_participant_id,
                        move_number,
                        row_position,
                        col_position,
                    ),
                )
            else:
                cur.execute(
                    """
                    insert into move_history
                        (game_id, game_participant_id, move_number, row_position, col_position, move_timestamp)
                    values
                        (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        session.game_id,
                        participant.game_participant_id,
                        move_number,
                        row_position,
                        col_position,
                        move_timestamp,
                    ),
                )

            move_id = int(cur.lastrowid)
            conn.commit()
            return move_id

        except IntegrityError as exc:
            if conn:
                conn.rollback()
            raise ValidationError(
                "Move insert failed. The move may be out of sequence, the cell may already be taken, "
                "or the game may no longer be in progress."
            ) from exc
        except Error as exc:
            if conn:
                conn.rollback()
            raise TicTacToeDBError(f"insert_move failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    # -----------------------------------------------------
    # GAME FINALIZATION
    # -----------------------------------------------------
    def finish_game(
        self,
        session: GameSessionContext,
        result_code: str,
        winner_actor: Optional[str] = None,
        ended_at: Optional[datetime] = None,
    ) -> None:
        """
        Mark a game as completed and compute duration.

        result_code:
        - PLAYER1_WIN
        - PLAYER2_WIN
        - AI_WIN
        - DRAW

        winner_actor:
        - 'player1'
        - 'player2'
        - 'ai'
        - None for draw
        """
        result_code = self._normalize_result_code(result_code)

        if session.game_mode == "AI" and result_code not in {"PLAYER1_WIN", "AI_WIN", "DRAW"}:
            raise ValidationError("AI games can end only as PLAYER1_WIN, AI_WIN, or DRAW.")

        if session.game_mode == "HUMAN" and result_code not in {"PLAYER1_WIN", "PLAYER2_WIN", "DRAW"}:
            raise ValidationError("HUMAN games can end only as PLAYER1_WIN, PLAYER2_WIN, or DRAW.")

        if result_code == "DRAW":
            if winner_actor is not None:
                raise ValidationError("winner_actor must be None for a draw.")
        else:
            if winner_actor is None:
                raise ValidationError("winner_actor is required for a non-draw result.")
            winner_actor = winner_actor.strip().lower()
            if winner_actor not in session.participants:
                raise ValidationError(f"winner_actor '{winner_actor}' is not part of this session.")

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            started_at = self._get_game_started_at(cur, session.game_id)
            final_end_time = ended_at or datetime.now()

            if final_end_time < started_at:
                raise ValidationError("ended_at cannot be earlier than started_at.")

            duration_seconds = int((final_end_time - started_at).total_seconds())
            winner_slot = None

            if result_code != "DRAW" and winner_actor is not None:
                winner_slot = session.participants[winner_actor].participant_slot

            cur.execute(
                """
                update game
                set ended_at = %s,
                    duration_seconds = %s,
                    status_code = 'COMPLETED',
                    result_code = %s,
                    winner_slot = %s
                where game_id = %s
                """,
                (
                    final_end_time,
                    duration_seconds,
                    result_code,
                    winner_slot,
                    session.game_id,
                ),
            )

            if cur.rowcount != 1:
                raise NotFoundError(f"Game {session.game_id} could not be updated.")

            conn.commit()

        except Error as exc:
            if conn:
                conn.rollback()
            if isinstance(exc, (ValidationError, NotFoundError)):
                raise
            raise TicTacToeDBError(f"finish_game failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    # -----------------------------------------------------
    # REPORTING
    # -----------------------------------------------------
    def fetch_leaderboard(self, limit: int = 10) -> list[dict[str, Any]]:
        """
        Return player performance summary using derived values.
        This keeps the base schema cleaner and more normalized.
        """
        if limit <= 0:
            raise ValidationError("limit must be greater than 0.")

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                f"""
                select
                    p.player_id,
                    p.display_name,
                    p.email,
                    count(distinct gp.game_id) as total_games,
                    sum(
                        case
                            when g.result_code = 'PLAYER1_WIN' and gp.participant_slot = 1 then 1
                            when g.result_code = 'PLAYER2_WIN' and gp.participant_slot = 2 then 1
                            else 0
                        end
                    ) as wins,
                    sum(
                        case
                            when g.result_code in ('PLAYER1_WIN', 'PLAYER2_WIN')
                                 and (
                                     (g.result_code = 'PLAYER1_WIN' and gp.participant_slot = 2)
                                     or
                                     (g.result_code = 'PLAYER2_WIN' and gp.participant_slot = 1)
                                 )
                            then 1
                            else 0
                        end
                    ) as losses,
                    sum(case when g.result_code = 'DRAW' then 1 else 0 end) as draws,
                    round(
                        100 * (
                            sum(
                                case
                                    when g.result_code = 'PLAYER1_WIN' and gp.participant_slot = 1 then 1
                                    when g.result_code = 'PLAYER2_WIN' and gp.participant_slot = 2 then 1
                                    else 0
                                end
                            ) / nullif(count(distinct gp.game_id), 0)
                        ),
                        2
                    ) as win_rate_percent
                from player p
                left join game_participant gp
                    on gp.player_id = p.player_id
                left join game g
                    on g.game_id = gp.game_id
                   and g.status_code = 'COMPLETED'
                   and g.result_code in ('PLAYER1_WIN', 'PLAYER2_WIN', 'DRAW')
                group by p.player_id, p.display_name, p.email
                order by wins desc, win_rate_percent desc, total_games desc, p.display_name asc
                limit {int(limit)}
                """
            )
            return cur.fetchall()

        except Error as exc:
            raise TicTacToeDBError(f"fetch_leaderboard failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def fetch_player_history(self, player_id: int, limit: int = 20) -> list[dict[str, Any]]:
        """Return the most recent games for a given player."""
        if limit <= 0:
            raise ValidationError("limit must be greater than 0.")

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                f"""
                select
                    g.game_id,
                    g.started_at,
                    g.ended_at,
                    g.duration_seconds,
                    gs.game_mode,
                    gs.difficulty_level,
                    gs.first_turn_type,
                    g.status_code,
                    g.result_code,
                    gp.participant_slot,
                    gp.assigned_symbol
                from game_participant gp
                join game g
                    on g.game_id = gp.game_id
                join game_setting gs
                    on gs.settings_id = g.settings_id
                where gp.player_id = %s
                order by g.started_at desc
                limit {int(limit)}
                """,
                (player_id,),
            )
            return cur.fetchall()

        except Error as exc:
            raise TicTacToeDBError(f"fetch_player_history failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def fetch_game_moves(self, game_id: int) -> list[dict[str, Any]]:
        """Return full move-by-move history for replay/reporting."""
        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                """
                select
                    mh.move_id,
                    mh.game_id,
                    mh.move_number,
                    mh.row_position,
                    mh.col_position,
                    mh.move_timestamp,
                    gp.participant_slot,
                    gp.participant_type,
                    gp.assigned_symbol,
                    p.display_name
                from move_history mh
                join game_participant gp
                    on gp.game_participant_id = mh.game_participant_id
                left join player p
                    on p.player_id = gp.player_id
                where mh.game_id = %s
                order by mh.move_number asc
                """,
                (game_id,),
            )
            return cur.fetchall()

        except Error as exc:
            raise TicTacToeDBError(f"fetch_game_moves failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def fetch_game_summary(self, game_id: int) -> dict[str, Any]:
        """Return high-level game summary details."""
        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                """
                select
                    g.game_id,
                    g.started_at,
                    g.ended_at,
                    g.duration_seconds,
                    g.status_code,
                    g.result_code,
                    g.winner_slot,
                    gs.game_mode,
                    gs.difficulty_level,
                    gs.first_turn_type
                from game g
                join game_setting gs
                    on gs.settings_id = g.settings_id
                where g.game_id = %s
                """,
                (game_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError(f"Game with ID {game_id} does not exist.")
            return row

        except Error as exc:
            if isinstance(exc, NotFoundError):
                raise
            raise TicTacToeDBError(f"fetch_game_summary failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def fetch_game_participants(self, game_id: int) -> list[dict[str, Any]]:
        """Return the participants for a game, ordered by slot."""
        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                """
                select
                    gp.game_id,
                    gp.participant_slot,
                    gp.participant_type,
                    gp.player_id,
                    gp.assigned_symbol,
                    gp.is_starting_player,
                    p.display_name,
                    p.email
                from game_participant gp
                left join player p
                    on p.player_id = gp.player_id
                where gp.game_id = %s
                order by gp.participant_slot asc
                """,
                (game_id,),
            )
            rows = cur.fetchall()
            if not rows:
                raise NotFoundError(f"Game with ID {game_id} does not exist.")
            return rows

        except Error as exc:
            if isinstance(exc, NotFoundError):
                raise
            raise TicTacToeDBError(f"fetch_game_participants failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def fetch_recent_completed_game_ids(self, limit: int = 10) -> list[dict[str, Any]]:
        """Return recently completed game IDs for dashboard/cloud export views."""
        if limit <= 0:
            raise ValidationError("limit must be greater than 0.")

        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            cur.execute(
                f"""
                select
                    g.game_id
                from game g
                where g.status_code = 'COMPLETED'
                order by coalesce(g.ended_at, g.started_at) desc
                limit {int(limit)}
                """
            )
            return cur.fetchall()

        except Error as exc:
            raise TicTacToeDBError(f"fetch_recent_completed_game_ids failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)

    def fetch_reports(self, player_id: Optional[int] = None) -> dict[str, Any]:
        """
        Convenience method that bundles common report outputs.
        """
        reports = {
            "leaderboard": self.fetch_leaderboard(limit=10),
        }

        if player_id is not None:
            reports["player_history"] = self.fetch_player_history(player_id=player_id, limit=20)

        return reports
        
    def refresh_player_stat_summary(self, player_id: int) -> None:
        """Recalculate and store summary statistics for one player."""
        conn = None
        cur = None
        try:
            conn = self._get_connection()
            cur = self._dict_cursor(conn)

            # Ensure player exists
            self._require_active_player(cur, player_id)

            cur.execute(
                """
                select
                    count(*) as total_games,
                    sum(
                        case
                            when g.result_code = 'PLAYER1_WIN' and gp.participant_slot = 1 then 1
                            when g.result_code = 'PLAYER2_WIN' and gp.participant_slot = 2 then 1
                            else 0
                        end
                    ) as wins,
                    sum(
                        case
                            when g.result_code = 'DRAW' then 1
                            else 0
                        end
                    ) as draws,
                    sum(
                        case
                            when g.result_code in ('PLAYER1_WIN', 'PLAYER2_WIN')
                                 and (
                                     (g.result_code = 'PLAYER1_WIN' and gp.participant_slot = 2)
                                     or
                                     (g.result_code = 'PLAYER2_WIN' and gp.participant_slot = 1)
                                 )
                            then 1
                            else 0
                        end
                    ) as losses
                from game_participant gp
                join game g
                  on g.game_id = gp.game_id
                where gp.player_id = %s
                  and g.status_code = 'COMPLETED'
                  and g.result_code in ('PLAYER1_WIN', 'PLAYER2_WIN', 'DRAW')
                """,
                (player_id,),
            )
            row = cur.fetchone()

            total_games = int(row["total_games"] or 0)
            wins = int(row["wins"] or 0)
            draws = int(row["draws"] or 0)
            losses = int(row["losses"] or 0)
            win_rate = round((wins / total_games) * 100, 2) if total_games > 0 else 0.00

            cur.execute(
                """
                insert into player_stat_summary
                    (player_id, total_games, wins, losses, draws, win_rate, updated_at)
                values
                    (%s, %s, %s, %s, %s, %s, now())
                on duplicate key update
                    total_games = values(total_games),
                    wins = values(wins),
                    losses = values(losses),
                    draws = values(draws),
                    win_rate = values(win_rate),
                    updated_at = now()
                """,
                (player_id, total_games, wins, losses, draws, win_rate),
            )

            conn.commit()

        except Error as exc:
            if conn:
                conn.rollback()
            if isinstance(exc, (ValidationError, NotFoundError)):
                raise
            raise TicTacToeDBError(f"refresh_player_stat_summary failed: {exc}") from exc
        finally:
            self._close_quietly(cur)
            self._close_quietly(conn)