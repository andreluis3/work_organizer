from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum

from backend.database.pomodoro_repository import (
    OBS_SESSAO_COMPLETA,
    OBS_SESSAO_PARCIAL,
    PomodoroRepository,
)

logger = logging.getLogger(__name__)

DEFAULT_SESSION_MINUTES = 25

# Sessões ainda não são ligadas a uma tarefa. O antigo valor fixo 1 violava a
# FK para `tarefas` (tabela vazia) e a sessão não era gravada.
DEFAULT_TAREFA_ID = None

# Sessão de foco só vira registro no banco com pelo menos este tempo efetivo.
MIN_RECORDED_MINUTES = 1

# Se o intervalo entre dois ticks passar disto, o processo ficou "congelado"
# (suspensão/hibernação do Windows, janela travada, debugger...). A sessão é
# pausada em vez de contar — ou perder — esse tempo sem o usuário ver.
SUSPEND_GAP_SECONDS = 5.0

# Quantos dias a sparkline de métricas cobre (hoje incluído).
WEEK_DAYS = 7

# Estágios da árvore, por minutos de foco ACUMULADOS (histórico inteiro).
# Cada valor é o mínimo para ENTRAR no estágio; o primeiro é sempre 0.
TREE_STAGE_THRESHOLDS_MIN: tuple[int, ...] = (0, 300, 1200)
TREE_STAGE_NAMES: tuple[str, ...] = ("Muda", "Planta jovem", "Árvore madura")

# Legado: nível/XP por sessões. A FocusPage nova NÃO usa isto (gamificação real
# fica para o XPService, em sprint futura); mantido só para não quebrar
# eventuais consumidores externos de FocusViewState.
SESSIONS_PER_LEVEL = 4


