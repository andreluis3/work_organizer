# frontend/pyqt_ui/viewmodels/dashboard_viewmodel.py
"""
ViewModel do Dashboard.

Ponte entre DashboardController (dados crus) e os widgets Qt (dados prontos
para exibir). Responsabilidade única: transformar o DashboardSnapshot em
DTOs de apresentação, um por seção da tela, sem SQL, sem regra de negócio
e sem widgets. Se a pergunta for "qual é o fato?", a resposta mora no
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
from backend.services.xp_service import XP_COURSE_LESSON
from frontend.pyqt_ui.viewmodels.xp_notifier import describe_activity

WEEKDAYS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
WEEK_DAYS = 7
STATUS_TEXT = {"pendente": "Pendente", "pausada": "Pausada", "concluida": "Concluída"}


# ----------------------------------------------------------------------
# DTOs de apresentação, um por widget, imutáveis
# ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XpActivityViewData:
    title: str  # "Terminar a Metodologia"
    xp_text: str  # "+50"
    meta_text: str  # "Tarefa concluída · hoje 14:32"


@dataclass(frozen=True, slots=True)
class HeaderViewData:
    patente_text: str  # "Shogun"
    level_badge_text: str  # "Nv 20"
    ring_progress: float  # 0.0 a 1.0
    percent_value: int  # 58
    remaining_text: str  # "faltam 440 XP para"
    next_patente_text: str  # "Sargento" ("" no nível máximo)
    streak_text: str  # "3 dias seguidos" ("" sem sequência)
    xp_today_text: str  # "+90"
    xp_week_text: str  # "+430"
    xp_total_text: str  # "11.060"


@dataclass(frozen=True, slots=True)
class TreeViewData:
    ratio: float  # 0.0 a 1.0: tamanho relativo ao melhor dia da janela
    has_focus: bool
    tip: str  # "Seg 14/12 · 2h 15m"


@dataclass(frozen=True, slots=True)
class BarViewData:
    label: str  # "Seg" ou "Hoje"
    ratio: float
    is_today: bool
    tip: str


@dataclass(frozen=True, slots=True)
class FocusViewData:
    summary: str  # "6h 55m na semana · hoje 3 de 5 sessões"
    caption: str
    trees: tuple[TreeViewData, ...]
    minutes_bars: tuple[BarViewData, ...]
    sessions_bars: tuple[BarViewData, ...]
    empty_text: str  # mostrado quando não há nenhum foco na janela
    has_focus: bool


@dataclass(frozen=True, slots=True)
class TaskRowViewData:
    title: str
    state: str  # pendente | pausada | concluida (o QSS pinta a bolinha)
    status_text: str


@dataclass(frozen=True, slots=True)
class EventRowViewData:
    title: str
    when_text: str  # "hoje 14:00"


@dataclass(frozen=True, slots=True)
class TodayViewData:
    tasks_caption: str
    tasks: tuple[TaskRowViewData, ...]
    tasks_empty_text: str
    events: tuple[EventRowViewData, ...]
    events_empty_text: str


@dataclass(frozen=True, slots=True)
class CourseViewData:
    has_course: bool
    name: str
    detail: str
    progress: float
    footer: str


@dataclass(frozen=True, slots=True)
class AchievementRowViewData:
    name: str
    rarity: str
    progress_text: str  # "38 de 50 h"
    progress: float


@dataclass(frozen=True, slots=True)
class AchievementsViewData:
    items: tuple[AchievementRowViewData, ...]
    empty_text: str


# ----------------------------------------------------------------------
# ViewModel
# ----------------------------------------------------------------------


class DashboardViewModel(QObject):
    """Emite `updated` a cada novo snapshot; a DashboardPage repassa os DTOs."""

    updated = pyqtSignal()

    def __init__(self, controller: DashboardController | None = None) -> None:
        super().__init__()
        self.controller = controller or DashboardController()

        self.header: HeaderViewData | None = None
        self.focus: FocusViewData | None = None
        self.today: TodayViewData | None = None
        self.course: CourseViewData | None = None
        self.achievements: AchievementsViewData | None = None
        self.activity: tuple[XpActivityViewData, ...] = ()

    def refresh(self) -> None:
        snapshot = self.controller.get_snapshot()

        self.header = self._build_header(snapshot)
        self.focus = self._build_focus(snapshot)
        self.today = self._build_today(snapshot)
        self.course = self._build_course(snapshot)
        self.achievements = self._build_achievements(snapshot)
        self.activity = tuple(self._build_activity(item) for item in snapshot.recent_xp)

        self.updated.emit()

    # ------------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------------

    def _build_header(self, snapshot: DashboardSnapshot) -> HeaderViewData:
        remaining = max(0, snapshot.xp_goal - snapshot.xp)
        next_patente = snapshot.next_patente or ""
        return HeaderViewData(
            patente_text=snapshot.patente or snapshot.level_title,
            level_badge_text=f"Nv {snapshot.level}",
            ring_progress=snapshot.xp_progress,
            percent_value=int(round(snapshot.xp_progress * 100)),
            remaining_text=f"faltam {remaining} XP para" if next_patente else "título máximo alcançado",
            next_patente_text=next_patente,
            streak_text=self._streak_text(snapshot.streak),
            xp_today_text=f"+{self._format_thousands(snapshot.xp_today)}",
            xp_week_text=f"+{self._format_thousands(snapshot.xp_week)}",
            xp_total_text=self._format_thousands(snapshot.xp_total),
        )

    def _build_focus(self, snapshot: DashboardSnapshot) -> FocusViewData:
        days = snapshot.daily_focus
        week = days[-WEEK_DAYS:]
        peak_minutes = max((item["minutes"] for item in days), default=0)
        week_peak_minutes = max((item["minutes"] for item in week), default=0)
        week_peak_sessions = max((item["sessions"] for item in week), default=0)

        trees = tuple(
            TreeViewData(
                ratio=item["minutes"] / peak_minutes if peak_minutes else 0.0,
                has_focus=item["minutes"] > 0,
                tip=f"{self._day_name(item)} · "
                + (self._format_minutes(item["minutes"]) if item["minutes"] else "sem foco"),
            )
            for item in days
        )
        minutes_bars = tuple(
            BarViewData(
                label=self._bar_label(item),
                ratio=item["minutes"] / week_peak_minutes if week_peak_minutes else 0.0,
                is_today=item["date"] == date.today().isoformat(),
                tip=f"{self._day_name(item)} · {self._format_minutes(item['minutes'])}"
                f" · {self._format_sessions(item['sessions'])}",
            )
            for item in week
        )
        sessions_bars = tuple(
            BarViewData(
                label=bar.label,
                ratio=item["sessions"] / week_peak_sessions if week_peak_sessions else 0.0,
                is_today=bar.is_today,
                tip=f"{self._day_name(item)} · {self._format_sessions(item['sessions'])}",
            )
            for bar, item in zip(minutes_bars, week)
        )
        week_total = sum(item["minutes"] for item in week)
        return FocusViewData(
            summary=(
                f"{self._format_minutes(week_total)} na semana · "
                f"hoje {snapshot.goal_current} de {snapshot.goal_target} sessões"
            ),
            caption=f"Últimos {len(days)} dias · quanto mais foco, maior a árvore",
            trees=trees,
            minutes_bars=minutes_bars,
            sessions_bars=sessions_bars,
            empty_text="Sem foco registrado ainda. Sua primeira sessão planta a primeira árvore.",
            has_focus=peak_minutes > 0,
        )

    def _build_today(self, snapshot: DashboardSnapshot) -> TodayViewData:
        done = snapshot.tasks_done_today
        caption = "Tarefas"
        if done:
            caption += f" · {done} concluída hoje" if done == 1 else f" · {done} concluídas hoje"
        return TodayViewData(
            tasks_caption=caption,
            tasks=tuple(
                TaskRowViewData(
                    title=str(item["title"]),
                    state=str(item["status"]),
                    status_text=STATUS_TEXT.get(str(item["status"]), "Pendente"),
                )
                for item in snapshot.open_tasks
            ),
            tasks_empty_text="Nenhuma tarefa aberta. Crie uma na página Tasks.",
            events=tuple(
                EventRowViewData(title=str(item["title"]), when_text=self._event_when(item["start"]))
                for item in snapshot.upcoming_events
            ),
            events_empty_text="Nenhum evento próximo. Adicione na página Agenda.",
        )

    def _build_course(self, snapshot: DashboardSnapshot) -> CourseViewData:
        if not snapshot.current_course_name:
            return CourseViewData(False, "Nenhum curso em andamento",
                                  "Adicione um curso na página Tasks para acompanhar.", 0.0, "")
        percent = snapshot.current_course_percent or 0
        return CourseViewData(
            has_course=True,
            name=snapshot.current_course_name,
            detail=f"{snapshot.current_course_lesson} · {snapshot.current_course_progress_label}",
            progress=percent / 100,
            footer=f"{percent}% concluído · +{XP_COURSE_LESSON} XP por aula",
        )

    def _build_achievements(self, snapshot: DashboardSnapshot) -> AchievementsViewData:
        return AchievementsViewData(
            items=tuple(
                AchievementRowViewData(
                    name=item["name"],
                    rarity=item["rarity"],
                    progress_text=self._progress_text(item["current"], item["target"], item["unit"]),
                    progress=min(1.0, item["current"] / item["target"]),
                )
                for item in snapshot.next_achievements
            ),
            empty_text="Todas as conquistas já foram desbloqueadas.",
        )

    def _build_activity(self, item: dict) -> XpActivityViewData:
        label = describe_activity(item.get("activity_type"))
        when = self._format_when(item.get("created_at"))
        return XpActivityViewData(
            title=str(item.get("title") or label),
            xp_text=f"+{int(item.get('xp') or 0)}",
            meta_text=f"{label} · {when}" if when else label,
        )

    # ------------------------------------------------------------------
    # Formatadores privados (fato -> texto de apresentação)
    # ------------------------------------------------------------------

    @staticmethod
    def _day_of(item: dict) -> date:
        return date.fromisoformat(item["date"])

    def _day_name(self, item: dict) -> str:
        day = self._day_of(item)
        if day == date.today():
            return "Hoje"
        return f"{WEEKDAYS[day.weekday()]} {day:%d/%m}"

    def _bar_label(self, item: dict) -> str:
        day = self._day_of(item)
        return "Hoje" if day == date.today() else WEEKDAYS[day.weekday()]

    def _event_when(self, start: str) -> str:
        moment = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
        clock = moment.strftime("%H:%M")
        delta = (moment.date() - date.today()).days
        if delta <= 0:
            return f"hoje {clock}"
        if delta == 1:
            return f"amanhã {clock}"
        if delta < 7:
            return f"{WEEKDAYS[moment.weekday()].lower()} {clock}"
        return f"{moment:%d/%m} {clock}"

    def _progress_text(self, current: float, target: int, unit: str) -> str:
        shown = int(current * 10) / 10  # 9,99 h nunca aparece como 10
        text = str(int(shown)) if shown == int(shown) else str(shown).replace(".", ",")
        suffix = " h" if unit == "horas de foco" else ""
        return f"{text} de {target}{suffix}"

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

    def _streak_text(self, streak: int) -> str:
        if streak <= 0:
            return ""
        return "1 dia seguido" if streak == 1 else f"{streak} dias seguidos"