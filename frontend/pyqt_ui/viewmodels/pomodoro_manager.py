from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class PomodoroPhase(Enum):
    FOCUS = "focus"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"


@dataclass
class PomodoroConfig:
    focus_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    # Quantos focos formam um conjunto: a pausa longa vem depois do último.
    cycles_until_long_break: int = 4


@dataclass
class PomodoroSnapshot:
    """Snapshot pronto para a Page exibir, sem ela precisar conhecer a máquina de estados."""

    enabled: bool
    phase: PomodoroPhase
    current_cycle: int
    total_cycles: int  # = config.cycles_until_long_break
    config: PomodoroConfig

    @property
    def is_focus_phase(self) -> bool:
        return self.phase is PomodoroPhase.FOCUS

    @property
    def is_long_break(self) -> bool:
        return self.phase is PomodoroPhase.LONG_BREAK

    @property
    def session_minutes_for_phase(self) -> int:
        if self.phase is PomodoroPhase.FOCUS:
            return self.config.focus_minutes
        if self.phase is PomodoroPhase.SHORT_BREAK:
            return self.config.short_break_minutes
        return self.config.long_break_minutes

    @property
    def phase_title(self) -> str:
        return {
            PomodoroPhase.FOCUS: "Foco",
            PomodoroPhase.SHORT_BREAK: "Pausa curta",
            PomodoroPhase.LONG_BREAK: "Pausa longa",
        }[self.phase]

    @property
    def phase_label(self) -> str:
        if not self.enabled:
            return ""
        if self.is_long_break:
            return self.phase_title
        return f"{self.phase_title} · Ciclo {self.current_cycle}/{self.total_cycles}"


class PomodoroManager:
    """Controla a alternância foco/pausas e a contagem de ciclos.

    Sequência de um conjunto (padrão, 4 ciclos):
        Foco 1 → Pausa curta → Foco 2 → Pausa curta → Foco 3 → Pausa curta
        → Foco 4 → Pausa LONGA → conjunto concluído.

    Não dirige o QTimer nem toca som — só decide, dado que uma sessão
    terminou, qual é a próxima fase e por quantos minutos ela deve rodar.
    Quem chama `advance()` no momento certo é a FocusViewModel.
    """

    def __init__(self, config: PomodoroConfig | None = None) -> None:
        self._config = config or PomodoroConfig()
        self._enabled = False
        self._phase = PomodoroPhase.FOCUS
        self._current_cycle = 1

    @property
    def enabled(self) -> bool:
        return self._enabled

    # ---- ativação ----

    def enable(self) -> None:
        self._enabled = True
        self._restart_set()

    def disable(self) -> None:
        self._enabled = False
        self._restart_set()

    def update_config(
        self,
        focus_minutes: int,
        short_break_minutes: int,
        long_break_minutes: int,
        cycles_until_long_break: int,
    ) -> None:
        current = self._config
        self._config = PomodoroConfig(
            focus_minutes=self._sanitize(focus_minutes, current.focus_minutes),
            short_break_minutes=self._sanitize(short_break_minutes, current.short_break_minutes),
            long_break_minutes=self._sanitize(long_break_minutes, current.long_break_minutes),
            cycles_until_long_break=self._sanitize(
                cycles_until_long_break, current.cycles_until_long_break
            ),
        )
        self._current_cycle = min(self._current_cycle, self._config.cycles_until_long_break)

    # ---- transições ----

    def advance(self) -> bool:
        """Chamado quando a sessão atual (foco OU pausa) termina.

        Retorna True quando o conjunto inteiro terminou (fim da pausa longa).
        """
        if not self._enabled:
            return False

        if self._phase is PomodoroPhase.FOCUS:
            if self._current_cycle >= self._config.cycles_until_long_break:
                self._phase = PomodoroPhase.LONG_BREAK
            else:
                self._phase = PomodoroPhase.SHORT_BREAK
            return False

        if self._phase is PomodoroPhase.SHORT_BREAK:
            self._current_cycle += 1
            self._phase = PomodoroPhase.FOCUS
            return False

        # pausa longa terminou: o conjunto está completo
        self._restart_set()
        return True

    def reset(self) -> None:
        self._restart_set()

    # ---- snapshot ----

    def get_snapshot(self) -> PomodoroSnapshot:
        return PomodoroSnapshot(
            enabled=self._enabled,
            phase=self._phase,
            current_cycle=self._current_cycle,
            total_cycles=self._config.cycles_until_long_break,
            config=self._config,
        )

    # ---- internos ----

    def _restart_set(self) -> None:
        self._phase = PomodoroPhase.FOCUS
        self._current_cycle = 1

    @staticmethod
    def _sanitize(value: int | None, fallback: int) -> int:
        if value is None or value <= 0:
            return fallback
        return value