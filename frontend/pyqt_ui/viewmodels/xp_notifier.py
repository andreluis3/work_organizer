# frontend/pyqt_ui/viewmodels/xp_notifier.py
"""
Ponte entre o backend de XP (sem Qt) e a interface PyQt6.

O XPService avisa seus listeners DEPOIS do commit de cada concessão. Este
QObject se inscreve nele e converte o aviso em sinais Qt, para qualquer
tela (dashboard, toast, focus...) reagir na hora, sem polling.

Como o TaskService (e, na próxima etapa, o Pomodoro) usam a instância
compartilhada de get_xp_service(), qualquer XP concedido no app chega aqui.
"""

from __future__ import annotations

from PyQt6 import sip
from PyQt6.QtCore import QObject, pyqtSignal

from backend.services.xp_service import XPGrantResult, XPService, get_xp_service

ACTIVITY_LABELS = {
    "task_completed": "Tarefa concluída",
    "pomodoro_focus": "Sessão de foco",
    "course_lesson": "Aula assistida",
    "achievement": "Conquista desbloqueada",
}


def describe_activity(activity_type: str | None, count: int = 1) -> str:
    """Rótulo legível do tipo de atividade que gerou XP."""
    if activity_type == "course_lesson" and count > 1:
        return f"{count} aulas assistidas"
    return ACTIVITY_LABELS.get(str(activity_type), "Atividade")


class XPNotifier(QObject):
    xp_gained = pyqtSignal(object)  # XPGrantResult
    level_up = pyqtSignal(object)   # XPGrantResult (só quando subiu de nível)

    def __init__(self, service: XPService | None = None, parent=None) -> None:
        super().__init__(parent)
        self._service = service or get_xp_service()
        self._service.add_listener(self._on_grant)

    def dispose(self) -> None:
        self._service.remove_listener(self._on_grant)

    def _on_grant(self, result: XPGrantResult) -> None:
        if sip.isdeleted(self):  # o Qt já destruiu o objeto C++
            self.dispose()
            return
        self.xp_gained.emit(result)
        if result.leveled_up:
            self.level_up.emit(result)


_notifier: XPNotifier | None = None


def get_xp_notifier() -> XPNotifier:
    """Instância única. Criar só depois do QApplication existir.

    Se o Qt tiver destruído o QObject anterior (QApplication recriado), cria
    outro em vez de devolver uma referência morta.
    """
    global _notifier
    if _notifier is not None and sip.isdeleted(_notifier):
        _notifier.dispose()
        _notifier = None
    if _notifier is None:
        _notifier = XPNotifier()
    return _notifier