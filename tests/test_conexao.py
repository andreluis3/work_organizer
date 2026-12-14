from __future__ import annotations

import os
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

from backend.database import conexao
from backend.database.conexao import (
    BASE_DIR,
    DB_FILENAME,
    ENV_DB_PATH,
    conectar,
    esta_empacotado,
    get_db_path,
    transacao,
)
from tests.support import PROJECT_ROOT, TempDatabaseTestCase


class GetDbPathTests(unittest.TestCase):
    def _sem_variavel(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(ENV_DB_PATH, None)

    def test_variavel_de_ambiente_tem_prioridade(self):
        with mock.patch.dict(os.environ, {ENV_DB_PATH: "/tmp/qualquer/teste.db"}):
            self.assertEqual(get_db_path(), Path("/tmp/qualquer/teste.db").resolve())

    def test_desenvolvimento_usa_a_raiz_do_projeto(self):
        self._sem_variavel()
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertFalse(esta_empacotado())
            self.assertEqual(get_db_path(), BASE_DIR / DB_FILENAME)
            self.assertEqual(get_db_path(), PROJECT_ROOT / "organizador.db")

    def test_empacotado_usa_a_pasta_do_executavel(self):
        self._sem_variavel()
        exe = Path("/opt/WorkOrganizer/WorkOrganizer.exe")
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe)):
            self.assertTrue(esta_empacotado())
            self.assertEqual(get_db_path(), exe.resolve().parent / DB_FILENAME)

    def test_variavel_vence_o_modo_empacotado(self):
        exe = Path("/opt/WorkOrganizer/WorkOrganizer.exe")
        with mock.patch.dict(os.environ, {ENV_DB_PATH: "/tmp/outro/x.db"}), \
                mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", str(exe)):
            self.assertEqual(get_db_path(), Path("/tmp/outro/x.db").resolve())

    def test_db_path_do_modulo_continua_existindo(self):
        self.assertIsInstance(conexao.DB_PATH, Path)


class ConectarTests(TempDatabaseTestCase):
    def test_conectar_usa_o_banco_da_variavel_de_ambiente(self):
        conn = conectar()
        try:
            conn.execute("CREATE TABLE t (id INTEGER)")
            conn.commit()
        finally:
            conn.close()
        self.assertTrue(self.db_path.exists())
        self.assertIn("t", self.table_names(self.db_path))

    def test_conectar_acessa_colunas_por_nome(self):
        conn = conectar()
        try:
            row = conn.execute("SELECT 7 AS valor").fetchone()
            self.assertEqual(row["valor"], 7)
        finally:
            conn.close()

    def test_foreign_keys_habilitadas_em_toda_conexao(self):
        conn = conectar()
        try:
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            conn.executescript(
                "CREATE TABLE parent (id INTEGER PRIMARY KEY);"
                "CREATE TABLE child (parent_id INTEGER REFERENCES parent(id));"
            )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO child (parent_id) VALUES (42)")
        finally:
            conn.close()


class TransacaoTests(TempDatabaseTestCase):
    def setUp(self):
        super().setUp()
        conn = conectar()
        try:
            conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, nome TEXT)")
            conn.commit()
        finally:
            conn.close()

    def _contar(self) -> int:
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute("SELECT COUNT(*) FROM t").fetchone()[0]
        finally:
            conn.close()

    def test_commit_ao_sair_do_bloco(self):
        with transacao() as conn:
            conn.execute("INSERT INTO t (nome) VALUES ('a')")
            conn.execute("INSERT INTO t (nome) VALUES ('b')")
        self.assertEqual(self._contar(), 2)

    def test_rollback_desfaz_todas_as_instrucoes(self):
        with self.assertRaises(ValueError):
            with transacao() as conn:
                conn.execute("INSERT INTO t (nome) VALUES ('a')")
                conn.execute("INSERT INTO t (nome) VALUES ('b')")
                raise ValueError("falha no meio")
        self.assertEqual(self._contar(), 0)

    def test_erro_de_sql_tambem_desfaz_tudo(self):
        with self.assertRaises(sqlite3.OperationalError):
            with transacao() as conn:
                conn.execute("INSERT INTO t (nome) VALUES ('a')")
                conn.execute("INSERT INTO tabela_que_nao_existe VALUES (1)")
        self.assertEqual(self._contar(), 0)

    def test_dados_confirmados_sobrevivem_a_uma_transacao_posterior_que_falha(self):
        with transacao() as conn:
            conn.execute("INSERT INTO t (nome) VALUES ('fica')")
        with self.assertRaises(RuntimeError):
            with transacao() as conn:
                conn.execute("INSERT INTO t (nome) VALUES ('some')")
                raise RuntimeError("falha")
        self.assertEqual(self._contar(), 1)

    def test_conexao_e_fechada_ao_final(self):
        with transacao() as conn:
            conn.execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_conexao_e_fechada_mesmo_com_erro(self):
        capturada = {}
        with self.assertRaises(ValueError):
            with transacao() as conn:
                capturada["conn"] = conn
                raise ValueError("x")
        with self.assertRaises(sqlite3.ProgrammingError):
            capturada["conn"].execute("SELECT 1")

    def test_linhas_acessiveis_por_nome(self):
        with transacao() as conn:
            conn.execute("INSERT INTO t (nome) VALUES ('ana')")
            row = conn.execute("SELECT nome FROM t").fetchone()
            self.assertEqual(row["nome"], "ana")


if __name__ == "__main__":
    unittest.main()
