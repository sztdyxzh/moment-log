from __future__ import annotations

import sqlite3
from pathlib import Path

from moment_log.models import Entry, MapPoint, MediaItem, TimelineBucket, TimelineMonthBucket


class MomentStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS entries (
                    entry_id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    timezone TEXT NOT NULL,
                    place_name TEXT,
                    latitude REAL,
                    longitude REAL,
                    source_device TEXT NOT NULL,
                    visibility TEXT NOT NULL,
                    sync_state TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    deleted_at TEXT
                );

                CREATE TABLE IF NOT EXISTS media_items (
                    media_id TEXT PRIMARY KEY,
                    entry_id TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    storage_path TEXT NOT NULL,
                    thumbnail_path TEXT,
                    mime_type TEXT,
                    size_bytes INTEGER NOT NULL,
                    width INTEGER,
                    height INTEGER,
                    duration_sec REAL,
                    FOREIGN KEY(entry_id) REFERENCES entries(entry_id) ON DELETE CASCADE
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS entry_search USING fts5(
                    entry_id UNINDEXED,
                    search_text
                );

                CREATE INDEX IF NOT EXISTS idx_entries_captured_at ON entries(captured_at DESC);
                CREATE INDEX IF NOT EXISTS idx_entries_captured_day ON entries(date(captured_at));
                CREATE INDEX IF NOT EXISTS idx_entries_captured_month ON entries(substr(date(captured_at), 1, 7));
                CREATE INDEX IF NOT EXISTS idx_entries_place_name ON entries(place_name);
                CREATE INDEX IF NOT EXISTS idx_media_entry_id ON media_items(entry_id);
                CREATE INDEX IF NOT EXISTS idx_media_type ON media_items(media_type);
                """
            )
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(entries)").fetchall()}
            if "deleted_at" not in columns:
                conn.execute("ALTER TABLE entries ADD COLUMN deleted_at TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_deleted_at ON entries(deleted_at)")
            media_columns = {row["name"] for row in conn.execute("PRAGMA table_info(media_items)").fetchall()}
            if "position" not in media_columns:
                conn.execute("ALTER TABLE media_items ADD COLUMN position INTEGER NOT NULL DEFAULT 0")

    def insert_entry(self, entry: Entry) -> None:
        self.initialize()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO entries (
                        entry_id, text, created_at, captured_at, timezone, place_name,
                        latitude, longitude, source_device, visibility, sync_state,
                        user_id, device_id, deleted_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.entry_id,
                        entry.text,
                        entry.created_at,
                        entry.captured_at,
                        entry.timezone,
                        entry.place_name,
                        entry.latitude,
                        entry.longitude,
                        entry.source_device,
                        entry.visibility,
                        entry.sync_state,
                        entry.user_id,
                        entry.device_id,
                        entry.deleted_at,
                    ),
                )
                conn.executemany(
                    """
                    INSERT INTO media_items (
                        media_id, entry_id, media_type, file_name, storage_path, thumbnail_path,
                        mime_type, size_bytes, width, height, duration_sec, position
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            media.media_id,
                            media.entry_id,
                            media.media_type,
                            media.file_name,
                            media.storage_path,
                            media.thumbnail_path,
                            media.mime_type,
                            media.size_bytes,
                            media.width,
                            media.height,
                            media.duration_sec,
                            media.position,
                        )
                        for media in entry.media_items
                    ],
                )
                conn.execute("DELETE FROM entry_search WHERE entry_id = ?", (entry.entry_id,))
                conn.execute(
                    "INSERT INTO entry_search (entry_id, search_text) VALUES (?, ?)",
                    (entry.entry_id, " ".join(part for part in [entry.text, entry.place_name or ""] if part).strip()),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def update_entry(
        self,
        entry_id: str,
        text: str,
        place_name: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        captured_at: str | None = None,
        source_device: str | None = None,
    ) -> bool:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM entries WHERE entry_id = ? AND deleted_at IS NULL",
                (entry_id,),
            ).fetchone()
            if not row:
                return False
            updates: dict[str, object] = {"text": text}
            if place_name is not None:
                updates["place_name"] = place_name
            if latitude is not None:
                updates["latitude"] = latitude
            if longitude is not None:
                updates["longitude"] = longitude
            if captured_at is not None:
                updates["captured_at"] = captured_at
            if source_device is not None:
                updates["source_device"] = source_device
            set_clauses = [f"{col} = ?" for col in updates]
            values = list(updates.values())
            values.append(entry_id)
            conn.execute(
                f"UPDATE entries SET {', '.join(set_clauses)} WHERE entry_id = ?",
                values,
            )
            conn.execute("DELETE FROM entry_search WHERE entry_id = ?", (entry_id,))
            conn.execute(
                "INSERT INTO entry_search (entry_id, search_text) VALUES (?, ?)",
                (entry_id, " ".join(part for part in [text, place_name or ""] if part).strip()),
            )
        return True

    def counts(self) -> tuple[int, int]:
        self.initialize()
        with self.connect() as conn:
            entries = conn.execute("SELECT COUNT(*) FROM entries WHERE deleted_at IS NULL").fetchone()[0]
            media = conn.execute(
                """
                SELECT COUNT(*)
                FROM media_items m
                JOIN entries e ON e.entry_id = m.entry_id
                WHERE e.deleted_at IS NULL
                """
            ).fetchone()[0]
        return int(entries), int(media)

    def count_entries(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        place: str = "",
        media_type: str = "all",
        deleted_mode: str = "active",
    ) -> int:
        self.initialize()
        sql = ["SELECT COUNT(*) AS total FROM entries e"]
        params: list[object] = []
        where: list[str] = []
        self._append_deleted_filter(where, deleted_mode)
        if query.strip():
            tokens = [token for token in query.strip().split() if token]
            token_clauses = ["(e.text LIKE ? OR COALESCE(e.place_name, '') LIKE ?)" for _ in tokens]
            where.append(
                """
                (
                    ({token_clause_sql})
                    OR e.entry_id IN (
                        SELECT entry_id
                        FROM entry_search
                        WHERE entry_search MATCH ?
                    )
                )
                """.strip().format(token_clause_sql=" AND ".join(token_clauses) if token_clauses else "1 = 1")
            )
            for token in tokens:
                params.extend([f"%{token}%", f"%{token}%"])
            params.append(self._fts_query(query))
        if date_from:
            where.append("date(e.captured_at) >= date(?)")
            params.append(date_from)
        if date_to:
            where.append("date(e.captured_at) <= date(?)")
            params.append(date_to)
        if place.strip():
            if place.strip() == "未命名地点":
                where.append("(COALESCE(e.place_name, '') LIKE ? OR e.place_name IS NULL)")
            else:
                where.append("COALESCE(e.place_name, '') LIKE ?")
            params.append(f"%{place.strip()}%")
        if media_type == "text_only":
            where.append("NOT EXISTS (SELECT 1 FROM media_items m WHERE m.entry_id = e.entry_id)")
        elif media_type in {"image", "video"}:
            where.append("EXISTS (SELECT 1 FROM media_items m WHERE m.entry_id = e.entry_id AND m.media_type = ?)")
            params.append(media_type)
        if where:
            sql.append("WHERE " + " AND ".join(where))
        with self.connect() as conn:
            row = conn.execute("\n".join(sql), params).fetchone()
        return int(row["total"])

    def get_entry(self, entry_id: str) -> Entry | None:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM entries WHERE entry_id = ?", (entry_id,)).fetchone()
        if not row:
            return None
        return self._rows_to_entries([row])[0]

    def list_entries(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        place: str = "",
        media_type: str = "all",
        limit: int = 100,
        offset: int = 0,
        deleted_mode: str = "active",
    ) -> list[Entry]:
        self.initialize()
        sql = ["SELECT e.* FROM entries e"]
        params: list[object] = []
        where: list[str] = []
        self._append_deleted_filter(where, deleted_mode)
        if query.strip():
            tokens = [token for token in query.strip().split() if token]
            token_clauses = ["(e.text LIKE ? OR COALESCE(e.place_name, '') LIKE ?)" for _ in tokens]
            where.append(
                """
                (
                    ({token_clause_sql})
                    OR e.entry_id IN (
                        SELECT entry_id
                        FROM entry_search
                        WHERE entry_search MATCH ?
                    )
                )
                """.strip().format(token_clause_sql=" AND ".join(token_clauses) if token_clauses else "1 = 1")
            )
            for token in tokens:
                params.extend([f"%{token}%", f"%{token}%"])
            params.append(self._fts_query(query))
        if date_from:
            where.append("date(e.captured_at) >= date(?)")
            params.append(date_from)
        if date_to:
            where.append("date(e.captured_at) <= date(?)")
            params.append(date_to)
        if place.strip():
            if place.strip() == "未命名地点":
                where.append("(COALESCE(e.place_name, '') LIKE ? OR e.place_name IS NULL)")
            else:
                where.append("COALESCE(e.place_name, '') LIKE ?")
            params.append(f"%{place.strip()}%")
        if media_type == "text_only":
            where.append("NOT EXISTS (SELECT 1 FROM media_items m WHERE m.entry_id = e.entry_id)")
        elif media_type in {"image", "video"}:
            where.append("EXISTS (SELECT 1 FROM media_items m WHERE m.entry_id = e.entry_id AND m.media_type = ?)")
            params.append(media_type)
        if where:
            sql.append("WHERE " + " AND ".join(where))
        sql.append("ORDER BY e.captured_at DESC, e.created_at DESC")
        sql.append("LIMIT ?")
        sql.append("OFFSET ?")
        params.append(limit)
        params.append(offset)
        with self.connect() as conn:
            rows = conn.execute("\n".join(sql), params).fetchall()
        return self._rows_to_entries(rows)

    def timeline(self) -> list[TimelineBucket]:
        self.initialize()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    date(e.captured_at) AS day,
                    COUNT(DISTINCT e.entry_id) AS entry_count,
                    SUM(CASE WHEN m.media_type = 'image' THEN 1 ELSE 0 END) AS image_count,
                    SUM(CASE WHEN m.media_type = 'video' THEN 1 ELSE 0 END) AS video_count
                FROM entries e
                LEFT JOIN media_items m ON m.entry_id = e.entry_id
                WHERE e.deleted_at IS NULL
                GROUP BY date(e.captured_at)
                ORDER BY day DESC
                """
            ).fetchall()
        return [
            TimelineBucket(
                day=row["day"],
                entry_count=int(row["entry_count"]),
                image_count=int(row["image_count"] or 0),
                video_count=int(row["video_count"] or 0),
            )
            for row in rows
        ]

    def timeline_months(self, limit: int = 24, offset: int = 0) -> list[TimelineMonthBucket]:
        self.initialize()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    substr(date(e.captured_at), 1, 7) AS month,
                    COUNT(DISTINCT date(e.captured_at)) AS active_days,
                    COUNT(DISTINCT e.entry_id) AS entry_count,
                    SUM(CASE WHEN m.media_type = 'image' THEN 1 ELSE 0 END) AS image_count,
                    SUM(CASE WHEN m.media_type = 'video' THEN 1 ELSE 0 END) AS video_count
                FROM entries e
                LEFT JOIN media_items m ON m.entry_id = e.entry_id
                WHERE e.deleted_at IS NULL
                GROUP BY substr(date(e.captured_at), 1, 7)
                ORDER BY month DESC
                LIMIT ?
                OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [
            TimelineMonthBucket(
                month=row["month"],
                active_days=int(row["active_days"]),
                entry_count=int(row["entry_count"]),
                image_count=int(row["image_count"] or 0),
                video_count=int(row["video_count"] or 0),
            )
            for row in rows
        ]

    def count_timeline_months(self) -> int:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total
                FROM (
                    SELECT substr(date(captured_at), 1, 7) AS month
                    FROM entries
                    WHERE deleted_at IS NULL
                    GROUP BY month
                )
                """
            ).fetchone()
        return int(row["total"])

    def list_timeline_days(self, month: str, limit: int = 31, offset: int = 0) -> list[TimelineBucket]:
        self.initialize()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    date(e.captured_at) AS day,
                    COUNT(DISTINCT e.entry_id) AS entry_count,
                    SUM(CASE WHEN m.media_type = 'image' THEN 1 ELSE 0 END) AS image_count,
                    SUM(CASE WHEN m.media_type = 'video' THEN 1 ELSE 0 END) AS video_count
                FROM entries e
                LEFT JOIN media_items m ON m.entry_id = e.entry_id
                WHERE substr(date(e.captured_at), 1, 7) = ?
                  AND e.deleted_at IS NULL
                GROUP BY date(e.captured_at)
                ORDER BY day DESC
                LIMIT ?
                OFFSET ?
                """,
                (month, limit, offset),
            ).fetchall()
        return [
            TimelineBucket(
                day=row["day"],
                entry_count=int(row["entry_count"]),
                image_count=int(row["image_count"] or 0),
                video_count=int(row["video_count"] or 0),
            )
            for row in rows
        ]

    def count_timeline_days(self, month: str) -> int:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total
                FROM (
                    SELECT date(captured_at) AS day
                    FROM entries
                    WHERE substr(date(captured_at), 1, 7) = ?
                      AND deleted_at IS NULL
                    GROUP BY day
                )
                """,
                (month,),
            ).fetchone()
        return int(row["total"])

    def get_timeline_day_bucket(self, day: str) -> TimelineBucket | None:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT
                    date(e.captured_at) AS day,
                    COUNT(DISTINCT e.entry_id) AS entry_count,
                    SUM(CASE WHEN m.media_type = 'image' THEN 1 ELSE 0 END) AS image_count,
                    SUM(CASE WHEN m.media_type = 'video' THEN 1 ELSE 0 END) AS video_count
                FROM entries e
                LEFT JOIN media_items m ON m.entry_id = e.entry_id
                WHERE date(e.captured_at) = date(?)
                  AND e.deleted_at IS NULL
                GROUP BY date(e.captured_at)
                """,
                (day,),
            ).fetchone()
        if not row:
            return None
        return TimelineBucket(
            day=row["day"],
            entry_count=int(row["entry_count"]),
            image_count=int(row["image_count"] or 0),
            video_count=int(row["video_count"] or 0),
        )

    def adjacent_entry_ids(self, entry_id: str, deleted_mode: str = "active") -> tuple[str | None, str | None]:
        self.initialize()
        deleted_where = {
            "deleted": "deleted_at IS NOT NULL",
            "all": "1 = 1",
            "active": "deleted_at IS NULL",
        }.get(deleted_mode, "deleted_at IS NULL")
        with self.connect() as conn:
            row = conn.execute(
                f"""
                WITH ordered AS (
                    SELECT
                        entry_id,
                        LAG(entry_id) OVER (ORDER BY captured_at DESC, created_at DESC) AS newer_id,
                        LEAD(entry_id) OVER (ORDER BY captured_at DESC, created_at DESC) AS older_id
                    FROM entries
                    WHERE {deleted_where}
                )
                SELECT newer_id, older_id
                FROM ordered
                WHERE entry_id = ?
                """,
                (entry_id,),
            ).fetchone()
        if not row:
            return None, None
        return row["newer_id"], row["older_id"]

    def map_points(self) -> list[MapPoint]:
        return self.list_map_points()

    def count_map_points(self, search: str = "") -> int:
        self.initialize()
        sql = [
            """
            SELECT COUNT(*) AS total
            FROM (
                SELECT COALESCE(place_name, '未命名地点') AS place_name, latitude, longitude
                FROM entries
                WHERE latitude IS NOT NULL AND longitude IS NOT NULL
                  AND deleted_at IS NULL
            """
        ]
        params: list[object] = []
        if search.strip():
            sql.append("AND COALESCE(place_name, '未命名地点') LIKE ?")
            params.append(f"%{search.strip()}%")
        sql.append("GROUP BY place_name, latitude, longitude)")
        with self.connect() as conn:
            row = conn.execute("\n".join(sql), params).fetchone()
        return int(row["total"])

    def list_map_points(self, search: str = "", limit: int = 100, offset: int = 0) -> list[MapPoint]:
        self.initialize()
        sql = [
            """
            SELECT
                COALESCE(place_name, '未命名地点') AS place_name,
                latitude,
                longitude,
                COUNT(*) AS entry_count
            FROM entries
            WHERE latitude IS NOT NULL AND longitude IS NOT NULL
              AND deleted_at IS NULL
            """
        ]
        params: list[object] = []
        if search.strip():
            sql.append("AND COALESCE(place_name, '未命名地点') LIKE ?")
            params.append(f"%{search.strip()}%")
        sql.append("GROUP BY place_name, latitude, longitude")
        sql.append("ORDER BY entry_count DESC, place_name ASC")
        sql.append("LIMIT ?")
        sql.append("OFFSET ?")
        params.extend([limit, offset])
        with self.connect() as conn:
            rows = conn.execute("\n".join(sql), params).fetchall()
        return [
            MapPoint(
                place_name=row["place_name"],
                latitude=float(row["latitude"]),
                longitude=float(row["longitude"]),
                entry_count=int(row["entry_count"]),
            )
            for row in rows
        ]

    def soft_delete_entry(self, entry_id: str, deleted_at: str) -> bool:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM entries WHERE entry_id = ? AND deleted_at IS NULL",
                (entry_id,),
            ).fetchone()
            if not row:
                return False
            conn.execute("UPDATE entries SET deleted_at = ? WHERE entry_id = ?", (deleted_at, entry_id))
        return True

    def restore_entry(self, entry_id: str) -> bool:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM entries WHERE entry_id = ? AND deleted_at IS NOT NULL",
                (entry_id,),
            ).fetchone()
            if not row:
                return False
            conn.execute("UPDATE entries SET deleted_at = NULL WHERE entry_id = ?", (entry_id,))
        return True

    def purge_entry(self, entry_id: str) -> bool:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute("SELECT 1 FROM entries WHERE entry_id = ?", (entry_id,)).fetchone()
            if not row:
                return False
            conn.execute("DELETE FROM media_items WHERE entry_id = ?", (entry_id,))
            conn.execute("DELETE FROM entry_search WHERE entry_id = ?", (entry_id,))
            conn.execute("DELETE FROM entries WHERE entry_id = ?", (entry_id,))
        return True

    def insert_media_item(self, media: MediaItem) -> None:
        self.initialize()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO media_items (
                    media_id, entry_id, media_type, file_name, storage_path, thumbnail_path,
                    mime_type, size_bytes, width, height, duration_sec, position
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    media.media_id,
                    media.entry_id,
                    media.media_type,
                    media.file_name,
                    media.storage_path,
                    media.thumbnail_path,
                    media.mime_type,
                    media.size_bytes,
                    media.width,
                    media.height,
                    media.duration_sec,
                    media.position,
                ),
            )

    def delete_media_item(self, media_id: str) -> MediaItem | None:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM media_items WHERE media_id = ?", (media_id,)
            ).fetchone()
            if not row:
                return None
            conn.execute("DELETE FROM media_items WHERE media_id = ?", (media_id,))
        return MediaItem(
            media_id=row["media_id"],
            entry_id=row["entry_id"],
            media_type=row["media_type"],
            file_name=row["file_name"],
            storage_path=row["storage_path"],
            thumbnail_path=row["thumbnail_path"],
            mime_type=row["mime_type"],
            size_bytes=int(row["size_bytes"]),
            width=row["width"],
            height=row["height"],
            duration_sec=row["duration_sec"],
            position=int(row["position"]),
        )

    def get_media_item(self, media_id: str) -> MediaItem | None:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM media_items WHERE media_id = ?", (media_id,)
            ).fetchone()
        if not row:
            return None
        return MediaItem(
            media_id=row["media_id"],
            entry_id=row["entry_id"],
            media_type=row["media_type"],
            file_name=row["file_name"],
            storage_path=row["storage_path"],
            thumbnail_path=row["thumbnail_path"],
            mime_type=row["mime_type"],
            size_bytes=int(row["size_bytes"]),
            width=row["width"],
            height=row["height"],
            duration_sec=row["duration_sec"],
            position=int(row["position"]),
        )

    def next_media_position(self, entry_id: str) -> int:
        self.initialize()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(position), -1) AS max_pos FROM media_items WHERE entry_id = ?",
                (entry_id,),
            ).fetchone()
        return int(row["max_pos"]) + 1

    def swap_media_positions(self, media_id_a: str, media_id_b: str) -> bool:
        self.initialize()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row_a = conn.execute(
                    "SELECT position FROM media_items WHERE media_id = ?", (media_id_a,)
                ).fetchone()
                row_b = conn.execute(
                    "SELECT position FROM media_items WHERE media_id = ?", (media_id_b,)
                ).fetchone()
                if not row_a or not row_b:
                    conn.execute("ROLLBACK")
                    return False
                conn.execute(
                    "UPDATE media_items SET position = ? WHERE media_id = ?",
                    (row_b["position"], media_id_a),
                )
                conn.execute(
                    "UPDATE media_items SET position = ? WHERE media_id = ?",
                    (row_a["position"], media_id_b),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return True

    def _rows_to_entries(self, rows: list[sqlite3.Row]) -> list[Entry]:
        if not rows:
            return []
        entry_ids = [row["entry_id"] for row in rows]
        placeholders = ",".join("?" for _ in entry_ids)
        with self.connect() as conn:
            media_rows = conn.execute(
                f"SELECT * FROM media_items WHERE entry_id IN ({placeholders}) ORDER BY position ASC, file_name ASC",
                entry_ids,
            ).fetchall()
        media_by_entry: dict[str, list[MediaItem]] = {entry_id: [] for entry_id in entry_ids}
        for row in media_rows:
            media_by_entry[row["entry_id"]].append(
                MediaItem(
                    media_id=row["media_id"],
                    entry_id=row["entry_id"],
                    media_type=row["media_type"],
                    file_name=row["file_name"],
                    storage_path=row["storage_path"],
                    thumbnail_path=row["thumbnail_path"],
                    mime_type=row["mime_type"],
                    size_bytes=int(row["size_bytes"]),
                    width=row["width"],
                    height=row["height"],
                    duration_sec=row["duration_sec"],
                    position=int(row["position"]),
                )
            )
        return [
            Entry(
                entry_id=row["entry_id"],
                text=row["text"],
                created_at=row["created_at"],
                captured_at=row["captured_at"],
                timezone=row["timezone"],
                place_name=row["place_name"],
                latitude=row["latitude"],
                longitude=row["longitude"],
                source_device=row["source_device"],
                visibility=row["visibility"],
                sync_state=row["sync_state"],
                user_id=row["user_id"],
                device_id=row["device_id"],
                deleted_at=row["deleted_at"],
                media_items=media_by_entry.get(row["entry_id"], []),
            )
            for row in rows
        ]

    def _fts_query(self, raw: str) -> str:
        tokens = [token.strip() for token in raw.replace("\"", " ").split() if token.strip()]
        return " AND ".join(tokens) if tokens else raw.strip()

    def _append_deleted_filter(self, where: list[str], deleted_mode: str) -> None:
        if deleted_mode == "deleted":
            where.append("e.deleted_at IS NOT NULL")
        elif deleted_mode == "all":
            return
        else:
            where.append("e.deleted_at IS NULL")
