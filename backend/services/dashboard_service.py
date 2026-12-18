# backend/services/dashboard_service.py
"""
Serviço de agregação do Dashboard.

Responsabilidade única: montar o DashboardSnapshot combinando
DashboardRepository (dados brutos), ForestService (floresta),
TaskService (última task/curso/produtividade) e XPService (XP/nível reais).
Nenhuma SQL direta aqui, nenhuma UI.

O DashboardSnapshot é o CONTRATO de dados do dashboard: só tipos simples,
sem nada de Qt, e com `to_dict()` serializável em JSON. Qualquer cliente
(desktop PyQt6 hoje; app mobile ou site amanhã, via API) consome os mesmos
fatos e decide sozinho como apresentá-los.
"""

from __future__ import annotations

import getpass
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from backend.database.agenda_repository import AgendaRepository
from backend.database.dashboard_repository import DashboardRepository
from backend.services.evolution_service import EvolutionService
from backend.services.forest_service import ForestService, ForestSnapshot
from backend.services.task_service import TaskService
from backend.services.xp_catalog import patente_for_level
from backend.services.xp_service import XPService, get_xp_service

SNAPSHOT_SCHEMA_VERSION = 2

logger = logging.getLogger(__name__)

DEFAULT_GOAL_TARGET = 5
RECENT_XP_LIMIT = 3
FOREST_DAYS = 18
OPEN_TASKS_LIMIT = 4
UPCOMING_EVENTS_LIMIT = 3
NEXT_ACHIEVEMENTS_LIMIT = 2


@dataclass(slots=True)
class DashboardSnapshot:
    user_name: str

    xp: int
    """XP acumulado DENTRO do nível atual."""
    xp_goal: int
    """XP necessário para sair do nível atual."""
    level: int
    level_title: str

    streak: int

    today_sessions: int
    today_minutes: int

    goal_target: int
    goal_current: int

    total_minutes: int
    total_sessions: int
    productivity_percent: int

    last_session_duration_min: int | None
    last_session_task_name: str | None
    last_session_time: str | None

    last_task_name: str | None
    last_task_progress_label: str | None
    last_task_status_label: str | None

    current_course_name: str | None
    current_course_lesson: str | None
    current_course_progress_label: str | None

    forest: ForestSnapshot

    week_focus: list[dict] = field(default_factory=list)
    """[{"label": "Seg", "minutes": 30, "sessions": 2}, ...] — 7 dias."""

    task_focus: list[dict] = field(default_factory=list)
    """[{"label": "Relatório X", "minutes": 120}, ...] — top tasks por foco."""

    xp_total: int = 0
    """XP total acumulado (todas as atividades, desde sempre)."""

    patente: str = ""
    next_patente: str | None = None
    xp_today: int = 0
    xp_week: int = 0

    daily_focus: list[dict] = field(default_factory=list)
    """Últimos 18 dias: [{"date", "weekday", "minutes", "sessions"}, ...]."""

    open_tasks: list[dict] = field(default_factory=list)
    """[{"title": "...", "status": "pendente|pausada|concluida"}, ...]."""

    tasks_done_today: int = 0

    upcoming_events: list[dict] = field(default_factory=list)
    """[{"title": "...", "start": "2026-12-15 14:00:00"}, ...] — próximos."""

    current_course_percent: int | None = None

    next_achievements: list[dict] = field(default_factory=list)
    """[{"name", "rarity", "current", "target", "unit", "percent"}, ...]."""

    recent_xp: list[dict] = field(default_factory=list)
    """[{"activity_type": "task_completed", "title": "...", "xp": 50,
         "created_at": "2026-10-19 14:32:10"}, ...] — mais recentes primeiro."""

    @property
    def xp_progress(self) -> float:
        return self.xp / self.xp_goal if self.xp_goal else 0.0

    @property
    def goal_progress(self) -> float:
        if not self.goal_target:
            return 0.0
        return min(1.0, self.goal_current / self.goal_target)

    def to_dict(self) -> dict:
        """Representação JSON-safe do snapshot (para API/app/site)."""
        return {
            "schema_version": SNAPSHOT_SCHEMA_VERSION,
            "user_name": self.user_name,
            "xp": {
                "total": self.xp_total,
                "in_level": self.xp,
                "for_next_level": self.xp_goal,
                "percent": round(self.xp_progress * 100, 1),
                "level": self.level,
                "level_title": self.level_title,
                "recent": [dict(item) for item in self.recent_xp],
            },
            "streak": self.streak,
            "today": {
                "sessions": self.today_sessions,
                "minutes": self.today_minutes,
            },
            "goal": {
                "target": self.goal_target,
                "current": self.goal_current,
                "percent": round(self.goal_progress * 100, 1),
            },
            "totals": {
                "minutes": self.total_minutes,
                "sessions": self.total_sessions,
                "productivity_percent": self.productivity_percent,
            },
            "last_session": (
                None
                if self.last_session_duration_min is None
                else {
                    "duration_min": self.last_session_duration_min,
                    "task_name": self.last_session_task_name,
                    "time": self.last_session_time,
                }
            ),
            "last_task": (
                None
                if not self.last_task_name
                else {
                    "name": self.last_task_name,
                    "progress_label": self.last_task_progress_label,
                    "status_label": self.last_task_status_label,
                }
            ),
            "current_course": (
                None
                if not self.current_course_name
                else {
                    "name": self.current_course_name,
                    "lesson": self.current_course_lesson,
                    "progress_label": self.current_course_progress_label,
                }
            ),
            "forest": {
                "trees": list(self.forest.trees),
                "message": self.forest.message,
            },
            "week_focus": [dict(item) for item in self.week_focus],
            "task_focus": [dict(item) for item in self.task_focus],
            "evolution": {
                "patente": self.patente,
                "next_patente": self.next_patente,
                "xp_today": self.xp_today,
                "xp_week": self.xp_week,
                "next_achievements": [dict(item) for item in self.next_achievements],
            },
            "daily_focus": [dict(item) for item in self.daily_focus],
            "open_tasks": [dict(item) for item in self.open_tasks],
            "tasks_done_today": self.tasks_done_today,
            "upcoming_events": [dict(item) for item in self.upcoming_events],
        }


