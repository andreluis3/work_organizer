"""ViewModel da tela XP & Evolução: guarda o filtro e o último snapshot."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, pyqtSignal

from backend.services.evolution_service import (
    HISTORY_FILTERS,
    EvolutionService,
    EvolutionSnapshot,
)

logger = logging.getLogger(__name__)


class EvolutionViewModel(QObject):
    updated = pyqtSignal()
    failed = pyqtSignal(str)

    filters = tuple(HISTORY_FILTERS)

    def __init__(self, service: EvolutionService | None = None) -> None:
        super().__init__()
        self._service = service or EvolutionService()
        self.history_filter = self.filters[0]
        self.snapshot: EvolutionSnapshot | None = None

    def refresh(self) -> None:
        try:
            self.snapshot = self._service.get_snapshot(self.history_filter)
        except Exception:
            logger.exception("Falha ao carregar XP & Evolução.")
            self.failed.emit("Não foi possível ler o banco. Feche e abra o aplicativo.")
            return
        self.updated.emit()

    def set_history_filter(self, name: str) -> None:
        if name in HISTORY_FILTERS and name != self.history_filter:
            self.history_filter = name
            self.refresh()