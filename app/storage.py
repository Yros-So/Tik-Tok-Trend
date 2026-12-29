"""SQLite storage for OAuth tokens and timestamped creator/video snapshots."""
from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS oauth_tokens (
    open_id TEXT PRIMARY KEY,
    access_token TEXT NOT NULL,
    refresh_token TEXT,
    scope TEXT,
    token_type TEXT,
    expires_at INTEGER NOT NULL,
    refresh_expires_at INTEGER,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS creator_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    open_id TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    display_name TEXT,
    username TEXT,
    avatar_url TEXT,
    bio_description TEXT,
    is_verified INTEGER NOT NULL DEFAULT 0,
    follower_count INTEGER,
    following_count INTEGER,
    likes_count INTEGER,
    video_count INTEGER
);

CREATE INDEX IF NOT EXISTS idx_creator_snapshots_open_id_captured
    ON creator_snapshots (open_id, captured_at DESC);

CREATE TABLE IF NOT EXISTS video_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL REFERENCES creator_snapshots (id) ON DELETE CASCADE,
    open_id TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    video_id TEXT NOT NULL,
    title TEXT,
    video_description TEXT,
    create_time INTEGER,
    duration INTEGER,
    view_count INTEGER,
    like_count INTEGER,
    comment_count INTEGER,
    share_count INTEGER,
    cover_image_url TEXT,
    share_url TEXT
);

CREATE INDEX IF NOT EXISTS idx_video_snapshots_snapshot
    ON video_snapshots (snapshot_id);

CREATE INDEX IF NOT EXISTS idx_video_snapshots_open_id_captured
    ON video_snapshots (open_id, captured_at DESC);

CREATE INDEX IF NOT EXISTS idx_video_snapshots_video
    ON video_snapshots (open_id, video_id, captured_at DESC);
"""


def utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class Storage:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connection() as conn:
            conn.executescript(SCHEMA)

    # ------------------------------------------------------------------ tokens
    def save_tokens(
        self,
        open_id: str,
        token_data: dict[str, Any],
        *,
        now: int | None = None,
    ) -> None:
        timestamp = int(time.time()) if now is None else int(now)
        expires_in = _int_or_none(token_data.get("expires_in")) or 86400
        refresh_expires_in = _int_or_none(token_data.get("refresh_expires_in"))
        refresh_expires_at = (
            timestamp + refresh_expires_in if refresh_expires_in is not None else None
        )

        with self._connection() as conn:
            conn.execute(
                """
                INSERT INTO oauth_tokens (
                    open_id, access_token, refresh_token, scope, token_type,
                    expires_at, refresh_expires_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(open_id) DO UPDATE SET
                    access_token = excluded.access_token,
                    refresh_token = excluded.refresh_token,
                    scope = excluded.scope,
                    token_type = excluded.token_type,
                    expires_at = excluded.expires_at,
                    refresh_expires_at = excluded.refresh_expires_at,
                    updated_at = excluded.updated_at
                """,
                (
                    open_id,
                    str(token_data.get("access_token") or ""),
                    token_data.get("refresh_token"),
                    token_data.get("scope"),
                    token_data.get("token_type"),
                    timestamp + expires_in,
                    refresh_expires_at,
                    utc_now_iso(),
                ),
            )

    def get_tokens(self, open_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM oauth_tokens WHERE open_id = ?", (open_id,)
            ).fetchone()
        return dict(row) if row else None

    # --------------------------------------------------------------- snapshots
    def save_snapshot(
        self,
        open_id: str,
        profile: dict[str, Any],
        videos: list[dict[str, Any]],
        *,
        captured_at: str | None = None,
    ) -> str:
        timestamp = captured_at or utc_now_iso()

        with self._connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO creator_snapshots (
                    open_id, captured_at, display_name, username, avatar_url,
                    bio_description, is_verified, follower_count,
                    following_count, likes_count, video_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    open_id,
                    timestamp,
                    profile.get("display_name"),
                    profile.get("username"),
                    profile.get("avatar_url"),
                    profile.get("bio_description"),
                    1 if profile.get("is_verified") else 0,
                    _int_or_none(profile.get("follower_count")),
                    _int_or_none(profile.get("following_count")),
                    _int_or_none(profile.get("likes_count")),
                    _int_or_none(profile.get("video_count")),
                ),
            )
            snapshot_id = cursor.lastrowid

            conn.executemany(
                """
                INSERT INTO video_snapshots (
                    snapshot_id, open_id, captured_at, video_id, title,
                    video_description, create_time, duration, view_count,
                    like_count, comment_count, share_count, cover_image_url,
                    share_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        snapshot_id,
                        open_id,
                        timestamp,
                        str(video.get("id") or ""),
                        video.get("title"),
                        video.get("video_description"),
                        _int_or_none(video.get("create_time")),
                        _int_or_none(video.get("duration")),
                        _int_or_none(video.get("view_count")),
                        _int_or_none(video.get("like_count")),
                        _int_or_none(video.get("comment_count")),
                        _int_or_none(video.get("share_count")),
                        video.get("cover_image_url"),
                        video.get("share_url"),
                    )
                    for video in videos
                ],
            )

        return timestamp

    def get_latest_snapshot(
        self, open_id: str
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        with self._connection() as conn:
            profile = conn.execute(
                """
                SELECT * FROM creator_snapshots
                WHERE open_id = ?
                ORDER BY captured_at DESC, id DESC
                LIMIT 1
                """,
                (open_id,),
            ).fetchone()
            if profile is None:
                return None, []

            videos = conn.execute(
                """
                SELECT * FROM video_snapshots
                WHERE snapshot_id = ?
                ORDER BY COALESCE(view_count, 0) DESC, id DESC
                """,
                (profile["id"],),
            ).fetchall()

        return dict(profile), [dict(row) for row in videos]

    def list_creator_snapshots(
        self, open_id: str, *, limit: int = 10
    ) -> list[dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT id, captured_at, follower_count, following_count,
                       likes_count, video_count
                FROM creator_snapshots
                WHERE open_id = ?
                ORDER BY captured_at DESC, id DESC
                LIMIT ?
                """,
                (open_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]