class DashboardService:
    def __init__(
        self,
        repository: DashboardRepository | None = None,
        forest_service: ForestService | None = None,
        task_service: TaskService | None = None,
        xp_service: XPService | None = None,
        agenda_repository: AgendaRepository | None = None,
        evolution_service: EvolutionService | None = None,
    ) -> None:
        self.repository = repository or DashboardRepository()
        self.forest_service = forest_service or ForestService()
        self.task_service = task_service or TaskService()
        self.xp_service = xp_service or get_xp_service()
        self.agenda_repository = agenda_repository or AgendaRepository()
        self.evolution_service = evolution_service or EvolutionService(xp_service=self.xp_service)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def get_snapshot(self) -> DashboardSnapshot:
        today_minutes, today_sessions = self.repository.get_today_sessions()
        total_minutes, total_sessions = self.repository.get_totals()
        week_focus = self.repository.get_week_sessions()

        xp_progress = self.xp_service.get_progress()

        last_session = self._build_last_session(self.repository.get_last_session())
        last_task_name, last_task_progress, last_task_status = self._build_last_task()
        course_name, course_lesson, course_progress, course_percent = self._build_current_course()
        evolution = self.evolution_service.get_snapshot()

        return DashboardSnapshot(
            user_name=self._get_user_name(),
            xp=xp_progress.xp_in_level,
            xp_goal=xp_progress.xp_for_next_level,
            level=xp_progress.level,
            level_title=self._resolve_level_title(xp_progress.level),
            streak=self._compute_streak(),
            today_sessions=today_sessions,
            today_minutes=today_minutes,
            goal_target=self._resolve_goal_target(),
            goal_current=today_sessions,
            total_minutes=total_minutes,
            total_sessions=total_sessions,
            productivity_percent=self._compute_productivity(),
            last_session_duration_min=last_session[0],
            last_session_task_name=last_session[1],
            last_session_time=last_session[2],
            last_task_name=last_task_name,
            last_task_progress_label=last_task_progress,
            last_task_status_label=last_task_status,
            current_course_name=course_name,
            current_course_lesson=course_lesson,
            current_course_progress_label=course_progress,
            forest=self.forest_service.build(total_sessions),
            week_focus=week_focus,
            task_focus=self._build_task_focus(),
            xp_total=xp_progress.total_xp,
            recent_xp=self._build_recent_xp(),
            patente=evolution.patente,
            next_patente=evolution.next_patente,
            xp_today=evolution.xp_today,
            xp_week=evolution.xp_week,
            daily_focus=self.repository.get_daily_focus(FOREST_DAYS),
            open_tasks=self._build_open_tasks(),
            tasks_done_today=self.repository.count_tasks_done_today(),
            upcoming_events=self._build_upcoming_events(),
            current_course_percent=course_percent,
            next_achievements=self._build_next_achievements(evolution),
        )

    def get_dynamic_message(self, snapshot: DashboardSnapshot) -> str:
        """Mensagem motivacional baseada no progresso da meta diária."""
        remaining = max(0, snapshot.goal_target - snapshot.today_sessions)
        if snapshot.today_sessions == 0:
            return "Bora começar o dia e plantar sua primeira sessão."
        if snapshot.today_sessions >= snapshot.goal_target:
            return "Meta concluída. Seu ritmo hoje está forte."
        if snapshot.today_sessions == 1:
            return "Você já fez 1 sessão hoje."
        if remaining == 1:
            return "Falta 1 sessão para sua meta."
        return f"Faltam {remaining} sessões para sua meta."

    # ------------------------------------------------------------------
    # XP / Nível / Streak
    # ------------------------------------------------------------------

    def _build_recent_xp(self) -> list[dict]:
        events = self.xp_service.get_recent_activity(RECENT_XP_LIMIT)
        return [
            {
                "activity_type": event.get("activity_type"),
                "title": event.get("title"),
                "xp": int(event.get("xp") or 0),
                "created_at": event.get("created_at"),
            }
            for event in events
        ]

    def _resolve_level_title(self, level: int) -> str:
        return patente_for_level(level)

    def _compute_streak(self) -> int:
        day_strings = self.repository.get_session_days()
        if not day_strings:
            return 0

        days = {
            datetime.strptime(value, "%Y-%m-%d").date()
            for value in day_strings
        }

        streak = 0
        current = date.today()

        if current not in days and (current - timedelta(days=1)) in days:
            current -= timedelta(days=1)

        while current in days:
            streak += 1
            current -= timedelta(days=1)

        return streak

    # ------------------------------------------------------------------
    # Meta diária
    # ------------------------------------------------------------------

    def _resolve_goal_target(self) -> int:
        target = self.repository.get_active_goal_target()
        return target if target and target > 0 else DEFAULT_GOAL_TARGET

    # ------------------------------------------------------------------
    # Última sessão
    # ------------------------------------------------------------------

    def _build_last_session(self, row: dict | None) -> tuple[int | None, str | None, str | None]:
        if not row:
            return None, None, None

        duration = int(row.get("duracao_min") or 0)
        task_name = self.repository.resolve_task_name(row.get("tarefa_id"))
        if not task_name:
            task_name = row.get("observacao") or "Sessão de foco"

        time_value = row.get("fim") or row.get("inicio")
        time_label = self._format_clock(time_value)

        return duration, task_name, time_label

    # ------------------------------------------------------------------
    # Última task / curso (via TaskService, não SQL solto)
    # ------------------------------------------------------------------

    def _build_last_task(self) -> tuple[str | None, str | None, str | None]:
        tasks = [task for task in self.task_service.list_tasks() if task.get("type") != "course"]
        if not tasks:
            return None, None, None

        latest = sorted(
            tasks,
            key=lambda item: item.get("updated_at") or item.get("created_at") or "",
            reverse=True,
        )[0]

        progress = self._task_progress_label(latest)
        status = self._format_task_status(latest.get("status"))
        return latest.get("title", "Task recente"), progress, status

    def _build_current_course(self) -> tuple[str | None, str | None, str | None, int | None]:
        courses = [task for task in self.task_service.list_tasks() if task.get("type") == "course"]
        if not courses:
            return None, None, None, None

        latest = sorted(
            courses,
            key=lambda item: item.get("updated_at") or item.get("created_at") or "",
            reverse=True,
        )[0]

        course = latest.get("course") or {}
        progress = int(course.get("progress", 0) or 0)
        lesson = course.get("current_lesson") or "Aula 1"
        total = int(course.get("total_lessons", 0) or 0)

        progress_label = f"{progress}%"
        if total > 0:
            completed = int(round((progress / 100) * total))
            progress_label = f"{completed}/{total} aulas"

        return latest.get("title", "Curso atual"), lesson, progress_label, max(0, min(100, progress))

    # ------------------------------------------------------------------
    # Hoje: tarefas, agenda e próximas conquistas
    # ------------------------------------------------------------------

    def _build_open_tasks(self) -> list[dict]:
        """Abertas por prioridade e recência; concluídas hoje vêm depois."""
        tasks = [task for task in self.task_service.list_tasks() if task.get("type") != "course"]
        today = date.today().isoformat()

        def recency(task: dict) -> str:
            return task.get("updated_at") or task.get("created_at") or ""

        opened = [task for task in tasks if task.get("status") != "concluida"]
        opened.sort(key=recency, reverse=True)
        opened.sort(key=lambda task: int(task.get("prioridade") or 1), reverse=True)
        done_today = [
            task for task in tasks
            if task.get("status") == "concluida" and recency(task)[:10] == today
        ]
        done_today.sort(key=recency, reverse=True)
        chosen = (opened + done_today)[:OPEN_TASKS_LIMIT]
        return [{"title": task.get("title") or "Sem título", "status": task["status"]} for task in chosen]

    def _build_upcoming_events(self) -> list[dict]:
        try:
            rows = self.agenda_repository.list_upcoming(datetime.now(), UPCOMING_EVENTS_LIMIT)
        except sqlite3.Error:
            logger.exception("Não foi possível ler a agenda; seguindo sem eventos.")
            return []
        return [
            {"title": row["title"], "start": row["start"].strftime("%Y-%m-%d %H:%M:%S")}
            for row in rows
        ]

    def _build_next_achievements(self, evolution) -> list[dict]:
        # Só o que ainda falta: uma meta já batida, mas não reconhecida, não é "próxima".
        pending = [
            item for item in evolution.achievements
            if not item.unlocked and item.current < item.achievement.target
        ]
        pending.sort(key=lambda item: item.current / item.achievement.target, reverse=True)
        return [
            {
                "name": item.achievement.name,
                "rarity": item.achievement.rarity,
                "current": item.current,
                "target": item.achievement.target,
                "unit": item.achievement.unit,
                "percent": int(min(1.0, item.current / item.achievement.target) * 100),
            }
            for item in pending[:NEXT_ACHIEVEMENTS_LIMIT]
        ]

    def _task_progress_label(self, task: dict) -> str:
        if str(task.get("status") or "").lower() in ("concluida", "done"):
            return "100%"

        subtasks = task.get("subtasks") or []
        if not subtasks:
            return "Sem subtarefas"

        completed = sum(1 for item in subtasks if item.get("completed"))
        total = len(subtasks)
        return f"{int((completed / total) * 100) if total else 0}%"

    # ------------------------------------------------------------------
    # Produtividade (com fallback pra tabela legada)
    # ------------------------------------------------------------------

    def _compute_productivity(self) -> int:
        tasks = self.task_service.list_tasks()
        if tasks:
            completed = sum(1 for task in tasks if task.get("status") == "concluida")
            total = len(tasks)
            return int((completed / total) * 100) if total else 0

        total, completed = self.repository.get_legacy_task_counts()
        return int((completed / total) * 100) if total else 0

    # ------------------------------------------------------------------
    # Foco por task (top N)
    # ------------------------------------------------------------------

    def _build_task_focus(self) -> list[dict]:
        rows = self.repository.get_task_focus_totals(limit=4)
        result: list[dict] = []
        for row in rows:
            name = self.repository.resolve_task_name(row.get("tarefa_id")) or "Sem task"
            result.append({"label": name, "minutes": int(row.get("minutes") or 0)})
        return result

    # ------------------------------------------------------------------
    # Helpers de apresentação mínima (não-Qt, reaproveitável por qualquer UI)
    # ------------------------------------------------------------------

    def _get_user_name(self) -> str:
        raw_name = getpass.getuser().replace("_", " ").strip()
        return raw_name.title() if raw_name else "Usuário"

    def _format_clock(self, value: str | None) -> str | None:
        if not value:
            return None
        try:
            return datetime.fromisoformat(str(value)).strftime("%H:%M")
        except ValueError:
            return str(value)[11:16] if len(str(value)) >= 16 else None

    def _format_task_status(self, status: str | None) -> str:
        mapping = {
            "done": "Concluída",
            "in_progress": "Em progresso",
            "pending": "Pendente",
            "concluida": "Concluída",
            "pausada": "Pausada",
            "pendente": "Pendente",
        }
        return mapping.get(str(status or "").lower(), "Sem status")