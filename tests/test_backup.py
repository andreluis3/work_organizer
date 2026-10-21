from __future__ import annotations

import re
import sqlite3
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from backend.database.backup import (
    criar_backup,
    limpar_backups_antigos,
    pasta_backups,
)
from tests.support import TempDatabaseTestCase


class BackupTests(TempDatabaseTestCase):
    def _criar_banco_simples(self, linhas: int = 3) -> None:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, nome TEXT)")
            for i in range(linhas):
                conn.execute("INSERT INTO t (nome) VALUES (?)", (f"item {i}",))
            conn.commit()
        finally:
            conn.close()

    def _com_horario(self, momento: datetime):
        patcher = mock.patch("backend.database.backup.datetime")
        fake = patcher.start()
        self.addCleanup(patcher.stop)
        fake.now.return_value = momento
        return fake

    def test_backup_copia_os_dados_e_fica_na_pasta_backups(self):
        self._criar_banco_simples(5)

        destino = criar_backup("manual")

        self.assertIsNotNone(destino)
        self.assertTrue(destino.exists())
        self.assertEqual(destino.parent, self.tmp_dir / "backups")
        self.assertEqual(destino.parent, pasta_backups(self.db_path))
        self.assertEqual(self.row_counts(destino), {"t": 5})

    def test_backup_nao_altera_o_banco_original(self):
        self._criar_banco_simples(4)
        antes = self.db_path.read_bytes()

        criar_backup("manual")

        self.assertEqual(self.db_path.read_bytes(), antes)

    def test_banco_inexistente_nao_cria_nada(self):
        self.assertIsNone(criar_backup("manual"))
        self.assertFalse(self.db_path.exists())
        self.assertFalse((self.tmp_dir / "backups").exists())

    def test_nome_do_arquivo_segue_o_padrao_e_o_motivo_e_sanitizado(self):
        self._criar_banco_simples()

        destino = criar_backup("pre migração/v1!")

        self.assertRegex(destino.name, r"^organizador_\d{8}_\d{6}_[A-Za-z0-9_-]+\.db$")
        self.assertNotIn("/", destino.name)
        self.assertNotIn(" ", destino.name)

    def test_dois_backups_no_mesmo_segundo_nao_se_sobrescrevem(self):
        self._criar_banco_simples()
        self._com_horario(datetime(2026, 10, 13, 10, 0, 0))

        primeiro = criar_backup("diario")
        segundo = criar_backup("diario")

        self.assertNotEqual(primeiro, segundo)
        self.assertTrue(primeiro.exists())
        self.assertTrue(segundo.exists())

    def test_nao_deixa_arquivo_temporario(self):
        self._criar_banco_simples()
        criar_backup("manual")
        restos = list((self.tmp_dir / "backups").glob("*.tmp"))
        self.assertEqual(restos, [])

    def test_retencao_mantem_apenas_os_mais_recentes_do_mesmo_motivo(self):
        self._criar_banco_simples()
        base = datetime(2026, 10, 1, 9, 0, 0)

        fake = self._com_horario(base)
        for dia in range(5):
            fake.now.return_value = base + timedelta(days=dia)
            criar_backup("diario", manter=3)

        nomes = sorted(p.name for p in (self.tmp_dir / "backups").glob("*_diario*.db"))
        self.assertEqual(len(nomes), 3)
        datas = [re.search(r"_(\d{8})_", nome).group(1) for nome in nomes]
        self.assertEqual(datas, ["20261003", "20261004", "20261005"])

    def test_retencao_nao_toca_em_backups_de_outros_motivos(self):
        self._criar_banco_simples()
        base = datetime(2026, 10, 1, 9, 0, 0)

        fake = self._com_horario(base)
        fake.now.return_value = base
        criar_backup("pre_migracao_v0_para_v1", manter=1)
        fake.now.return_value = base + timedelta(days=1)
        criar_backup("manual", manter=1)
        for dia in range(2, 6):
            fake.now.return_value = base + timedelta(days=dia)
            criar_backup("diario", manter=1)

        pasta = self.tmp_dir / "backups"
        self.assertEqual(len(list(pasta.glob("*_diario*.db"))), 1)
        self.assertEqual(len(list(pasta.glob("*_pre_migracao_v0_para_v1*.db"))), 1)
        self.assertEqual(len(list(pasta.glob("*_manual*.db"))), 1)

    def test_limpeza_ignora_arquivos_que_nao_seguem_o_padrao(self):
        pasta = self.tmp_dir / "backups"
        pasta.mkdir()
        (pasta / "meu_arquivo_pessoal.db").write_text("x")
        (pasta / "organizador_notas.txt").write_text("x")

        removidos = limpar_backups_antigos(pasta, "organizador", "diario", manter=1)

        self.assertEqual(removidos, [])
        self.assertTrue((pasta / "meu_arquivo_pessoal.db").exists())
        self.assertTrue((pasta / "organizador_notas.txt").exists())

    def test_copia_do_banco_real_preserva_todas_as_tabelas(self):
        self.copy_real_db()
        original = self.row_counts(self.db_path)

        destino = criar_backup("manual")

        self.assertEqual(self.row_counts(destino), original)


if __name__ == "__main__":
    unittest.main()