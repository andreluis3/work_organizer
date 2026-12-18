from __future__ import annotations

from datetime import date, datetime

from backend.database.conexao import conectar, transacao

# Marcadores gravados em `observacao` para distinguir sessões concluídas de
# sessões finalizadas antecipadamente. Não há coluna de tipo/status na tabela
# `pomodoro`, então esta é a convenção que evita mudar o schema.
#
# Regra de leitura: qualquer linha cuja observação NÃO seja o marcador de
# parcial conta como sessão concluída. Assim, linhas antigas (gravadas antes
# desta convenção, com outro texto ou NULL) continuam sendo contadas.
OBS_SESSAO_COMPLETA = "Focus session completa"
OBS_SESSAO_PARCIAL = "Focus session parcial"

# Expressão SQL reutilizada: 1 para sessão concluída, 0 para parcial.
_CONTA_COMO_CONCLUIDA = "CASE WHEN COALESCE(observacao, '') = ? THEN 0 ELSE 1 END"


class PomodoroRepository:
    """Acesso a dados da tabela `pomodoro`. Só SQL, nenhuma regra de negócio.

    Apenas períodos de FOCO são gravados aqui (pausas nunca chegam ao
    repositório). Minutos somam tudo o que foi efetivamente focado, inclusive
    sessões parciais; a contagem de "sessões concluídas" ignora as parciais.
    """

    @staticmethod
    def transaction():
        """Transação para gravar a sessão e o XP juntos (ou nenhum dos dois)."""
        return transacao()

    def registrar_sessao(
        self,
        tarefa_id: int | None,
        inicio: datetime,
        fim: datetime,
        duracao_min: int,
        observacao: str | None = None,
        conn=None,
    ) -> int:
        """Grava a sessão e devolve o id. Com `conn`, quem chamou faz o commit."""
        own = conn is None
        conn = conn or conectar()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO pomodoro (tarefa_id, inicio, fim, duracao_min, observacao)
                VALUES (?, ?, ?, ?, ?)
                """,
                (tarefa_id, inicio.isoformat(sep=" "), fim.isoformat(sep=" "), duracao_min, observacao),
            )
            if own:
                conn.commit()
            return cursor.lastrowid
        finally:
            if own:
                conn.close()

    def obter_totais(self) -> tuple[int, int]:
        """Retorna (minutos focados, sessões concluídas) considerando todo o histórico.

        Os minutos incluem sessões parciais; a contagem de sessões não.
        """
        conn = conectar()
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT COALESCE(SUM(duracao_min), 0),
                       COALESCE(SUM({_CONTA_COMO_CONCLUIDA}), 0)
                FROM pomodoro
                """,
                (OBS_SESSAO_PARCIAL,),
            )
            row = cursor.fetchone()
            return int(row[0] or 0), int(row[1] or 0)
        finally:
            conn.close()

    def contar_sessoes_do_mes(self, referencia: date) -> int:
        """Sessões concluídas no mês (comparação por prefixo de string, como no legado)."""
        mes_prefixo = referencia.strftime("%Y-%m")
        conn = conectar()
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT COALESCE(SUM({_CONTA_COMO_CONCLUIDA}), 0)
                FROM pomodoro
                WHERE substr(inicio, 1, 7) = ?
                """,
                (OBS_SESSAO_PARCIAL, mes_prefixo),
            )
            row = cursor.fetchone()
            return int(row[0] or 0)
        finally:
            conn.close()

    def obter_resumo_do_dia(self, referencia: date) -> tuple[int, int]:
        """Retorna (sessões concluídas, minutos focados) do dia informado.

        O dia é o do início da sessão (`inicio`).
        """
        dia = referencia.isoformat()
        conn = conectar()
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT COALESCE(SUM({_CONTA_COMO_CONCLUIDA}), 0),
                       COALESCE(SUM(duracao_min), 0)
                FROM pomodoro
                WHERE substr(inicio, 1, 10) = ?
                """,
                (OBS_SESSAO_PARCIAL, dia),
            )
            row = cursor.fetchone()
            return int(row[0] or 0), int(row[1] or 0)
        finally:
            conn.close()

    def minutos_por_dia(self, inicio: date, fim: date) -> dict[str, int]:
        """Minutos focados por dia, no intervalo [inicio, fim], chaves 'YYYY-MM-DD'.

        Dias sem sessão não aparecem — quem monta a série preenche com zero.
        """
        conn = conectar()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT substr(inicio, 1, 10) AS dia, COALESCE(SUM(duracao_min), 0)
                FROM pomodoro
                WHERE substr(inicio, 1, 10) BETWEEN ? AND ?
                GROUP BY dia
                """,
                (inicio.isoformat(), fim.isoformat()),
            )
            return {str(dia): int(minutos or 0) for dia, minutos in cursor.fetchall()}
        finally:
            conn.close()