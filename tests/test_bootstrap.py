from __future__ import annotations

import os
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

from backend.database import bootstrap
from backend.database.bootstrap import (
    ENV_PERMITIR_BANCO_NOVO,
    BancoAusenteError,
    preparar_banco,
)
from backend.database.conexao import ENV_DB_PATH
from tests.support import TempDatabaseTestCase

TABELAS_BASE = {"pomodoro", "metas", "notes", "tarefas"}


class BancoNovoTests(TempDatabaseTestCase):
    def test_banco_novo_em_desenvolvimento_cria_as_tabelas_base(self):
        resultado = preparar_banco()

        self.assertTrue(resultado.banco_novo)
        self.assertEqual(resultado.caminho_banco, self.db_path)
        self.assertIsNone(resultado.backup)
        self.assertEqual(resultado.versao_schema, 0)
        self.assertTrue(TABELAS_BASE.issubset(self.table_names(self.db_path)))

    def test_banco_novo_nao_gera_pasta_de_backups(self):
        preparar_banco()
        self.assertFalse((self.tmp_dir / "backups").exists())


class BancoExistenteTests(TempDatabaseTestCase):
    def test_dados_existentes_sao_preservados(self):
        self.copy_real_db()
        antes = self.row_counts(self.db_path)

        resultado = preparar_banco()

        self.assertFalse(resultado.banco_novo)
        depois = self.row_counts(self.db_path, set(antes))
        self.assertEqual(depois, antes)

    def test_cria_um_backup_diario_e_nao_repete_no_mesmo_dia(self):
        self.copy_real_db()

        primeiro = preparar_banco()
        segundo = preparar_banco()

        self.assertIsNotNone(primeiro.backup)
        self.assertIn("_diario", primeiro.backup.name)
        self.assertIsNone(segundo.backup)
        self.assertEqual(len(list((self.tmp_dir / "backups").glob("*.db"))), 1)

    def test_backup_diario_tem_o_mesmo_conteudo_do_banco(self):
        self.copy_real_db()
        antes = self.row_counts(self.db_path)

        resultado = preparar_banco()

        self.assertEqual(self.row_counts(resultado.backup), antes)

    def test_e_idempotente(self):
        self.copy_real_db()

        preparar_banco()
        tabelas = self.table_names(self.db_path)
        contagens = self.row_counts(self.db_path)
        preparar_banco()

        self.assertEqual(self.table_names(self.db_path), tabelas)
        self.assertEqual(self.row_counts(self.db_path), contagens)

    def test_falha_no_backup_diario_nao_impede_o_uso(self):
        self.copy_real_db()
        with mock.patch.object(bootstrap, "criar_backup", side_effect=OSError("disco cheio")):
            resultado = preparar_banco()
        self.assertIsNone(resultado.backup)

    def test_banco_com_esquema_mais_novo_nao_quebra(self):
        self.copy_real_db()
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA user_version = 5")
        conn.commit()
        conn.close()

        resultado = preparar_banco()

        self.assertEqual(resultado.versao_schema, 5)


class MigracaoPendenteTests(TempDatabaseTestCase):
    def test_migracao_pendente_faz_backup_antes_de_prosseguir(self):
        self.copy_real_db()
        antes = self.row_counts(self.db_path)

        with mock.patch.object(bootstrap, "SCHEMA_VERSION_ALVO", 1):
            resultado = preparar_banco()

        self.assertIsNotNone(resultado.backup)
        self.assertIn("pre_migracao_v0_para_v1", resultado.backup.name)
        self.assertEqual(self.row_counts(resultado.backup), antes)

    def test_sem_backup_valido_a_migracao_nao_prossegue(self):
        self.copy_real_db()
        with mock.patch.object(bootstrap, "SCHEMA_VERSION_ALVO", 1), \
                mock.patch.object(bootstrap, "criar_backup", side_effect=OSError("sem espaço")):
            with self.assertRaises(OSError):
                preparar_banco()


class ExecutavelEmpacotadoTests(TempDatabaseTestCase):
    """Simula o .exe: sys.frozen e sys.executable apontando para outra pasta."""

    def setUp(self):
        super().setUp()
        self.pasta_exe = self.tmp_dir / "app"
        self.pasta_exe.mkdir()
        self.db_do_exe = self.pasta_exe / "organizador.db"

        os.environ.pop(ENV_DB_PATH, None)
        for patcher in (
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.object(sys, "executable", str(self.pasta_exe / "WorkOrganizer.exe")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_sem_banco_ao_lado_do_exe_nao_cria_banco_vazio(self):
        with self.assertRaises(BancoAusenteError) as ctx:
            preparar_banco()

        self.assertFalse(self.db_do_exe.exists())
        self.assertIn(str(self.db_do_exe), str(ctx.exception))

    def test_permite_banco_novo_com_a_variavel_explicita(self):
        with mock.patch.dict(os.environ, {ENV_PERMITIR_BANCO_NOVO: "1"}):
            resultado = preparar_banco()

        self.assertTrue(resultado.banco_novo)
        self.assertTrue(self.db_do_exe.exists())
        self.assertTrue(TABELAS_BASE.issubset(self.table_names(self.db_do_exe)))

    def test_usa_o_banco_copiado_para_a_pasta_do_exe(self):
        self.copy_real_db(self.db_do_exe)
        antes = self.row_counts(self.db_do_exe)

        resultado = preparar_banco()

        self.assertFalse(resultado.banco_novo)
        self.assertEqual(resultado.caminho_banco, self.db_do_exe)
        self.assertEqual(self.row_counts(self.db_do_exe, set(antes)), antes)
        self.assertEqual(resultado.backup.parent, self.pasta_exe / "backups")


if __name__ == "__main__":
    unittest.main()