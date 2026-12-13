from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal

from backend.controllers.pomodoro_controller import PomodoroController
from backend.services.audio_manager import AudioManager, SoundEvent
from backend.services.pomodoro_service import (
    DEFAULT_SESSION_MINUTES,
    FocusState,
    FocusViewState,
)
from frontend.pyqt_ui.viewmodels.pomodoro_manager import (
    PomodoroManager,
    PomodoroPhase,
    PomodoroSnapshot,
)

logger = logging.getLogger(__name__)

# O QTimer só pede à camada de serviço para reavaliar o prazo e atualizar a
# tela; a contagem real vem de time.monotonic() no PomodoroService.
TICK_INTERVAL_MS = 250


class FocusViewModel(QObject):
    """Traduz o estado do PomodoroController em snapshots prontos para a Page.

    Responsabilidades desta classe:
    - receber ações da interface (handle_primary_action, finish_session, ...)
    - controlar o loop de atualização (QTimer) e o modo Pomodoro (PomodoroManager)
    - disparar os efeitos sonoros de acordo com a transição de estado
    - persistir a preferência de som
    - repassar o que o Controller/Service já calcularam

    Nenhuma regra de negócio de domínio nova aqui, e nenhum código PyQt de
    widget — só QObject/QTimer, que são a "cola" de UI já usada antes.
    """

    view_state_changed = pyqtSignal(object)      # FocusViewState
    session_completed = pyqtSignal()             # qualquer sessão (foco ou pausa) chegou ao fim
    focus_session_recorded = pyqtSignal(int)     # minutos gravados (conclusão ou Finalizar)
    session_interrupted = pyqtSignal()           # pausada sozinha após suspensão/congelamento
    pomodoro_state_changed = pyqtSignal(object)  # PomodoroSnapshot
    pomodoro_completed = pyqtSignal()            # todos os ciclos do pomodoro terminaram
    sound_enabled_changed = pyqtSignal(bool)

    def __init__(
        self,
        controller: PomodoroController | None = None,
        parent=None,
        *,
        settings_store=None,
        app_state=None,
        audio: AudioManager | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller or PomodoroController()
        self._settings_store = settings_store
        self._app_state = app_state
        self._pomodoro = PomodoroManager()

        self._audio = audio or AudioManager(enabled=self._read_sound_preference())

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_INTERVAL_MS)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)

        self.session_minutes = self._controller.get_view_state().session_minutes
        self._free_minutes = self.session_minutes or DEFAULT_SESSION_MINUTES
        self._last_remaining: int | None = None

    # ---- snapshots ----

    def get_current_state(self) -> FocusViewState:
        """Snapshot atual, sem disparar o signal — útil para sincronizar a UI
        antes do primeiro on_show() (ex: montagem inicial do layout)."""
        return self._controller.get_view_state()

    def get_pomodoro_state(self) -> PomodoroSnapshot:
        return self._pomodoro.get_snapshot()

    @property
    def free_minutes(self) -> int:
        """Duração escolhida para o Foco Livre."""
        return self._free_minutes

    @property
    def sound_enabled(self) -> bool:
        return self._audio.enabled

    # ---- ciclo de vida ----

    def load(self) -> None:
        """Chamado no on_show() da Page — atualiza métricas vindas do banco."""
        self._controller.refresh_metrics()
        self._emit_state()

    def destroy(self) -> None:
        self._timer.stop()
        self._audio.stop_all()

    # ---- ações da UI: timer ----

    def handle_primary_action(self, session_minutes: int | None = None) -> None:
        """Iniciar / Pausar / Retomar, conforme o estado atual."""
        previous_state = self._controller.get_view_state().state

        minutes: int | None = None
        counts_as_focus = True
        if previous_state is FocusState.STOPPED:
            if self._pomodoro.enabled:
                # No modo Pomodoro, quem manda no tempo é a fase atual.
                snapshot = self._pomodoro.get_snapshot()
                minutes = snapshot.session_minutes_for_phase
                counts_as_focus = snapshot.is_focus_phase
            else:
                if session_minutes is not None and session_minutes > 0:
                    self._free_minutes = session_minutes
                minutes = self._free_minutes

        self._controller.toggle_primary_action(minutes, counts_as_focus)
        state = self._controller.get_view_state()

        self._play_transition_sound(previous_state, state.state)

        if state.is_running:
            self._timer.start()
        else:
            self._timer.stop()

        self._emit_state(state)

    def finish_session(self) -> None:
        """Finalizar: encerra o foco, grava o tempo parcial e encerra o conjunto Pomodoro."""
        state = self._controller.get_view_state()
        if not state.can_finish:
            return

        self._timer.stop()
        credited = self._controller.finish_early()
        self._pomodoro.reset()
        self._apply_idle_preview()

        if credited > 0:
            self._audio.play(SoundEvent.FINISH_EARLY)
            self.focus_session_recorded.emit(credited)

        self._emit_state()
        self._emit_pomodoro_state()

    def reset_session(self) -> None:
        """Resetar: cancela a sessão sem gravar nada (e sem som)."""
        self._timer.stop()
        self._controller.reset()
        self._pomodoro.reset()
        self._apply_idle_preview()
        self._emit_state()
        self._emit_pomodoro_state()

    def set_free_minutes(self, minutes: int) -> None:
        """Duração do Foco Livre (só afeta o relógio enquanto estiver parado)."""
        if minutes <= 0:
            return
        self._free_minutes = minutes
        if not self._pomodoro.enabled:
            self._controller.preview_minutes(minutes)
            self._emit_state()

    def _on_tick(self) -> None:
        completed = self._controller.tick()
        state = self._controller.get_view_state()

        if completed:
            self._on_session_finished(state)
            return

        if not state.is_running:
            # O serviço pausou sozinho (lacuna longa entre ticks: suspensão do
            # Windows, janela congelada...). Para o loop e avisa a página.
            self._timer.stop()
            self._emit_state(state)
            if state.suspended:
                self.session_interrupted.emit()
            return

        # O tick é mais rápido que 1 s; só emite quando o relógio mudou.
        if state.remaining_seconds != self._last_remaining:
            self._emit_state(state)

    def _on_session_finished(self, state_after: FocusViewState) -> None:
        self._timer.stop()
        finished = self._controller.get_last_finished()
        self.session_completed.emit()

        if finished is not None and finished.credited_minutes > 0:
            self.focus_session_recorded.emit(finished.credited_minutes)

        if not self._pomodoro.enabled:
            self._audio.play(SoundEvent.FOCUS_COMPLETE)
            self._emit_state()
            return

        before = self._pomodoro.get_snapshot()
        set_finished = self._pomodoro.advance()
        after = self._pomodoro.get_snapshot()

        if set_finished:
            self._audio.play(SoundEvent.POMODORO_COMPLETE)
        elif before.is_focus_phase:
            if after.phase is PomodoroPhase.LONG_BREAK:
                self._audio.play(SoundEvent.LONG_BREAK)
            else:
                self._audio.play(SoundEvent.FOCUS_COMPLETE)
        else:
            self._audio.play(SoundEvent.START)  # pausa -> foco

        if set_finished:
            self._apply_idle_preview()
            self._emit_state()
            self._emit_pomodoro_state()
            self.pomodoro_completed.emit()
            return

        # Avança automaticamente para a próxima fase (foco <-> pausas).
        self._controller.toggle_primary_action(
            after.session_minutes_for_phase,
            counts_as_focus=after.is_focus_phase,
        )
        self._timer.start()
        self._emit_state()
        self._emit_pomodoro_state()

    # ---- ações da UI: pomodoro ----

    def set_pomodoro_enabled(self, enabled: bool) -> None:
        if self._controller.get_view_state().state is not FocusState.STOPPED:
            # Troca de modo durante uma sessão não é permitida; a página
            # re-sincroniza o seletor com o estado real.
            self._emit_pomodoro_state()
            return

        if enabled:
            self._pomodoro.enable()
        else:
            self._pomodoro.disable()
        self._apply_idle_preview()
        self._emit_state()
        self._emit_pomodoro_state()

    def update_pomodoro_config(
        self,
        focus_minutes: int,
        short_break_minutes: int,
        long_break_minutes: int,
        cycles_until_long_break: int,
    ) -> None:
        self._pomodoro.update_config(
            focus_minutes, short_break_minutes, long_break_minutes, cycles_until_long_break
        )
        if self._controller.get_view_state().state is FocusState.STOPPED:
            self._apply_idle_preview()
            self._emit_state()
        self._emit_pomodoro_state()

    # ---- som ----

    def set_sound_enabled(self, enabled: bool) -> None:
        self._audio.set_enabled(enabled)
        if self._app_state is not None:
            self._app_state.sound_enabled = enabled
        self._persist_sound_preference(enabled)
        self.sound_enabled_changed.emit(enabled)

    def _read_sound_preference(self) -> bool:
        if self._app_state is not None:
            return bool(self._app_state.sound_enabled)
        if self._settings_store is not None:
            try:
                return bool(self._settings_store.load().sound_enabled)
            except Exception:
                logger.exception("Não foi possível ler a preferência de som.")
        return True

    def _persist_sound_preference(self, enabled: bool) -> None:
        if self._settings_store is None:
            return
        try:
            settings = self._settings_store.load()
            settings.sound_enabled = enabled
            self._settings_store.save(settings)
        except Exception:
            logger.exception("Não foi possível salvar a preferência de som.")

    def _play_transition_sound(self, previous: FocusState, current: FocusState) -> None:
        if previous is FocusState.STOPPED and current is FocusState.RUNNING:
            self._audio.play(SoundEvent.START)
        elif previous is FocusState.RUNNING and current is FocusState.PAUSED:
            self._audio.play(SoundEvent.PAUSE)
        elif previous is FocusState.PAUSED and current is FocusState.RUNNING:
            self._audio.play(SoundEvent.RESUME)

    # ---- internos ----

    def _apply_idle_preview(self) -> None:
        """Mostra no relógio parado a duração da próxima sessão."""
        if self._pomodoro.enabled:
            minutes = self._pomodoro.get_snapshot().session_minutes_for_phase
        else:
            minutes = self._free_minutes
        self._controller.preview_minutes(minutes)

    # ---- emissão de estado ----

    def _emit_state(self, state: FocusViewState | None = None) -> None:
        state = state or self._controller.get_view_state()
        self.session_minutes = state.session_minutes
        self._last_remaining = state.remaining_seconds
        self.view_state_changed.emit(state)

    def _emit_pomodoro_state(self) -> None:
        self.pomodoro_state_changed.emit(self._pomodoro.get_snapshot())