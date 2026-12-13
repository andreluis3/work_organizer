from __future__ import annotations

from backend.services.pomodoro_service import (
    FinishedSession,
    FocusViewState,
    PomodoroService,
)


class PomodoroController:
    """Fachada fina entre a ViewModel e o PomodoroService."""

    def __init__(self, service: PomodoroService | None = None) -> None:
        self._service = service or PomodoroService()

    def toggle_primary_action(
        self,
        session_minutes: int | None = None,
        counts_as_focus: bool = True,
    ) -> None:
        self._service.toggle_primary_action(session_minutes, counts_as_focus)

    def finish_early(self) -> int:
        """Finalizar: grava o tempo parcial de foco e devolve os minutos gravados."""
        return self._service.finish_early()

    def reset(self) -> None:
        """Cancelar: descarta a sessão sem gravar."""
        self._service.reset()

    def preview_minutes(self, session_minutes: int | None) -> None:
        self._service.preview_minutes(session_minutes)

    def tick(self) -> bool:
        return self._service.tick()

    def refresh_metrics(self) -> None:
        self._service.refresh_metrics()

    def get_last_finished(self) -> FinishedSession | None:
        return self._service.last_finished

    def get_view_state(self) -> FocusViewState:
        return self._service.get_view_state()