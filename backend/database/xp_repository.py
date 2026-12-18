"""
Persistência do sistema de XP.

Responsabilidade única: SQL das tabelas `xp_events`, `xp_profile` e `xp_meta`.
Nenhuma regra de pontuação ou de nível vive aqui (isso é do XPService).

A migração é ADITIVA e IDEMPOTENTE: nunca apaga, recria nem altera tabelas
existentes. Ela:
  - cria xp_events, xp_profile e xp_meta se ainda não existirem;
  - na primeira execução, registra como "já contabilizado" (evento com 0 XP)
    o que já estava concluído antes do XP existir (tarefas concluídas e aulas
    de cursos já assistidas), para que reabrir/reconcluir esses itens não
    pague XP retroativo por engano.

`ensure_schema` é chamada pela migração central do bootstrap. `ensure_ready`
mantém compatibilidade com consumidores que solicitam inicialização sob demanda.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from backend.database.conexao import conectar, transacao

DATETIME_FMT = "%Y-%m-%d %H:%M:%S"
BASELINE_MARKER = "baseline_v1"

ACTIVITY_TASK_COMPLETED = "task_completed"
ACTIVITY_POMODORO_FOCUS = "pomodoro_focus"
ACTIVITY_COURSE_LESSON = "course_lesson"
ACTIVITY_COURSE_COMPLETED = "course_completed"  # registro durável, sempre 0 XP
ACTIVITY_ACHIEVEMENT = "achievement"            # desbloqueio permanente
ACHIEVEMENTS_MARKER = "achievements_v1"


def _now_str() -> str:
    return datetime.now().strftime(DATETIME_FMT)


def transaction():
    """Transação atômica (BEGIN IMMEDIATE) — reaproveita a de conexao.py."""
    return transacao()


# ----------------------------------------------------------------------
# Esquema / migração
# ----------------------------------------------------------------------

def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    return any(
        row["name"] == column
        for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    )


def is_ready(conn: sqlite3.Connection) -> bool:
    """True quando o esquema de XP já está completo (verificação só de leitura)."""
    if not (
        _table_exists(conn, "xp_events")
        and _table_exists(conn, "xp_profile")
        and _table_exists(conn, "xp_meta")
    ):
        return False
    if conn.execute("SELECT 1 FROM xp_profile WHERE id = 1").fetchone() is None:
        return False
    marker = conn.execute(
        "SELECT 1 FROM xp_meta WHERE key = ?", (BASELINE_MARKER,)
    ).fetchone()
    return marker is not None


def ensure_ready() -> None:
    """Garante o esquema de XP. Se já estiver pronto, só lê (não bloqueia escrita)."""
    conn = conectar()
    try:
        if is_ready(conn):
            return
    finally:
        conn.close()

    from backend.database.bootstrap import preparar_banco

    preparar_banco()


def ensure_schema(conn: sqlite3.Connection) -> None:
    """Cria o que falta. Deve rodar dentro de uma transação."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS xp_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            activity_type TEXT NOT NULL,
            source_key TEXT NOT NULL,
            source_id INTEGER,
            title TEXT,
            xp INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (activity_type, source_key)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_xp_events_created "
        "ON xp_events (created_at DESC, id DESC)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS xp_profile (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            total_xp INTEGER NOT NULL DEFAULT 0,
            level INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT
        )
        """
    )
    conn.execute(
        "INSERT OR IGNORE INTO xp_profile (id, total_xp, level, updated_at) "
        "VALUES (1, 0, 1, ?)",
        (_now_str(),),
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS xp_meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """
    )
    _baseline_existing_progress(conn)


