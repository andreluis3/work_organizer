"""Backups consistentes de um banco SQLite usando a API nativa do SQLite."""

from __future__ import annotations

import logging
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from backend.database.conexao import get_db_path

logger = logging.getLogger(__name__)


def pasta_backups(db_path: Path | None = None) -> Path:
    return (Path(db_path) if db_path is not None else get_db_path()).parent / "backups"


def limpar_backups_antigos(
    pasta: Path, nome_banco: str, motivo: str, manter: int = 7
) -> list[Path]:
    """Remove backups válidos excedentes, sem tocar em outros motivos/arquivos."""
    pasta = Path(pasta)
    motivo_seguro = re.sub(r"[^A-Za-z0-9_-]+", "_", motivo).strip("_") or "backup"
    padrao = re.compile(
        rf"^{re.escape(nome_banco)}_\d{{8}}_\d{{6}}_{re.escape(motivo_seguro)}(?:_\d+)?\.db$"
    )
    arquivos = sorted(
        (item for item in pasta.iterdir() if item.is_file() and padrao.fullmatch(item.name)),
        key=lambda item: item.name,
        reverse=True,
    )
    removidos = []
    for item in arquivos[max(0, int(manter)):]:
        item.unlink()
        removidos.append(item)
    return removidos


def criar_backup(
    motivo: str = "manual", db_path: Path | None = None, manter: int | None = None
) -> Path | None:
    origem = Path(db_path) if db_path is not None else get_db_path()
    if not origem.is_file():
        return None
    destino_dir = pasta_backups(origem)
    destino_dir.mkdir(parents=True, exist_ok=True)
    motivo_seguro = re.sub(r"[^A-Za-z0-9_-]+", "_", motivo).strip("_") or "backup"
    carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = destino_dir / f"{origem.stem}_{carimbo}_{motivo_seguro}.db"
    sufixo = 1
    while destino.exists():
        destino = destino_dir / f"{origem.stem}_{carimbo}_{motivo_seguro}_{sufixo}.db"
        sufixo += 1
    temporario = destino.with_suffix(".tmp")
    source = sqlite3.connect(origem)
    target = sqlite3.connect(temporario)
    try:
        source.backup(target)
        target.commit()
    except BaseException:
        target.close()
        source.close()
        temporario.unlink(missing_ok=True)
        raise
    else:
        target.close()
        source.close()
    os.replace(temporario, destino)
    if manter is not None:
        limpar_backups_antigos(destino_dir, origem.stem, motivo_seguro, manter)
    logger.info("Backup SQLite criado em %s", destino)
    return destino
