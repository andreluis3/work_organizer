"""
Infraestrutura compartilhada pelos testes.

TempDatabaseTestCase aponta o aplicativo para um banco temporário (via a
variável WORK_ORGANIZER_DB) para que NENHUM teste toque no organizador.db real.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.database.bootstrap import ENV_PERMITIR_BANCO_NOVO
from backend.database.conexao import ENV_DB_PATH

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Esquema legado (user_version 0), sem dados pessoais. Os testes de migração e
# backup partem dele, e não do organizador.db real, que muda a cada uso do app.
LEGACY_SCHEMA = """
CREATE TABLE courses (id INTEGER PRIMARY KEY, task_id INTEGER, current_lesson TEXT,
    total_lessons INTEGER, progress INTEGER);
CREATE TABLE history (id INTEGER PRIMARY KEY, task_id INTEGER, title TEXT, completed_at TEXT);
CREATE TABLE metas (id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT NOT NULL, descricao TEXT,
    horas_objetivo INTEGER, horas_concluidas INTEGER DEFAULT 0, data_inicio DATE, data_fim DATE);
CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT NOT NULL, conteudo TEXT,
    data_criacao DATETIME DEFAULT CURRENT_TIMESTAMP, data_atualizacao DATETIME);
CREATE TABLE pomodoro (id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa_id INTEGER,
    inicio TIMESTAMP NOT NULL, fim TIMESTAMP NOT NULL, duracao_min INTEGER NOT NULL,
    observacao TEXT, FOREIGN KEY (tarefa_id) REFERENCES tarefas(id));
CREATE TABLE progresso_usuario (id INTEGER PRIMARY KEY AUTOINCREMENT, data DATE,
    minutos_foco INTEGER DEFAULT 0, ciclos_completos INTEGER DEFAULT 0, xp INTEGER DEFAULT 0);
CREATE TABLE subtasks (id INTEGER PRIMARY KEY, task_id INTEGER, description TEXT, completed INTEGER);
CREATE TABLE tarefas (id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT NOT NULL, descricao TEXT,
    data_inicio DATE, data_fim DATE, status TEXT DEFAULT 'pendente', prioridade INTEGER DEFAULT 3,
    criada_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT, type TEXT, status TEXT,
    created_at TEXT, updated_at TEXT, prioridade INTEGER DEFAULT 1, concluida INTEGER DEFAULT 0,
    xp_uid TEXT);
CREATE TABLE xp_events (id INTEGER PRIMARY KEY AUTOINCREMENT, activity_type TEXT NOT NULL,
    source_key TEXT NOT NULL, source_id INTEGER, title TEXT, xp INTEGER NOT NULL,
    created_at TEXT NOT NULL, UNIQUE (activity_type, source_key));
CREATE TABLE xp_meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE xp_profile (id INTEGER PRIMARY KEY CHECK (id = 1), total_xp INTEGER NOT NULL DEFAULT 0,
    level INTEGER NOT NULL DEFAULT 1, updated_at TEXT);
CREATE INDEX idx_notes_titulo ON notes(titulo);
CREATE UNIQUE INDEX idx_tasks_xp_uid ON tasks (xp_uid);
"""


def build_legacy_db(path: Path) -> Path:
    """Cria um banco legado (v0) com poucos dados fictícios."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(LEGACY_SCHEMA)
        conn.execute("INSERT INTO tasks VALUES (1, 'Tarefa de exemplo', 'task', 'pendente', "
                     "'2026-01-01 09:00:00', '2026-01-01 09:00:00', 1, 0, 'uid-exemplo-1')")
        conn.execute("INSERT INTO tasks VALUES (2, 'Curso de exemplo', 'course', 'pendente', "
                     "'2026-01-01 09:00:00', '2026-01-01 09:00:00', 1, 0, 'uid-exemplo-2')")
        conn.execute("INSERT INTO xp_events (activity_type, source_key, source_id, title, xp, created_at) "
                     "VALUES ('task_completed', 'uid-antigo', 9, 'Tarefa antiga', 0, '2026-01-01 08:00:00')")
        conn.execute("INSERT INTO xp_profile VALUES (1, 0, 1, '2026-01-01 08:00:00')")
        conn.execute("INSERT INTO xp_meta VALUES ('baseline_v1', '2026-01-01 08:00:00')")
        conn.execute("INSERT INTO courses VALUES (1, 2, 'Aula 3', 10, 30)")
        conn.execute("INSERT INTO subtasks VALUES (1, 1, 'Passo de exemplo', 0)")
        conn.execute("INSERT INTO history VALUES (1, 9, 'Tarefa antiga', '2025-12-01 10:00:00')")
        conn.execute("INSERT INTO notes (titulo, conteudo) VALUES ('Nota', 'Texto de exemplo')")
        for minutes, obs in ((25, "Focus session completa"), (10, "Focus session parcial")):
            conn.execute(
                "INSERT INTO pomodoro (tarefa_id, inicio, fim, duracao_min, observacao) "
                "VALUES (1, '2026-01-01 10:00:00', '2026-01-01 10:25:00', ?, ?)", (minutes, obs))
        conn.commit()
    finally:
        conn.close()
    return path


class TempDatabaseTestCase(unittest.TestCase):
    """Cada teste roda com um banco próprio, em uma pasta temporária."""

    def setUp(self) -> None:
        super().setUp()

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_dir = Path(tmp.name).resolve()
        self.db_path = self.tmp_dir / "organizador.db"

        env = mock.patch.dict(os.environ, {ENV_DB_PATH: str(self.db_path)})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(ENV_PERMITIR_BANCO_NOVO, None)

    def copy_real_db(self, destino: Path | None = None) -> Path:
        """Cria um banco legado fictício no lugar do banco temporário.

        O nome vem de quando os testes copiavam o organizador.db real; agora
        nada do banco real é lido.
        """
        return build_legacy_db(Path(destino) if destino else self.db_path)

    @staticmethod
    def table_names(db_path: Path) -> set[str]:
        conn = sqlite3.connect(db_path)
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
            return {row[0] for row in rows}
        finally:
            conn.close()

    @staticmethod
    def row_counts(db_path: Path, tables: set[str] | None = None) -> dict[str, int]:
        """Quantidade de linhas por tabela (ignora tabelas internas do SQLite)."""
        conn = sqlite3.connect(db_path)
        try:
            names = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                )
            ]
            if tables is not None:
                names = [name for name in names if name in tables]
            return {
                name: conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                for name in names
            }
        finally:
            conn.close()