def _baseline_existing_progress(conn: sqlite3.Connection) -> None:
    """Marca como 'já contabilizado' (0 XP) o progresso anterior ao sistema de XP.

    Roda uma única vez (controlado por xp_meta). Se a tabela `tasks` existe mas
    ainda não recebeu a coluna `xp_uid` (o tasks_db migra no próximo uso), adia
    sem marcar como concluído.
    """
    if conn.execute(
        "SELECT 1 FROM xp_meta WHERE key = ?", (BASELINE_MARKER,)
    ).fetchone():
        return

    now = _now_str()

    if _table_exists(conn, "tasks"):
        if not _column_exists(conn, "tasks", "xp_uid"):
            return
        if conn.execute(
            "SELECT 1 FROM tasks WHERE xp_uid IS NULL OR xp_uid = '' LIMIT 1"
        ).fetchone():
            return

        conn.execute(
            """
            INSERT OR IGNORE INTO xp_events
                (activity_type, source_key, source_id, title, xp, created_at)
            SELECT ?, xp_uid, id, title, 0, ?
            FROM tasks
            WHERE COALESCE(type, 'task') <> 'course'
              AND (status IN ('concluida', 'done') OR COALESCE(concluida, 0) = 1)
            """,
            (ACTIVITY_TASK_COMPLETED, now),
        )

        if _table_exists(conn, "courses"):
            rows = conn.execute(
                """
                SELECT t.id AS task_id, t.xp_uid AS uid, t.title AS title,
                       COALESCE(c.total_lessons, 0) AS total,
                       COALESCE(c.progress, 0) AS progress
                FROM tasks t
                JOIN courses c ON c.task_id = t.id
                WHERE t.type = 'course'
                """
            ).fetchall()
            for row in rows:
                total = max(0, int(row["total"]))
                progress = max(0, min(100, int(row["progress"])))
                # progress = floor(100 * aulas / total)  ->  aulas = ceil(progress*total/100)
                watched = min(total, (progress * total + 99) // 100)
                for lesson in range(1, watched + 1):
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO xp_events
                            (activity_type, source_key, source_id, title, xp, created_at)
                        VALUES (?, ?, ?, ?, 0, ?)
                        """,
                        (
                            ACTIVITY_COURSE_LESSON,
                            f"{row['uid']}:{lesson}",
                            row["task_id"],
                            f"Aula {lesson} · {row['title']}",
                            now,
                        ),
                    )

    conn.execute(
        "INSERT OR IGNORE INTO xp_meta (key, value) VALUES (?, ?)",
        (BASELINE_MARKER, now),
    )


# ----------------------------------------------------------------------
# Escrita (sempre dentro de uma transação aberta pelo chamador)
# ----------------------------------------------------------------------

def insert_event(
    conn: sqlite3.Connection,
    activity_type: str,
    source_key: str,
    xp: int,
    source_id: int | None = None,
    title: str | None = None,
) -> int | None:
    """Insere o evento. Devolve o id, ou None se já existia (UNIQUE bloqueou)."""
    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO xp_events
            (activity_type, source_key, source_id, title, xp, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (activity_type, str(source_key), source_id, title, int(xp), _now_str()),
    )
    return cursor.lastrowid if cursor.rowcount == 1 else None


def get_total_xp(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT total_xp FROM xp_profile WHERE id = 1").fetchone()
    return int(row["total_xp"]) if row else 0


def set_profile(conn: sqlite3.Connection, total_xp: int, level: int) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO xp_profile (id, total_xp, level, updated_at) "
        "VALUES (1, ?, ?, ?)",
        (int(total_xp), int(level), _now_str()),
    )


def sum_events_xp(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COALESCE(SUM(xp), 0) AS total FROM xp_events").fetchone()
    return int(row["total"] or 0)


# ----------------------------------------------------------------------
# Leitura (abre a própria conexão)
# ----------------------------------------------------------------------

def fetch_profile() -> dict:
    conn = conectar()
    try:
        row = conn.execute(
            "SELECT total_xp, level, updated_at FROM xp_profile WHERE id = 1"
        ).fetchone()
        if row is None:
            return {"total_xp": 0, "level": 1, "updated_at": None}
        return dict(row)
    finally:
        conn.close()


def fetch_recent_events(limit: int = 10) -> list[dict]:
    """Eventos recentes que realmente concederam XP (ignora os de 0 XP)."""
    conn = conectar()
    try:
        rows = conn.execute(
            """
            SELECT id, activity_type, source_id, title, xp, created_at
            FROM xp_events
            WHERE xp > 0
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Conquistas (gravadas no próprio xp_events: UNIQUE impede repetir)
# ----------------------------------------------------------------------

def achievements_active(conn: sqlite3.Connection | None = None) -> bool:
    """True depois do reconhecimento retroativo inicial."""
    own = conn is None
    conn = conn or conectar()
    try:
        return conn.execute(
            "SELECT 1 FROM xp_meta WHERE key = ?", (ACHIEVEMENTS_MARKER,)
        ).fetchone() is not None
    finally:
        if own:
            conn.close()


def mark_achievements_active(conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO xp_meta (key, value) VALUES (?, ?)",
        (ACHIEVEMENTS_MARKER, _now_str()),
    )


def backfill_completed_courses(conn: sqlite3.Connection) -> None:
    """Registra cursos já em 100% antes que a limpeza de 48h os apague."""
    if not (_table_exists(conn, "tasks") and _table_exists(conn, "courses")):
        return
    rows = conn.execute(
        """
        SELECT t.id AS task_id, t.xp_uid AS uid, t.title AS title
        FROM tasks t JOIN courses c ON c.task_id = t.id
        WHERE t.type = 'course' AND COALESCE(c.progress, 0) >= 100
              AND COALESCE(t.xp_uid, '') <> ''
        """
    ).fetchall()
    for row in rows:
        insert_event(conn, ACTIVITY_COURSE_COMPLETED, row["uid"], 0, row["task_id"], row["title"])


def fetch_metrics(conn: sqlite3.Connection) -> dict:
    """Totais usados pelas conquistas."""
    def count(activity: str) -> int:
        return int(conn.execute(
            "SELECT COUNT(*) FROM xp_events WHERE activity_type = ?", (activity,)
        ).fetchone()[0])

    minutes = 0
    if _table_exists(conn, "pomodoro"):
        minutes = int(conn.execute(
            "SELECT COALESCE(SUM(duracao_min), 0) FROM pomodoro"
        ).fetchone()[0])
    return {
        "tasks": count(ACTIVITY_TASK_COMPLETED),
        "focus_minutes": minutes,
        "courses": count(ACTIVITY_COURSE_COMPLETED),
    }


def fetch_unlocked(conn: sqlite3.Connection) -> dict[str, dict]:
    rows = conn.execute(
        "SELECT source_key, created_at, xp FROM xp_events WHERE activity_type = ?",
        (ACTIVITY_ACHIEVEMENT,),
    ).fetchall()
    return {row["source_key"]: {"unlocked_at": row["created_at"], "xp": row["xp"]} for row in rows}


def fetch_history(conn: sqlite3.Connection, activity_type: str | None, limit: int) -> list[dict]:
    where, params = "WHERE xp > 0", []
    if activity_type:
        where += " AND activity_type = ?"
        params.append(activity_type)
    rows = conn.execute(
        f"""
        SELECT id, activity_type, source_id, title, xp, created_at FROM xp_events
        {where} ORDER BY created_at DESC, id DESC LIMIT ?
        """,
        (*params, int(limit)),
    ).fetchall()
    return [dict(row) for row in rows]


def sum_xp_since(conn: sqlite3.Connection, since: str) -> int:
    return int(conn.execute(
        "SELECT COALESCE(SUM(xp), 0) FROM xp_events WHERE created_at >= ?", (since,)
    ).fetchone()[0])


def fetch_xp_timeline(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    rows = conn.execute("SELECT created_at, xp FROM xp_events WHERE xp > 0 ORDER BY id").fetchall()
    return [(row["created_at"], int(row["xp"])) for row in rows]