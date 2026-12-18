"""
Leitura para a tela XP & Evolução. Não concede XP nem calcula nível por conta
própria: tudo vem do XPService, do catálogo e do histórico `xp_events`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from backend.database import xp_repository
from backend.database.conexao import conectar
from backend.services.xp_catalog import (
    ACHIEVEMENTS,
    CATEGORY_COURSES,
    CATEGORY_FOCUS,
    CATEGORY_TASKS,
    Achievement,
    next_patente,
    patente_for_level,
)
from backend.services.xp_service import LevelProgress, XPService, get_xp_service, level_progress

# chave do filtro -> activity_type ("goal_completed" ainda não é gerado)
HISTORY_FILTERS: dict[str, str | None] = {
    "Todas as atividades": None,
    "Tasks": "task_completed",
    "Pomodoro": "pomodoro_focus",
    "Cursos": "course_lesson",
    "Objetivos": "goal_completed",
    "Conquistas": "achievement",
}
HISTORY_LIMIT = 200


@dataclass(frozen=True)
class AchievementStatus:
    achievement: Achievement
    current: float
    unlocked_at: str | None
    retroactive: bool

    @property
    def unlocked(self) -> bool:
        return self.unlocked_at is not None


@dataclass(frozen=True)
class EvolutionSnapshot:
    progress: LevelProgress
    patente: str
    next_patente: str | None
    xp_today: int
    xp_week: int
    xp_month: int
    achievements: tuple[AchievementStatus, ...]
    history: tuple[dict, ...]
    reached: tuple[tuple[int, str, str | None], ...]  # (nível, patente, data)
    tasks_done: int
    focus_minutes: int
    courses_done: int


class EvolutionService:
    def __init__(self, xp_service: XPService | None = None, repository=xp_repository,
                 today=date.today) -> None:
        self._xp = xp_service or get_xp_service()
        self._repo = repository
        self._today = today

    def get_snapshot(self, history_filter: str = "Todas as atividades") -> EvolutionSnapshot:
        progress = self._xp.get_progress()  # também garante o esquema
        today = self._today()
        activity = HISTORY_FILTERS.get(history_filter)
        conn = conectar()
        try:
            metrics = self._repo.fetch_metrics(conn)
            unlocked = self._repo.fetch_unlocked(conn)
            history = tuple(self._repo.fetch_history(conn, activity, HISTORY_LIMIT))
            since = lambda day: self._repo.sum_xp_since(conn, f"{day.isoformat()} 00:00:00")
            xp_today = since(today)
            xp_week = since(today - timedelta(days=today.weekday()))  # desde segunda
            xp_month = since(today.replace(day=1))
            timeline = self._repo.fetch_xp_timeline(conn)
        finally:
            conn.close()

        current = {
            CATEGORY_TASKS: metrics["tasks"],
            CATEGORY_FOCUS: metrics["focus_minutes"] / 60,
            CATEGORY_COURSES: metrics["courses"],
        }
        statuses = []
        for item in ACHIEVEMENTS:
            record = unlocked.get(item.id)
            statuses.append(AchievementStatus(
                achievement=item,
                current=current[item.category],
                unlocked_at=record["unlocked_at"] if record else None,
                retroactive=bool(record) and record["xp"] == 0,
            ))

        return EvolutionSnapshot(
            progress=progress,
            patente=patente_for_level(progress.level),
            next_patente=next_patente(progress.level),
            xp_today=xp_today,
            xp_week=xp_week,
            xp_month=xp_month,
            achievements=tuple(statuses),
            history=history,
            reached=self._reached(timeline),
            tasks_done=metrics["tasks"],
            focus_minutes=metrics["focus_minutes"],
            courses_done=metrics["courses"],
        )

    @staticmethod
    def _reached(timeline) -> tuple[tuple[int, str, str | None], ...]:
        """Histórico de patentes: deduzido do ledger, sem tabela própria."""
        reached = [(1, patente_for_level(1), None)]
        total, level = 0, 1
        for created_at, xp in timeline:
            total += xp
            new_level = level_progress(total).level
            for step in range(level + 1, min(new_level, 80) + 1):
                reached.append((step, patente_for_level(step), created_at))
            level = max(level, new_level)
        return tuple(reversed(reached))