class FocusState(Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"


class SessionKind(Enum):
    """Tipo da sessão em andamento. Só FOCUS é gravada e entra nas métricas."""

    FOCUS = "focus"
    BREAK = "break"


@dataclass
class FocusMetrics:
    total_minutes: int = 0
    completed_sessions: int = 0
    month_sessions: int = 0
    today_sessions: int = 0
    today_minutes: int = 0
    # Minutos focados nos últimos WEEK_DAYS dias; o último item é hoje.
    week_minutes: tuple[int, ...] = ()


@dataclass(frozen=True)
class FinishedSession:
    """Resultado da última sessão encerrada (por conclusão ou por Finalizar)."""

    kind: SessionKind
    credited_minutes: int
    completed: bool


@dataclass
class FocusViewState:
    """Snapshot pronto para a ViewModel traduzir em DTOs de apresentação."""

    state: FocusState
    remaining_seconds: int
    total_seconds: int
    session_minutes: int
    metrics: FocusMetrics
    forest_count: int
    session_kind: SessionKind = SessionKind.FOCUS
    # True quando a sessão foi pausada automaticamente após uma lacuna longa
    # (suspensão do sistema). Zera ao retomar, iniciar ou resetar.
    suspended: bool = False

    @property
    def is_running(self) -> bool:
        return self.state is FocusState.RUNNING

    @property
    def is_paused(self) -> bool:
        return self.state is FocusState.PAUSED

    @property
    def is_stopped(self) -> bool:
        return self.state is FocusState.STOPPED

    @property
    def is_focus_session(self) -> bool:
        return self.session_kind is SessionKind.FOCUS

    @property
    def can_finish(self) -> bool:
        """Finalizar só existe durante uma sessão de FOCO (rodando ou pausada)."""
        return self.state is not FocusState.STOPPED and self.is_focus_session

    @property
    def elapsed_seconds(self) -> int:
        return max(0, self.total_seconds - self.remaining_seconds)

    @property
    def progress(self) -> float:
        if self.total_seconds <= 0:
            return 0.0
        return self.elapsed_seconds / self.total_seconds

    @property
    def timer_text(self) -> str:
        minutes, seconds = divmod(self.remaining_seconds, 60)
        return f"{minutes:02d}:{seconds:02d}"

    @property
    def primary_label(self) -> str:
        return {
            FocusState.RUNNING: "Pause",
            FocusState.PAUSED: "Resume",
        }.get(self.state, "Start")

    @property
    def total_focused_text(self) -> str:
        hours, minutes = divmod(self.metrics.total_minutes, 60)
        return f"{hours}h {minutes:02d}m" if hours else f"{minutes} min"

    # ---- árvore (progresso acumulado por minutos de foco) ----

    @property
    def tree_stage(self) -> int:
        stage = 0
        for index, threshold in enumerate(TREE_STAGE_THRESHOLDS_MIN):
            if self.metrics.total_minutes >= threshold:
                stage = index
        return stage

    @property
    def tree_stage_name(self) -> str:
        return TREE_STAGE_NAMES[self.tree_stage]

    @property
    def is_last_tree_stage(self) -> bool:
        return self.tree_stage >= len(TREE_STAGE_THRESHOLDS_MIN) - 1

    @property
    def next_tree_stage_name(self) -> str | None:
        if self.is_last_tree_stage:
            return None
        return TREE_STAGE_NAMES[self.tree_stage + 1]

    @property
    def minutes_to_next_tree_stage(self) -> int | None:
        if self.is_last_tree_stage:
            return None
        target = TREE_STAGE_THRESHOLDS_MIN[self.tree_stage + 1]
        return max(0, target - self.metrics.total_minutes)

    @property
    def tree_stage_progress(self) -> float:
        """0..1 dentro do estágio atual; 1.0 no último estágio."""
        if self.is_last_tree_stage:
            return 1.0
        low = TREE_STAGE_THRESHOLDS_MIN[self.tree_stage]
        high = TREE_STAGE_THRESHOLDS_MIN[self.tree_stage + 1]
        return max(0.0, min(1.0, (self.metrics.total_minutes - low) / (high - low)))

    # ---- legado (não usado pela FocusPage nova) ----

    @property
    def level(self) -> int:
        return max(1, (self.metrics.completed_sessions // SESSIONS_PER_LEVEL) + 1)

    @property
    def xp_progress(self) -> float:
        return (self.metrics.completed_sessions % SESSIONS_PER_LEVEL) / SESSIONS_PER_LEVEL

    @property
    def level_text(self) -> str:
        return f"Foco Nível {self.level} - Deep Work"

    @property
    def xp_text(self) -> str:
        return f"XP {int(self.xp_progress * 100)}/100"

    @property
    def forest_message(self) -> str:
        if self.forest_count == 0:
            return "Plante sua primeira árvore."
        if self.forest_count < 3:
            return "Sua floresta está começando..."
        if self.forest_count < 10:
            return "Sua floresta está crescendo"
        return "Sua floresta está prosperando"


class PomodoroService:
    """Regra de negócio pura do Focus Time. Sem SQL direto, sem Qt.

    Contagem: o tempo restante é derivado de um prazo (`time.monotonic()`),
    não de "menos 1 por tick". Quem chama `tick()` (um QTimer de UI) só pede
    para reavaliar o prazo; atrasos ou ticks extras não alteram a contagem.

    Registro: só sessões de FOCO são gravadas — concluídas (tempo total) ou
    finalizadas antes da hora (tempo efetivamente trabalhado, mínimo de
    MIN_RECORDED_MINUTES). Pausas e resets nunca são gravados.
    """

    def __init__(
        self,
        repository: PomodoroRepository | None = None,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = datetime.now,
        xp_service=None,
    ) -> None:
        # Sem xp_service a sessão é gravada sem pontuar (testes isolados).
        self._xp = xp_service
        if self._xp is not None:
            self._xp.ensure_ready()
        self._repository = repository or PomodoroRepository()
        self._clock = clock
        self._now = now

        self.state = FocusState.STOPPED
        self.session_kind = SessionKind.FOCUS
        self.session_minutes = DEFAULT_SESSION_MINUTES
        self.total_seconds = self.session_minutes * 60
        self.remaining_seconds = self.total_seconds
        self.session_started_at: datetime | None = None
        self.suspended = False
        self.last_finished: FinishedSession | None = None

        self._remaining_exact = float(self.total_seconds)
        self._deadline: float | None = None
        self._last_tick: float | None = None

        self.metrics = FocusMetrics()
        self.forest_count = 0

        self.refresh_metrics()

    # ---- controle de sessão ----

    def start(self, session_minutes: int | None = None, counts_as_focus: bool = True) -> None:
        self.session_minutes = self._sanitize_minutes(session_minutes)
        self.total_seconds = self.session_minutes * 60
        self._remaining_exact = float(self.total_seconds)
        self.remaining_seconds = self.total_seconds
        self.session_kind = SessionKind.FOCUS if counts_as_focus else SessionKind.BREAK
        self.session_started_at = self._now()
        self.suspended = False
        self.last_finished = None
        self._begin_running()

    def pause(self) -> None:
        if self.state is not FocusState.RUNNING:
            return
        self._sync_remaining()
        self._deadline = None
        self._last_tick = None
        self.state = FocusState.PAUSED

    def resume(self) -> None:
        if self.state is not FocusState.PAUSED:
            return
        self.suspended = False
        self._begin_running()

    def reset(self) -> None:
        """Cancela a sessão SEM gravar nada. Mantém a duração escolhida."""
        self._to_idle()
        self.last_finished = None

    def toggle_primary_action(
        self,
        session_minutes: int | None = None,
        counts_as_focus: bool = True,
    ) -> None:
        if self.state is FocusState.RUNNING:
            self.pause()
        elif self.state is FocusState.PAUSED:
            self.resume()
        else:
            self.start(session_minutes, counts_as_focus)

    def preview_minutes(self, session_minutes: int | None) -> None:
        """Atualiza a duração mostrada enquanto está parado (antes de iniciar)."""
        if self.state is not FocusState.STOPPED:
            return
        self.session_minutes = self._sanitize_minutes(session_minutes)
        self.total_seconds = self.session_minutes * 60
        self._remaining_exact = float(self.total_seconds)
        self.remaining_seconds = self.total_seconds
        self.session_kind = SessionKind.FOCUS

    def finish_early(self) -> int:
        """Finalizar: encerra a sessão de foco e grava o tempo efetivamente trabalhado.

        Retorna os minutos gravados (0 se não havia sessão de foco, ou se o
        tempo efetivo ficou abaixo do mínimo — nesse caso nada é gravado).
        """
        if self.state is FocusState.STOPPED or self.session_kind is not SessionKind.FOCUS:
            return 0
        if self.state is FocusState.RUNNING:
            self._sync_remaining()

        effective_seconds = int(self.total_seconds - self._remaining_exact)
        credited = self._record_focus(effective_seconds, OBS_SESSAO_PARCIAL)
        self.last_finished = FinishedSession(SessionKind.FOCUS, credited, completed=False)
        self._to_idle()
        self.refresh_metrics()
        return credited

    def tick(self) -> bool:
        """Reavalia o prazo. Retorna True se a sessão foi concluída neste tick."""
        if self.state is not FocusState.RUNNING:
            return False

        now = self._clock()
        if self._last_tick is not None and now - self._last_tick > SUSPEND_GAP_SECONDS:
            self._pause_after_gap()
            return False
        self._last_tick = now

        left = (self._deadline or now) - now
        if left <= 0:
            self._remaining_exact = 0.0
            self.remaining_seconds = 0
            self._finish_session()
            return True

        self._remaining_exact = left
        self.remaining_seconds = math.ceil(left)
        return False

    # ---- internos de tempo ----

    def _begin_running(self) -> None:
        now = self._clock()
        self._deadline = now + self._remaining_exact
        self._last_tick = now
        self.state = FocusState.RUNNING

    def _sync_remaining(self) -> None:
        if self._deadline is None:
            return
        left = max(0.0, self._deadline - self._clock())
        self._remaining_exact = left
        self.remaining_seconds = math.ceil(left)

    def _pause_after_gap(self) -> None:
        # Mantém o restante do ÚLTIMO tick: o tempo congelado não conta nem
        # a favor nem contra o usuário. Quem decide retomar é ele.
        self.remaining_seconds = math.ceil(self._remaining_exact)
        self._deadline = None
        self._last_tick = None
        self.state = FocusState.PAUSED
        self.suspended = True

    def _to_idle(self) -> None:
        self.state = FocusState.STOPPED
        self.session_kind = SessionKind.FOCUS
        self.total_seconds = self.session_minutes * 60
        self._remaining_exact = float(self.total_seconds)
        self.remaining_seconds = self.total_seconds
        self.session_started_at = None
        self.suspended = False
        self._deadline = None
        self._last_tick = None

    # ---- finalização / registro ----

    def _finish_session(self) -> None:
        kind = self.session_kind
        credited = 0
        if kind is SessionKind.FOCUS:
            credited = self._record_focus(self.total_seconds, OBS_SESSAO_COMPLETA)
        self.last_finished = FinishedSession(kind, credited, completed=True)
        self._to_idle()
        self.refresh_metrics()

    def _record_focus(self, effective_seconds: int, observacao: str) -> int:
        """Grava uma sessão de FOCO. Retorna os minutos gravados (0 = nada gravado)."""
        started_at = self.session_started_at
        duracao_min = effective_seconds // 60
        if started_at is None or duracao_min < MIN_RECORDED_MINUTES:
            return 0

        fim = max(self._now(), started_at + timedelta(seconds=effective_seconds))
        session = dict(
            tarefa_id=DEFAULT_TAREFA_ID,
            inicio=started_at,
            fim=fim,
            duracao_min=duracao_min,
            observacao=observacao,
        )
        try:
            if self._xp is None:
                self._repository.registrar_sessao(**session)
                return duracao_min
            with self._repository.transaction() as conn:
                session_id = self._repository.registrar_sessao(**session, conn=conn)
                if observacao == OBS_SESSAO_COMPLETA:
                    result = self._xp.grant_pomodoro_focus(conn, session_id)
                else:
                    result = self._xp.sync_achievements(conn)
        except Exception:
            logger.exception("Falha ao registrar a sessão de foco; nada foi gravado.")
            return 0
        self._xp.publish(result)  # somente depois do commit
        return duracao_min

    # ---- métricas ----

    def refresh_metrics(self) -> None:
        today = date.today()
        total_minutes, completed_sessions = self._repository.obter_totais()
        month_sessions = self._repository.contar_sessoes_do_mes(today)
        today_sessions, today_minutes = self._repository.obter_resumo_do_dia(today)

        first_day = today - timedelta(days=WEEK_DAYS - 1)
        per_day = self._repository.minutos_por_dia(first_day, today)
        week_minutes = tuple(
            per_day.get((first_day + timedelta(days=offset)).isoformat(), 0)
            for offset in range(WEEK_DAYS)
        )

        self.metrics = FocusMetrics(
            total_minutes=total_minutes,
            completed_sessions=completed_sessions,
            month_sessions=month_sessions,
            today_sessions=today_sessions,
            today_minutes=today_minutes,
            week_minutes=week_minutes,
        )
        self.forest_count = month_sessions

    # ---- snapshot para a UI ----

    def get_view_state(self) -> FocusViewState:
        return FocusViewState(
            state=self.state,
            remaining_seconds=self.remaining_seconds,
            total_seconds=self.total_seconds,
            session_minutes=self.session_minutes,
            metrics=self.metrics,
            forest_count=self.forest_count,
            session_kind=self.session_kind,
            suspended=self.suspended,
        )

    @staticmethod
    def _sanitize_minutes(value: int | None) -> int:
        if value is None or value <= 0:
            return DEFAULT_SESSION_MINUTES
        return value