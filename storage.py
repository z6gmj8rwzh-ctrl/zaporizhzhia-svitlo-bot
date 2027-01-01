"""SQL persistence (PostgreSQL via DATABASE_URL or local SQLite) for user preferences, alerts, and snapshots."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from i18n import DEFAULT_LANG, DEFAULT_TONE, normalize_lang, normalize_tone


@dataclass(frozen=True)
class UserConfig:
    chat_id: int
    queue: str | None
    lead_minutes: int
    notify_on_restore: bool
    notify_on_change: bool
    notify_on_emergency: bool
    paused: bool
    lang: str = DEFAULT_LANG
    show_schedule_card: bool = False
    username: str | None = None
    tone: str = DEFAULT_TONE


@dataclass(frozen=True)
class UserPlace:
    id: int
    chat_id: int
    name: str
    queue: str


@dataclass(frozen=True)
class DailyQueueStat:
    day_iso: str
    queue: str
    off_minutes: int
    no_gpv: bool = False


@dataclass(frozen=True)
class GameScoreRecord:
    chat_id: int
    display_name: str
    best_score: int
    best_wave: int
    best_kills: int
    games_played: int


class Storage:
    """Thread-safe SQL storage wrapper supporting both PostgreSQL and SQLite."""

    def __init__(self, db_path: Path, database_url: str = "") -> None:
        self.db_path = db_path
        self.database_url = (database_url or "").strip()
        self._is_pg = self.database_url.startswith(("postgres://", "postgresql://"))
        self._lock = threading.Lock()
        self._pg_conn: Any = None
        self._sqlite_conn: sqlite3.Connection | None = None

        if self._is_pg:
            self._pg_connect()
        else:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row
            self._sqlite_conn.execute("PRAGMA journal_mode=WAL")
            self._sqlite_conn.execute("PRAGMA synchronous=NORMAL")

        self._init_schema()

    def _pg_connect(self) -> None:
        import psycopg
        from psycopg.rows import dict_row

        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url.removeprefix("postgres://")
        self._pg_conn = psycopg.connect(
            url,
            row_factory=dict_row,
            autocommit=False,
            connect_timeout=10,
            keepalives=1,
            keepalives_idle=30,
            keepalives_interval=10,
            keepalives_count=3,
        )

    def close(self) -> None:
        with self._lock:
            if self._is_pg and self._pg_conn is not None:
                self._pg_conn.close()
                self._pg_conn = None
            elif self._sqlite_conn is not None:
                self._sqlite_conn.close()
                self._sqlite_conn = None

    def _run_tx(self, fn: Any) -> Any:
        """Execute DB callback inside a transaction, auto-reconnecting Postgres if needed."""
        with self._lock:
            if not self._is_pg:
                assert self._sqlite_conn is not None
                with self._sqlite_conn:
                    return fn(self._sqlite_conn)

            import psycopg

            for attempt in range(2):
                try:
                    if self._pg_conn is None or self._pg_conn.closed:
                        self._pg_connect()
                    res = fn(self._pg_conn)
                    self._pg_conn.commit()
                    return res
                except (psycopg.OperationalError, psycopg.InterfaceError):
                    if self._pg_conn is not None:
                        try:
                            self._pg_conn.close()
                        except Exception:
                            pass
                        self._pg_conn = None
                    if attempt == 1:
                        raise
                except Exception:
                    if self._pg_conn is not None and not self._pg_conn.closed:
                        try:
                            self._pg_conn.rollback()
                        except Exception:
                            try:
                                self._pg_conn.close()
                            except Exception:
                                pass
                            self._pg_conn = None
                    raise

    def _q(self, sql: str) -> str:
        """Convert SQLite '?' placeholders to PostgreSQL '%s' when using Postgres."""
        return sql.replace("?", "%s") if self._is_pg else sql

    def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        q = self._q(sql)
        return self._run_tx(lambda conn: conn.execute(q, params).fetchone())

    def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[Any]:
        q = self._q(sql)
        return self._run_tx(lambda conn: conn.execute(q, params).fetchall())

    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        q = self._q(sql)

        def _op(conn: Any) -> int:
            cur = conn.execute(q, params)
            return int(cur.rowcount or 0)

        return self._run_tx(_op)

    def _init_schema(self) -> None:
        if self._is_pg:
            ddl_statements = (
                """
                CREATE TABLE IF NOT EXISTS users (
                    chat_id BIGINT PRIMARY KEY,
                    username TEXT,
                    queue TEXT,
                    lead_minutes INTEGER NOT NULL DEFAULT 15,
                    notify_on_restore INTEGER NOT NULL DEFAULT 1,
                    notify_on_change INTEGER NOT NULL DEFAULT 1,
                    notify_on_emergency INTEGER NOT NULL DEFAULT 1,
                    paused INTEGER NOT NULL DEFAULT 0,
                    lang TEXT NOT NULL DEFAULT 'uk',
                    show_schedule_card INTEGER NOT NULL DEFAULT 0,
                    tone TEXT NOT NULL DEFAULT 'standard',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS sent_notifications (
                    chat_id BIGINT NOT NULL,
                    event_key TEXT NOT NULL,
                    created_ts BIGINT NOT NULL,
                    PRIMARY KEY (chat_id, event_key)
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS schedule_snapshots (
                    chat_id BIGINT NOT NULL,
                    day_ts TEXT NOT NULL,
                    queue TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    hours_json TEXT,
                    PRIMARY KEY (chat_id, day_ts)
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS channel_watermarks (
                    channel TEXT PRIMARY KEY,
                    last_post_id BIGINT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS user_places (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT NOT NULL,
                    name TEXT NOT NULL,
                    queue TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS daily_outage_stats (
                    day_iso TEXT NOT NULL,
                    queue TEXT NOT NULL,
                    off_minutes INTEGER NOT NULL,
                    no_gpv INTEGER NOT NULL DEFAULT 0,
                    updated_ts BIGINT NOT NULL,
                    PRIMARY KEY (day_iso, queue)
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS game_scores (
                    chat_id BIGINT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    best_score INTEGER NOT NULL DEFAULT 0,
                    best_wave INTEGER NOT NULL DEFAULT 1,
                    best_kills INTEGER NOT NULL DEFAULT 0,
                    games_played INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                )
                """,
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS show_schedule_card INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS tone TEXT NOT NULL DEFAULT 'standard'",
                "ALTER TABLE schedule_snapshots ADD COLUMN IF NOT EXISTS hours_json TEXT",
                "CREATE INDEX IF NOT EXISTS idx_user_places_chat ON user_places (chat_id)",
                "CREATE INDEX IF NOT EXISTS idx_sent_notifications_ts ON sent_notifications (created_ts)",
                "CREATE INDEX IF NOT EXISTS idx_daily_outage_stats_day ON daily_outage_stats (day_iso)",
                "CREATE INDEX IF NOT EXISTS idx_game_scores_best ON game_scores (best_score DESC)",
            )

            def _pg_init(conn: Any) -> None:
                for stmt in ddl_statements:
                    conn.execute(stmt)

            self._run_tx(_pg_init)
            return

        def _sqlite_init(conn: sqlite3.Connection) -> None:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    chat_id INTEGER PRIMARY KEY,
                    username TEXT,
                    queue TEXT,
                    lead_minutes INTEGER NOT NULL DEFAULT 15,
                    notify_on_restore INTEGER NOT NULL DEFAULT 1,
                    notify_on_change INTEGER NOT NULL DEFAULT 1,
                    notify_on_emergency INTEGER NOT NULL DEFAULT 1,
                    paused INTEGER NOT NULL DEFAULT 0,
                    lang TEXT NOT NULL DEFAULT 'uk',
                    show_schedule_card INTEGER NOT NULL DEFAULT 0,
                    tone TEXT NOT NULL DEFAULT 'standard',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sent_notifications (
                    chat_id INTEGER NOT NULL,
                    event_key TEXT NOT NULL,
                    created_ts INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, event_key)
                );

                CREATE TABLE IF NOT EXISTS schedule_snapshots (
                    chat_id INTEGER NOT NULL,
                    day_ts TEXT NOT NULL,
                    queue TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    hours_json TEXT,
                    PRIMARY KEY (chat_id, day_ts)
                );

                CREATE TABLE IF NOT EXISTS channel_watermarks (
                    channel TEXT PRIMARY KEY,
                    last_post_id INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_places (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    queue TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS daily_outage_stats (
                    day_iso TEXT NOT NULL,
                    queue TEXT NOT NULL,
                    off_minutes INTEGER NOT NULL,
                    no_gpv INTEGER NOT NULL DEFAULT 0,
                    updated_ts INTEGER NOT NULL,
                    PRIMARY KEY (day_iso, queue)
                );

                CREATE TABLE IF NOT EXISTS game_scores (
                    chat_id INTEGER PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    best_score INTEGER NOT NULL DEFAULT 0,
                    best_wave INTEGER NOT NULL DEFAULT 1,
                    best_kills INTEGER NOT NULL DEFAULT 0,
                    games_played INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "username" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN username TEXT")
            if "notify_on_emergency" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN notify_on_emergency INTEGER NOT NULL DEFAULT 1")
            if "lang" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT 'uk'")
            if "show_schedule_card" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN show_schedule_card INTEGER NOT NULL DEFAULT 0")
            if "tone" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN tone TEXT NOT NULL DEFAULT 'standard'")
            snap_cols = {r["name"] for r in conn.execute("PRAGMA table_info(schedule_snapshots)").fetchall()}
            if "hours_json" not in snap_cols:
                conn.execute("ALTER TABLE schedule_snapshots ADD COLUMN hours_json TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_places_chat ON user_places (chat_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sent_notifications_ts ON sent_notifications (created_ts)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_daily_outage_stats_day ON daily_outage_stats (day_iso)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_game_scores_best ON game_scores (best_score DESC)")

        self._run_tx(_sqlite_init)

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _row_to_user(row: Any) -> UserConfig:
        keys = row.keys()
        lang_val = row["lang"] if "lang" in keys else DEFAULT_LANG
        card_val = bool(row["show_schedule_card"]) if "show_schedule_card" in keys else False
        username_val = row["username"] if "username" in keys else None
        tone_val = row["tone"] if "tone" in keys else DEFAULT_TONE
        return UserConfig(
            chat_id=int(row["chat_id"]),
            queue=row["queue"],
            lead_minutes=int(row["lead_minutes"]),
            notify_on_restore=bool(row["notify_on_restore"]),
            notify_on_change=bool(row["notify_on_change"]),
            notify_on_emergency=bool(row["notify_on_emergency"]),
            paused=bool(row["paused"]),
            lang=normalize_lang(lang_val),
            show_schedule_card=card_val,
            username=username_val,
            tone=normalize_tone(tone_val),
        )

    def ensure_user(self, chat_id: int, username: str | None = None) -> UserConfig:
        existing = self.get_user(chat_id)
        if existing is not None:
            if username and existing.username != username:
                self._execute(
                    "UPDATE users SET username = ?, updated_at = ? WHERE chat_id = ?",
                    (username, self._now_iso(), chat_id),
                )
                updated = self.get_user(chat_id)
                assert updated is not None
                return updated
            return existing
        now = self._now_iso()
        self._execute(
            """
            INSERT INTO users (chat_id, username, queue, lead_minutes, notify_on_restore, notify_on_change, notify_on_emergency, paused, lang, created_at, updated_at)
            VALUES (?, ?, NULL, 15, 1, 1, 1, 0, ?, ?, ?)
            ON CONFLICT(chat_id) DO NOTHING
            """,
            (chat_id, username, DEFAULT_LANG, now, now),
        )
        user = self.get_user(chat_id)
        assert user is not None
        return user

    def get_user(self, chat_id: int) -> UserConfig | None:
        row = self._fetchone("SELECT * FROM users WHERE chat_id = ?", (chat_id,))
        return self._row_to_user(row) if row else None

    def list_active_users(self) -> list[UserConfig]:
        rows = self._fetchall("SELECT * FROM users WHERE queue IS NOT NULL AND paused = 0")
        return [self._row_to_user(r) for r in rows]

    def set_queue(self, chat_id: int, queue: str, username: str | None = None) -> UserConfig:
        self.ensure_user(chat_id, username=username)

        def _op(conn: Any) -> None:
            if username is not None:
                conn.execute(
                    self._q("UPDATE users SET queue = ?, username = ?, updated_at = ? WHERE chat_id = ?"),
                    (queue, username, self._now_iso(), chat_id),
                )
            else:
                conn.execute(
                    self._q("UPDATE users SET queue = ?, updated_at = ? WHERE chat_id = ?"),
                    (queue, self._now_iso(), chat_id),
                )
            conn.execute(self._q("DELETE FROM schedule_snapshots WHERE chat_id = ?"), (chat_id,))
            conn.execute(self._q("DELETE FROM sent_notifications WHERE chat_id = ?"), (chat_id,))

        self._run_tx(_op)
        user = self.get_user(chat_id)
        assert user is not None
        return user

    def set_lead_minutes(self, chat_id: int, minutes: int) -> UserConfig:
        self.ensure_user(chat_id)
        self._execute(
            "UPDATE users SET lead_minutes = ?, updated_at = ? WHERE chat_id = ?",
            (minutes, self._now_iso(), chat_id),
        )
        user = self.get_user(chat_id)
        assert user is not None
        return user

    def set_lang(self, chat_id: int, lang: str) -> UserConfig:
        normalized = normalize_lang(lang)
        self.ensure_user(chat_id)
        self._execute(
            "UPDATE users SET lang = ?, updated_at = ? WHERE chat_id = ?",
            (normalized, self._now_iso(), chat_id),
        )
        user = self.get_user(chat_id)
        assert user is not None
        return user

    def set_tone(self, chat_id: int, tone: str) -> UserConfig:
        normalized = normalize_tone(tone)
        self.ensure_user(chat_id)
        self._execute(
            "UPDATE users SET tone = ?, updated_at = ? WHERE chat_id = ?",
            (normalized, self._now_iso(), chat_id),
        )
        user = self.get_user(chat_id)
        assert user is not None
        return user

    def toggle_field(self, chat_id: int, field: str) -> UserConfig:
        if field not in ("notify_on_restore", "notify_on_change", "notify_on_emergency", "paused", "show_schedule_card"):
            raise ValueError(f"Unsupported toggle field: {field}")
        user = self.ensure_user(chat_id)
        new_val = 0 if getattr(user, field) else 1
        self._execute(
            f"UPDATE users SET {field} = ?, updated_at = ? WHERE chat_id = ?",
            (new_val, self._now_iso(), chat_id),
        )
        updated = self.get_user(chat_id)
        assert updated is not None
        return updated

    def was_notified(self, chat_id: int, event_key: str) -> bool:
        row = self._fetchone(
            "SELECT 1 FROM sent_notifications WHERE chat_id = ? AND event_key = ?",
            (chat_id, event_key),
        )
        return row is not None

    def mark_notified(self, chat_id: int, event_key: str, now_ts: int) -> None:
        self._execute(
            "INSERT INTO sent_notifications (chat_id, event_key, created_ts) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
            (chat_id, event_key, now_ts),
        )

    def cleanup_old_notifications(self, older_than_ts: int) -> None:
        self._execute("DELETE FROM sent_notifications WHERE created_ts < ?", (older_than_ts,))

    def get_snapshot(self, chat_id: int, day_ts: str) -> tuple[str, str] | None:
        row = self._fetchone(
            "SELECT queue, signature FROM schedule_snapshots WHERE chat_id = ? AND day_ts = ?",
            (chat_id, day_ts),
        )
        return (row["queue"], row["signature"]) if row else None

    def get_snapshot_with_hours(
        self,
        chat_id: int,
        day_ts: str,
    ) -> tuple[str, str, dict[str, Any] | None] | None:
        row = self._fetchone(
            "SELECT queue, signature, hours_json FROM schedule_snapshots WHERE chat_id = ? AND day_ts = ?",
            (chat_id, day_ts),
        )
        if not row:
            return None
        hours: dict[str, Any] | None = None
        raw_hours = row["hours_json"]
        if raw_hours:
            try:
                parsed = json.loads(raw_hours)
                if isinstance(parsed, dict):
                    hours = parsed
            except json.JSONDecodeError:
                hours = None
        return (str(row["queue"]), str(row["signature"]), hours)

    def get_snapshot_hours(self, chat_id: int, day_ts: str) -> dict[str, Any] | None:
        full = self.get_snapshot_with_hours(chat_id, day_ts)
        return full[2] if full else None

    def set_snapshot(
        self,
        chat_id: int,
        day_ts: str,
        queue: str,
        signature: str,
        hours: dict[str, Any] | None = None,
    ) -> None:
        hours_json = json.dumps(hours, sort_keys=True) if isinstance(hours, dict) else None
        self._execute(
            """
            INSERT INTO schedule_snapshots (chat_id, day_ts, queue, signature, hours_json)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, day_ts) DO UPDATE SET
                queue = excluded.queue,
                signature = excluded.signature,
                hours_json = excluded.hours_json
            """,
            (chat_id, day_ts, queue, signature, hours_json),
        )

    def list_places(self, chat_id: int) -> list[UserPlace]:
        rows = self._fetchall(
            "SELECT id, chat_id, name, queue FROM user_places WHERE chat_id = ? ORDER BY id ASC",
            (chat_id,),
        )
        return [
            UserPlace(id=int(r["id"]), chat_id=int(r["chat_id"]), name=str(r["name"]), queue=str(r["queue"]))
            for r in rows
        ]

    def get_place(self, chat_id: int, place_id: int) -> UserPlace | None:
        row = self._fetchone(
            "SELECT id, chat_id, name, queue FROM user_places WHERE id = ? AND chat_id = ?",
            (place_id, chat_id),
        )
        if not row:
            return None
        return UserPlace(id=int(row["id"]), chat_id=int(row["chat_id"]), name=str(row["name"]), queue=str(row["queue"]))

    def add_place(self, chat_id: int, name: str, queue: str) -> UserPlace:
        self.ensure_user(chat_id)
        cleaned_name = " ".join(name.strip().split())[:24]
        if not cleaned_name:
            raise ValueError("Place name cannot be empty")
        now = self._now_iso()
        if self._is_pg:
            row = self._fetchone(
                "INSERT INTO user_places (chat_id, name, queue, created_at) VALUES (?, ?, ?, ?) RETURNING id",
                (chat_id, cleaned_name, queue, now),
            )
            place_id = int(row["id"])
        else:
            def _ins(conn: sqlite3.Connection) -> int:
                cur = conn.execute(
                    "INSERT INTO user_places (chat_id, name, queue, created_at) VALUES (?, ?, ?, ?)",
                    (chat_id, cleaned_name, queue, now),
                )
                return int(cur.lastrowid)

            place_id = self._run_tx(_ins)
        return UserPlace(id=place_id, chat_id=chat_id, name=cleaned_name, queue=queue)

    def delete_place(self, chat_id: int, place_id: int) -> bool:
        return self._execute(
            "DELETE FROM user_places WHERE id = ? AND chat_id = ?",
            (place_id, chat_id),
        ) > 0

    def upsert_daily_stats(
        self,
        rows: list[tuple[str, str, int, int, int]],
        *,
        overwrite: bool = True,
    ) -> None:
        """Batch-upsert (day_iso, queue, off_minutes, no_gpv_int, updated_ts) rows in one transaction."""
        if not rows:
            return
        if overwrite:
            sql = self._q(
                """
                INSERT INTO daily_outage_stats (day_iso, queue, off_minutes, no_gpv, updated_ts)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(day_iso, queue) DO UPDATE SET
                    off_minutes = excluded.off_minutes,
                    no_gpv = excluded.no_gpv,
                    updated_ts = excluded.updated_ts
                """
            )
        else:
            sql = self._q(
                """
                INSERT INTO daily_outage_stats (day_iso, queue, off_minutes, no_gpv, updated_ts)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(day_iso, queue) DO NOTHING
                """
            )

        def _op(conn: Any) -> None:
            for row in rows:
                conn.execute(sql, row)

        self._run_tx(_op)

    def get_daily_stats(self, start_iso: str, end_iso: str) -> list[DailyQueueStat]:
        rows = self._fetchall(
            """
            SELECT day_iso, queue, off_minutes, no_gpv
            FROM daily_outage_stats
            WHERE day_iso >= ? AND day_iso <= ?
            ORDER BY day_iso ASC, queue ASC
            """,
            (start_iso, end_iso),
        )
        return [
            DailyQueueStat(
                day_iso=str(r["day_iso"]),
                queue=str(r["queue"]),
                off_minutes=int(r["off_minutes"]),
                no_gpv=bool(r["no_gpv"]),
            )
            for r in rows
        ]

    def cleanup_old_daily_stats(self, older_than_iso: str) -> None:
        self._execute("DELETE FROM daily_outage_stats WHERE day_iso < ?", (older_than_iso,))

    def record_game_score(
        self,
        chat_id: int,
        display_name: str,
        score: int,
        wave: int,
        kills: int,
    ) -> tuple[bool, GameScoreRecord, int]:
        """Persist a finished game run and return (is_new_record, updated_record, global_rank)."""
        cleaned_name = " ".join((display_name or "").strip().split())[:28] or f"Player {str(chat_id)[-4:]}"
        safe_score = max(0, int(score))
        safe_wave = max(1, int(wave))
        safe_kills = max(0, int(kills))
        now_iso = self._now_iso()

        prev = self._fetchone(
            "SELECT best_score, best_wave, best_kills, games_played FROM game_scores WHERE chat_id = ?",
            (chat_id,),
        )
        is_new_record = prev is None or safe_score > int(prev["best_score"])
        best_score = max(safe_score, int(prev["best_score"])) if prev else safe_score
        best_wave = max(safe_wave, int(prev["best_wave"])) if prev else safe_wave
        best_kills = max(safe_kills, int(prev["best_kills"])) if prev else safe_kills
        games_played = (int(prev["games_played"]) + 1) if prev else 1

        self._execute(
            """
            INSERT INTO game_scores (chat_id, display_name, best_score, best_wave, best_kills, games_played, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                display_name = excluded.display_name,
                best_score = excluded.best_score,
                best_wave = excluded.best_wave,
                best_kills = excluded.best_kills,
                games_played = excluded.games_played,
                updated_at = excluded.updated_at
            """,
            (chat_id, cleaned_name, best_score, best_wave, best_kills, games_played, now_iso),
        )
        rank_row = self._fetchone(
            """
            SELECT COUNT(*) AS better_cnt FROM game_scores
            WHERE best_score > ? OR (best_score = ? AND best_wave > ?)
            """,
            (best_score, best_score, best_wave),
        )
        rank = int(rank_row["better_cnt"]) + 1 if rank_row else 1
        rec = GameScoreRecord(
            chat_id=chat_id,
            display_name=cleaned_name,
            best_score=best_score,
            best_wave=best_wave,
            best_kills=best_kills,
            games_played=games_played,
        )
        return is_new_record, rec, rank

    def get_game_leaderboard(self, limit: int = 10) -> list[GameScoreRecord]:
        rows = self._fetchall(
            """
            SELECT chat_id, display_name, best_score, best_wave, best_kills, games_played
            FROM game_scores
            ORDER BY best_score DESC, best_wave DESC, best_kills DESC
            LIMIT ?
            """,
            (max(1, min(50, int(limit))),),
        )
        return [
            GameScoreRecord(
                chat_id=int(r["chat_id"]),
                display_name=str(r["display_name"]),
                best_score=int(r["best_score"]),
                best_wave=int(r["best_wave"]),
                best_kills=int(r["best_kills"]),
                games_played=int(r["games_played"]),
            )
            for r in rows
        ]

    def get_user_game_rank(self, chat_id: int) -> tuple[GameScoreRecord, int] | None:
        row = self._fetchone(
            """
            SELECT chat_id, display_name, best_score, best_wave, best_kills, games_played
            FROM game_scores WHERE chat_id = ?
            """,
            (chat_id,),
        )
        if not row:
            return None
        rec = GameScoreRecord(
            chat_id=int(row["chat_id"]),
            display_name=str(row["display_name"]),
            best_score=int(row["best_score"]),
            best_wave=int(row["best_wave"]),
            best_kills=int(row["best_kills"]),
            games_played=int(row["games_played"]),
        )
        rank_row = self._fetchone(
            """
            SELECT COUNT(*) AS better_cnt FROM game_scores
            WHERE best_score > ? OR (best_score = ? AND best_wave > ?)
            """,
            (rec.best_score, rec.best_score, rec.best_wave),
        )
        rank = int(rank_row["better_cnt"]) + 1 if rank_row else 1
        return rec, rank

    def find_game_score(self, identifier: str) -> GameScoreRecord | None:
        raw = (identifier or "").strip()
        if not raw:
            return None
        row: Any = None
        if raw.lstrip("-").isdigit():
            row = self._fetchone(
                """
                SELECT chat_id, display_name, best_score, best_wave, best_kills, games_played
                FROM game_scores WHERE chat_id = ?
                """,
                (int(raw),),
            )
        if row is None:
            bare = raw.lstrip("@").lower()
            with_at = f"@{bare}"
            row = self._fetchone(
                """
                SELECT chat_id, display_name, best_score, best_wave, best_kills, games_played
                FROM game_scores
                WHERE LOWER(display_name) = ? OR LOWER(display_name) = ? OR LOWER(display_name) = ?
                LIMIT 1
                """,
                (raw.lower(), bare, with_at),
            )
        if not row:
            return None
        return GameScoreRecord(
            chat_id=int(row["chat_id"]),
            display_name=str(row["display_name"]),
            best_score=int(row["best_score"]),
            best_wave=int(row["best_wave"]),
            best_kills=int(row["best_kills"]),
            games_played=int(row["games_played"]),
        )

    def admin_set_game_score(
        self,
        identifier: str,
        score: int,
        wave: int | None = None,
        kills: int | None = None,
    ) -> tuple[GameScoreRecord, int] | None:
        """Directly overwrite (or create) a player's leaderboard record; returns (record, new_rank)."""
        raw = (identifier or "").strip()
        if not raw:
            return None
        existing = self.find_game_score(raw)
        chat_id: int | None = None
        display_name: str = ""

        if existing is not None:
            chat_id = existing.chat_id
            display_name = existing.display_name
        else:
            # Resolve from users table by chat_id or @username
            if raw.lstrip("-").isdigit():
                cid = int(raw)
                urow = self._fetchone("SELECT chat_id, username FROM users WHERE chat_id = ?", (cid,))
                chat_id = cid
                uname = str(urow["username"]).strip() if (urow and urow["username"]) else ""
                display_name = uname[:28] if uname else f"Player {str(cid)[-4:]}"
            else:
                bare = raw.lstrip("@").lower()
                with_at = f"@{bare}"
                urow = self._fetchone(
                    "SELECT chat_id, username FROM users WHERE LOWER(username) = ? OR LOWER(username) = ? LIMIT 1",
                    (bare, with_at),
                )
                if not urow:
                    return None
                chat_id = int(urow["chat_id"])
                uname = str(urow["username"] or "").strip()
                display_name = uname[:28] if uname else with_at[:28]

        safe_score = max(0, int(score))
        safe_wave = max(1, int(wave)) if wave is not None else (existing.best_wave if existing else 1)
        safe_kills = max(0, int(kills)) if kills is not None else (existing.best_kills if existing else 0)
        games_played = max(1, existing.games_played) if existing else 1
        now_iso = self._now_iso()

        self._execute(
            """
            INSERT INTO game_scores (chat_id, display_name, best_score, best_wave, best_kills, games_played, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                display_name = excluded.display_name,
                best_score = excluded.best_score,
                best_wave = excluded.best_wave,
                best_kills = excluded.best_kills,
                games_played = excluded.games_played,
                updated_at = excluded.updated_at
            """,
            (chat_id, display_name, safe_score, safe_wave, safe_kills, games_played, now_iso),
        )
        rank_row = self._fetchone(
            """
            SELECT COUNT(*) AS better_cnt FROM game_scores
            WHERE best_score > ? OR (best_score = ? AND best_wave > ?)
            """,
            (safe_score, safe_score, safe_wave),
        )
        rank = int(rank_row["better_cnt"]) + 1 if rank_row else 1
        rec = GameScoreRecord(
            chat_id=chat_id,
            display_name=display_name,
            best_score=safe_score,
            best_wave=safe_wave,
            best_kills=safe_kills,
            games_played=games_played,
        )
        return rec, rank

    def admin_delete_game_score(self, identifier: str) -> GameScoreRecord | None:
        rec = self.find_game_score(identifier)
        if rec is None:
            return None
        self._execute("DELETE FROM game_scores WHERE chat_id = ?", (rec.chat_id,))
        return rec

    def admin_reset_leaderboard(self) -> int:
        row = self._fetchone("SELECT COUNT(*) AS cnt FROM game_scores")
        cnt = int(row["cnt"]) if row else 0
        self._execute("DELETE FROM game_scores")
        return cnt

    def resolve_user_target(self, identifier: str) -> tuple[int, str] | None:
        """Resolve a numeric chat_id or @username across users & game_scores tables."""
        raw = (identifier or "").strip()
        if not raw:
            return None
        if raw.lstrip("-").isdigit():
            cid = int(raw)
            urow = self._fetchone("SELECT username FROM users WHERE chat_id = ?", (cid,))
            if urow and urow["username"]:
                return cid, str(urow["username"]).strip()
            grow = self._fetchone("SELECT display_name FROM game_scores WHERE chat_id = ?", (cid,))
            if grow and grow["display_name"]:
                return cid, str(grow["display_name"]).strip()
            return cid, str(cid)

        bare = raw.lstrip("@").lower()
        with_at = f"@{bare}"
        urow = self._fetchone(
            "SELECT chat_id, username FROM users WHERE LOWER(username) = ? OR LOWER(username) = ? LIMIT 1",
            (bare, with_at),
        )
        if urow:
            return int(urow["chat_id"]), str(urow["username"] or with_at).strip()
        grow = self._fetchone(
            "SELECT chat_id, display_name FROM game_scores WHERE LOWER(display_name) = ? OR LOWER(display_name) = ? LIMIT 1",
            (bare, with_at),
        )
        if grow:
            return int(grow["chat_id"]), str(grow["display_name"] or with_at).strip()
        return None
