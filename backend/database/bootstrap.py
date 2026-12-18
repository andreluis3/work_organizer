"""
Preparação do banco de dados na inicialização do aplicativo.

Responsabilidades:
- Resolver e registrar em log qual arquivo de banco está em uso.
- No executável empacotado, NUNCA criar um banco vazio por acidente: se o
  organizador.db não estiver na pasta do .exe, o app avisa em vez de começar
  do zero (defina WORK_ORGANIZER_ALLOW_NEW_DB=1 para permitir um banco novo).
- Backup antes de qualquer migração pendente e um backup por dia de uso.
- Garantir as tabelas base (pomodoro, metas, notes, tarefas) em banco novo.

As migrações de esquema do XP entram a partir da Etapa 1: basta subir
SCHEMA_VERSION_ALVO e registrar a migração aqui.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from backend.database.backup import criar_backup, pasta_backups
from backend.database.conexao import esta_empacotado, get_db_path

logger = logging.getLogger(__name__)

# Versão do esquema (PRAGMA user_version). Sobe a cada etapa com migração.
SCHEMA_VERSION_ALVO = 2

ENV_PERMITIR_BANCO_NOVO = "WORK_ORGANIZER_ALLOW_NEW_DB"


class BancoAusenteError(RuntimeError):
    """O executável não encontrou o organizador.db onde deveria."""


@dataclass(frozen=True)
class ResultadoBootstrap:
    caminho_banco: Path
    banco_novo: bool
    versao_schema: int
    backup: Path | None


def ler_versao_schema(db_path: Path) -> int:
    conn = sqlite3.connect(db_path)
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    finally:
        conn.close()


def _migracao_v1(conn: sqlite3.Connection) -> None:
    """Registra e completa o schema legado sem remover ou recriar tabelas."""
    from backend.database import tasks_db, xp_repository
    from backend.database.tabelas import garantir_tabelas_base

    garantir_tabelas_base(conn)
    tasks_db.garantir_schema(conn)
    xp_repository.ensure_schema(conn)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(notes)")}
    if "pinned" not in columns:
        conn.execute("ALTER TABLE notes ADD COLUMN pinned INTEGER DEFAULT 0")


def _migracao_v2(conn: sqlite3.Connection) -> None:
    """Agenda persistente: só cria a tabela `events` (aditiva)."""
    from backend.database import agenda_repository

    agenda_repository.ensure_schema(conn)


MIGRACOES = {1: _migracao_v1, 2: _migracao_v2}


def _aplicar_migracoes(caminho: Path) -> int:
    conn = sqlite3.connect(caminho, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE")
        versao = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if versao > SCHEMA_VERSION_ALVO:
            logger.warning("Banco com esquema v%s, mais novo que o esperado (v%s).", versao, SCHEMA_VERSION_ALVO)
            conn.execute("COMMIT")
            return versao
        while versao < SCHEMA_VERSION_ALVO:
            proxima = versao + 1
            migracao = MIGRACOES.get(proxima)
            if migracao is None:
                raise RuntimeError(f"Migração de banco v{proxima} não está registrada.")
            migracao(conn)
            conn.execute(f"PRAGMA user_version = {proxima}")
            versao = proxima
        conn.execute("COMMIT")
        return versao
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _ja_existe_backup_do_dia(db_path: Path) -> bool:
    pasta = pasta_backups(db_path)
    if not pasta.exists():
        return False
    prefixo = f"{db_path.stem}_{datetime.now().strftime('%Y%m%d')}_"
    return any(
        item.is_file()
        and item.suffix == ".db"
        and item.name.startswith(prefixo)
        and "_diario" in item.stem
        for item in pasta.iterdir()
    )


def preparar_banco() -> ResultadoBootstrap:
    """Prepara o banco. Chamar uma vez, antes de criar controllers e services."""
    caminho = get_db_path()
    existia = caminho.exists()
    logger.info(
        "Banco de dados: %s (existe=%s, empacotado=%s)",
        caminho,
        existia,
        esta_empacotado(),
    )

    if not existia and esta_empacotado() and os.environ.get(ENV_PERMITIR_BANCO_NOVO) != "1":
        raise BancoAusenteError(
            "O arquivo organizador.db não foi encontrado em:\n"
            f"{caminho}\n\n"
            "Para não começar com um banco vazio, o programa foi interrompido.\n"
            "Copie o seu organizador.db para a pasta do executável e abra o "
            "programa novamente."
        )

    backup: Path | None = None
    versao = 0

    if existia:
        versao = ler_versao_schema(caminho)

        if versao < SCHEMA_VERSION_ALVO:
            # Sem backup válido não há migração: deixa a exceção subir.
            backup = criar_backup(
                f"pre_migracao_v{versao}_para_v{SCHEMA_VERSION_ALVO}",
                db_path=caminho,
            )
        else:
            if versao > SCHEMA_VERSION_ALVO:
                logger.warning(
                    "Banco com esquema v%s, mais novo que o esperado (v%s).",
                    versao,
                    SCHEMA_VERSION_ALVO,
                )
            if not _ja_existe_backup_do_dia(caminho):
                try:
                    backup = criar_backup("diario", db_path=caminho)
                except Exception:
                    # Backup diário não deve impedir o uso do aplicativo.
                    logger.exception("Falha ao criar o backup diário.")
    else:
        caminho.parent.mkdir(parents=True, exist_ok=True)

    versao = _aplicar_migracoes(caminho)

    return ResultadoBootstrap(
        caminho_banco=caminho,
        banco_novo=not existia,
        versao_schema=versao,
        backup=backup,
    )