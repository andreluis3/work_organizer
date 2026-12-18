"""
Persistência dos eventos da Agenda (tabela `events`).

Só SQL: sem regra de negócio e sem Qt. A tabela é criada pela migração v2 do
bootstrap (aditiva: não toca em nenhuma tabela existente).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from backend.database.conexao import conectar

DATETIME_FMT = "%Y-%m-%d %H:%M:%S"


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            start_at TEXT NOT NULL,
            end_at TEXT NOT NULL,
            description TEXT DEFAULT '',
            priority TEXT DEFAULT 'Média',
            category TEXT DEFAULT 'Geral',
            color TEXT DEFAULT '#00FFFF',
            recurring INTEGER DEFAULT 0
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_start ON events (start_at)")


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "start": datetime.strptime(row["start_at"], DATETIME_FMT),
        "end": datetime.strptime(row["end_at"], DATETIME_FMT),
        "description": row["description"] or "",
        "priority": row["priority"] or "Média",
        "category": row["category"] or "Geral",
        "color": row["color"] or "#00FFFF",
        "recurring": bool(row["recurring"]),
    }


class AgendaRepository:
    def _connect(self) -> sqlite3.Connection:
        conn = conectar()
        conn.row_factory = sqlite3.Row
        return conn

    def list_all(self) -> list[dict]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM events ORDER BY start_at, id").fetchall()
            return [_row_to_dict(row) for row in rows]
        finally:
            conn.close()

    def insert(self, event: dict) -> int:
        conn = self._connect()
        try:
            cursor = conn.execute(
                """
                INSERT INTO events (title, start_at, end_at, description, priority,
                                    category, color, recurring)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event["title"],
                    event["start"].strftime(DATETIME_FMT),
                    event["end"].strftime(DATETIME_FMT),
                    event.get("description", ""),
                    event.get("priority", "Média"),
                    event.get("category", "Geral"),
                    event.get("color", "#00FFFF"),
                    int(bool(event.get("recurring"))),
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)
        finally:
            conn.close()

    def delete(self, event_id: int) -> None:
        conn = self._connect()
        try:
            conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            conn.commit()
        finally:
            conn.close()

    def list_upcoming(self, now: datetime, limit: int = 3) -> list[dict]:
        """Eventos em andamento ou futuros, do mais próximo para o mais distante."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM events WHERE end_at >= ? ORDER BY start_at, id LIMIT ?",
                (now.strftime(DATETIME_FMT), int(limit)),
            ).fetchall()
            return [_row_to_dict(row) for row in rows]
        finally:
            conn.close()