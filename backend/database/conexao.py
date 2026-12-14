import logging
import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parents[2]
DB_FILENAME = "organizador.db"
ENV_DB_PATH = "WORK_ORGANIZER_DB"
logger = logging.getLogger(__name__)


def esta_empacotado() -> bool:
    """True quando o app roda como executável (PyInstaller e similares)."""
    return bool(getattr(sys, "frozen", False))


def get_db_path() -> Path:
    """Resolve onde está o banco de dados, na seguinte ordem:

    1. Variável de ambiente WORK_ORGANIZER_DB (testes e casos especiais).
    2. Executável empacotado: pasta onde está o .exe (nunca a pasta temporária
       em que o PyInstaller extrai os arquivos, que é apagada a cada execução).
    3. Desenvolvimento: raiz do projeto (comportamento original).
    """
    override = os.environ.get(ENV_DB_PATH)
    if override:
        return Path(override).expanduser().resolve()

    if esta_empacotado():
        return Path(sys.executable).resolve().parent / DB_FILENAME

    return BASE_DIR / DB_FILENAME


# Mantido por compatibilidade: valor no momento da importação. O código novo
# deve usar get_db_path(), que respeita a variável de ambiente.
DB_PATH = get_db_path()


def conectar():
    """Cria uma conexão SQLite configurada para acesso por nome de coluna."""
    conn = None
    try:
        conn = sqlite3.connect(get_db_path())
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    except sqlite3.Error:
        if conn is not None:
            conn.close()
        logger.exception("Falha ao conectar ao banco SQLite em %s", get_db_path())
        raise


@contextmanager
def transacao() -> Iterator[sqlite3.Connection]:
    """Abre uma transação única e atômica (BEGIN IMMEDIATE).

    Tudo o que for executado na conexão devolvida é confirmado junto (COMMIT)
    ao sair do bloco, ou desfeito por completo (ROLLBACK) se ocorrer qualquer
    exceção — que é propagada normalmente. A conexão é sempre fechada.

    Uso:
        with transacao() as conn:
            conn.execute("UPDATE ...")
            conn.execute("INSERT ...")
    """
    conn = sqlite3.connect(get_db_path(), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                logger.exception("Falha ao executar ROLLBACK.")
        raise
    finally:
        conn.close()


def inicializar_banco():
    """Compatibilidade legada encaminhada ao bootstrap central."""
    from backend.database.bootstrap import preparar_banco

    return preparar_banco()


def registrar_sessao(tarefa_id, inicio, fim, observacao=None):
    conn = conectar()
    try:
        cursor = conn.cursor()

        duracao = int((fim - inicio).total_seconds() / 60)

        cursor.execute("""
            INSERT INTO pomodoro (
                tarefa_id,
                inicio,
                fim,
                duracao_min,
                observacao
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            tarefa_id,
            inicio,
            fim,
            duracao,
            observacao
        ))

        logger.debug("Sessao Pomodoro registrada | duracao: %s min", duracao)

        conn.commit()
    finally:
        conn.close()
