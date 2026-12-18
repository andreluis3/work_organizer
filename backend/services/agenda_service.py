"""Monta o AgendaManager já ligado ao banco (os eventos sobrevivem ao app)."""

from __future__ import annotations

from backend.database.agenda_repository import AgendaRepository
from core.agenda_manager import AgendaManager


def build_agenda_manager() -> AgendaManager:
    return AgendaManager(repository=AgendaRepository())