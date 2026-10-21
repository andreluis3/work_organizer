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
REAL_DB_SAMPLE = PROJECT_ROOT / "organizador.db"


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
        """Copia o organizador.db do projeto para o banco temporário."""
        if not REAL_DB_SAMPLE.exists():
            self.skipTest("organizador.db não encontrado na raiz do projeto.")
        alvo = Path(destino) if destino else self.db_path
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REAL_DB_SAMPLE, alvo)
        return alvo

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