# frontend/pyqt_ui/viewmodels/dashboard_viewmodel.py
"""
ViewModel do Dashboard.

Ponte entre DashboardController (dados crus) e os widgets Qt (dados prontos
para exibir). Responsabilidade única: transformar o DashboardSnapshot em
DTOs de apresentação, um por seção da tela — sem SQL, sem regra de negócio,
sem widgets. Se uma pergunta for "qual é o fato?", a resposta mora no
DashboardService. Se for "como eu escrevo esse fato na tela?", mora aqui.

Os DTOs só têm tipos simples (str, int, float, tuple): dá para serializá-los
ou reescrevê-los em outro cliente (app/site) sem mexer no backend.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QObject, pyqtSignal

from backend.controllers.dashboard_controller import DashboardController
from backend.services.dashboard_service import DashboardSnapshot
from frontend.pyqt_ui.viewmodels.xp_notifier import describe_activity

FOREST_PREVIEW_SIZE = 8
"""Quantas árvores o Dashboard mostra. Regra de apresentação, não de domínio —
outras telas podem usar um número diferente sem o backend saber disso."""


# ----------------------------------------------------------------------
# DTOs de apresentação — um por widget, imutáveis
# ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XpActivityViewData:
    title: str  # "Terminar a Metodologia"
    xp_text: str  # "+50"
    meta_text: str  # "Tarefa concluída · hoje 14:32"


@dataclass(frozen=True, slots=True)
class HeaderViewData:
    welcome_text: str
    level_number_text: str  # "4" (vai dentro do selo de nível)
    level_title_text: str  # "Nível 4 · Flow Architect"
    xp_value_text: str  # "65 / 100 XP"
    xp_total_text: str  # "1.250 XP no total"
    xp_progress: float  # 0.0–1.0, pronto pra barra
    xp_caption: str  # "Faltam 35 XP para o nível 5"
    streak_value_text: str
    streak_hint_text: str
    recent_xp: tuple[XpActivityViewData, ...] = ()


@dataclass(frozen=True, slots=True)
class HeroViewData:
    dynamic_message: str
    last_session_value: str
    last_session_subtitle: str
    last_task_value: str
    last_task_subtitle: str
    course_value: str
    course_subtitle: str


@dataclass(frozen=True, slots=True)
class GoalViewData:
    goal_label: str  # "3/5 sessões"
    goal_percent_text: str  # "60%"
    goal_progress: float  # 0.0–1.0
    goal_hint: str
    is_completed: bool  # widget decide a cor via QSS state, não o ViewModel


@dataclass(frozen=True, slots=True)
class ForestViewData:
    trees: list[str]  # já cortado nas últimas N árvores
    message: str
    total_focus_text: str  # "1h 30m"
    total_focus_subtitle: str
    productivity_text: str  # "72%"
    productivity_subtitle: str


@dataclass(frozen=True, slots=True)
class ChartsViewData:
    week_labels: list[str]
    week_minutes: list[int]
    week_sessions: list[int]
    week_minutes_text: list[str]  # "45 min", "1h 20m" — para rótulos e tooltips
    week_sessions_text: list[str]  # "1 sessão", "3 sessões"
    minutes_summary: str  # "3h 20m na semana"
    sessions_summary: str  # "12 sessões na semana"


# ----------------------------------------------------------------------
# ViewModel
# ----------------------------------------------------------------------


class DashboardViewModel(QObject):
    """
    Emite `updated` sempre que um novo snapshot é processado. A DashboardPage
    escuta esse sinal e repassa `self.header`, `self.hero` etc. para os
    widgets correspondentes.
    """

    updated = pyqtSignal()

    def __init__(self, controller: DashboardController | None = None) -> None:
        super().__init__()
        self.controller = controller or DashboardController()

        self.header: HeaderViewData | None = None
        self.hero: HeroViewData | None = None
        self.goal: GoalViewData | None = None
        self.forest: ForestViewData | None = None
        self.charts: ChartsViewData | None = None

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        snapshot = self.controller.get_snapshot()

        self.header = self._build_header(snapshot)
        self.hero = self._build_hero(snapshot)
        self.goal = self._build_goal(snapshot)
        self.forest = self._build_forest(snapshot)
        self.charts = self._build_charts(snapshot)

        self.updated.emit()

    # ------------------------------------------------------------------
    # Builders — um por seção/widget
    # ------------------------------------------------------------------

    def _build_header(self, snapshot: DashboardSnapshot) -> HeaderViewData:
        remaining = max(0, snapshot.xp_goal - snapshot.xp)
        return HeaderViewData(
            welcome_text=f"Bem-vindo de volta, {snapshot.user_name}",
            level_number_text=str(snapshot.level),
            level_title_text=f"Nível {snapshot.level} · {snapshot.level_title}",
            xp_value_text=f"{snapshot.xp} / {snapshot.xp_goal} XP",
            xp_total_text=f"{self._format_thousands(snapshot.xp_total)} XP no total",
            xp_progress=snapshot.xp_progress,
            xp_caption=f"Faltam {remaining} XP para o nível {snapshot.level + 1}",
            streak_value_text=self._streak_value_text(snapshot.streak),
            streak_hint_text=self._streak_hint_text(snapshot.streak),
            recent_xp=tuple(self._build_activity(item) for item in snapshot.recent_xp),
        )

    def _build_hero(self, snapshot: DashboardSnapshot) -> HeroViewData:
        last_session_value = (
            f"{snapshot.last_session_duration_min} min"
            if snapshot.last_session_duration_min is not None
            else "--"
        )
        last_session_subtitle = (
            f"{snapshot.last_session_task_name or 'Sessão de foco'} · "
            f"{snapshot.last_session_time or '--:--'}"
            if snapshot.last_session_duration_min is not None
            else "Sem registro recente"
        )

        last_task_value = snapshot.last_task_name or "Nenhuma task recente"
        last_task_subtitle = (
            f"{snapshot.last_task_progress_label} · {snapshot.last_task_status_label}"
            if snapshot.last_task_name
            else "Sem progresso recente"
        )

        course_value = snapshot.current_course_name or "Nenhum curso em andamento"
        course_subtitle = (
            f"{snapshot.current_course_lesson} · {snapshot.current_course_progress_label}"
            if snapshot.current_course_name
            else "Adicione um curso para acompanhar."
        )

        return HeroViewData(
            dynamic_message=self.controller.get_dynamic_message(snapshot),
            last_session_value=last_session_value,
            last_session_subtitle=last_session_subtitle,
            last_task_value=last_task_value,
            last_task_subtitle=last_task_subtitle,
            course_value=course_value,
            course_subtitle=course_subtitle,
        )

    def _build_goal(self, snapshot: DashboardSnapshot) -> GoalViewData:
        percent = int(snapshot.goal_progress * 100)
        return GoalViewData(
            goal_label=f"{snapshot.goal_current}/{snapshot.goal_target} sessões",
            goal_percent_text=f"{percent}%",
            goal_progress=snapshot.goal_progress,
            goal_hint=self._goal_hint_text(snapshot.goal_current, snapshot.goal_target),
            is_completed=percent >= 100,
        )

    def _build_forest(self, snapshot: DashboardSnapshot) -> ForestViewData:
        trees = snapshot.forest.trees[-FOREST_PREVIEW_SIZE:]
        return ForestViewData(
            trees=trees,
            message=snapshot.forest.message,
            total_focus_text=self._format_minutes(snapshot.total_minutes),
            total_focus_subtitle=f"{snapshot.today_minutes} min hoje",
            productivity_text=f"{snapshot.productivity_percent}%",
            productivity_subtitle="Taxa de conclusão atual",
        )

    def _build_charts(self, snapshot: DashboardSnapshot) -> ChartsViewData:
        minutes = [int(item["minutes"]) for item in snapshot.week_focus]
        sessions = [int(item["sessions"]) for item in snapshot.week_focus]
        return ChartsViewData(
            week_labels=[str(item["label"]) for item in snapshot.week_focus],
            week_minutes=minutes,
            week_sessions=sessions,
            week_minutes_text=[self._format_minutes(value) for value in minutes],
            week_sessions_text=[self._format_sessions(value) for value in sessions],
            minutes_summary=f"{self._format_minutes(sum(minutes))} na semana",
            sessions_summary=f"{self._format_sessions(sum(sessions))} na semana",
        )

    def _build_activity(self, item: dict) -> XpActivityViewData:
        label = describe_activity(item.get("activity_type"))
        when = self._format_when(item.get("created_at"))
        meta = f"{label} · {when}" if when else label
        return XpActivityViewData(
            title=str(item.get("title") or label),
            xp_text=f"+{int(item.get('xp') or 0)}",
            meta_text=meta,
        )

    # ------------------------------------------------------------------
    # Formatadores privados (texto/número -> texto de apresentação)
    # ------------------------------------------------------------------

    def _format_minutes(self, minutes: int) -> str:
        hours, remainder = divmod(max(0, minutes), 60)
        if hours:
            return f"{hours}h {remainder:02d}m"
        return f"{remainder} min"

    def _format_sessions(self, count: int) -> str:
        return f"{count} sessão" if count == 1 else f"{count} sessões"

    def _format_thousands(self, value: int) -> str:
        return f"{max(0, int(value)):,}".replace(",", ".")

    def _format_when(self, value: str | None) -> str:
        if not value:
            return ""
        try:
            moment = datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return ""
        clock = moment.strftime("%H:%M")
        today = date.today()
        if moment.date() == today:
            return f"hoje {clock}"
        if moment.date() == today - timedelta(days=1):
            return f"ontem {clock}"
        return f"{moment.strftime('%d/%m')} {clock}"

    def _streak_value_text(self, streak: int) -> str:
        return "1 dia seguido" if streak == 1 else f"{streak} dias seguidos"

    def _streak_hint_text(self, streak: int) -> str:
        if streak <= 0:
            return "Comece hoje para abrir sua sequência."
        if streak < 3:
            return "Sua consistência já começou a aparecer."
        if streak < 7:
            return "Boa fase. Continue protegendo esse ritmo."
        return "Sequência forte. Hoje vale ouro."

    def _goal_hint_text(self, current: int, target: int) -> str:
        if current >= target:
            return "Meta concluída. Excelente consistência."
        remaining = max(0, target - current)
        if remaining == 1:
            return "Falta 1 sessão para fechar sua meta."
        return f"Faltam {remaining} sessões para completar o dia."