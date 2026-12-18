"""
Página XP & Evolução: perfil, indicadores, conquistas, badges, histórico e
patentes. Só apresentação: os dados chegam prontos pelo EvolutionViewModel.
"""

from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.pages.base_page import BasePage
from frontend.pyqt_ui.viewmodels.evolution_viewmodel import EvolutionViewModel
from frontend.pyqt_ui.viewmodels.xp_notifier import describe_activity, get_xp_notifier

ACHIEVEMENT_FILTERS = ("Todas", "Desbloqueadas", "Pendentes")
MODULES = {
    "task_completed": "Tasks",
    "pomodoro_focus": "Pomodoro",
    "course_lesson": "Cursos",
    "achievement": "Conquistas",
}
BADGE_COLUMNS = 3


def _date(value: str | None, with_time: bool = False) -> str:
    if not value:
        return ""
    parsed = datetime.strptime(value[:19], "%Y-%m-%d %H:%M:%S")
    return parsed.strftime("%d/%m/%Y %H:%M" if with_time else "%d/%m/%Y")


def _number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _label(text: str, name: str, wrap: bool = False) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _bar(current: float, target: float) -> QProgressBar:
    bar = QProgressBar()
    bar.setObjectName("evoBar")
    bar.setRange(0, 1000)
    bar.setValue(int(1000 * min(1.0, current / target)) if target else 0)
    bar.setTextVisible(False)
    bar.setFixedHeight(8)
    return bar


def _clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.deleteLater()


def _scroll_tab() -> tuple[QScrollArea, QWidget]:
    body = QWidget()
    body.setObjectName("evoBody")
    area = QScrollArea()
    area.setObjectName("evoScroll")
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(body)
    return area, body


class EvolutionPage(BasePage):
    title = "XP & Evolução"

    def __init__(self, parent: QWidget | None = None,
                 viewmodel: EvolutionViewModel | None = None) -> None:
        super().__init__(parent)
        self.viewmodel = viewmodel or EvolutionViewModel()
        self.viewmodel.updated.connect(self._apply)
        self.viewmodel.failed.connect(self._show_error)

        self.error_label = _label("", "evoError", wrap=True)
        self.error_label.hide()
        self.content_layout.addWidget(self.error_label)
        self._build_profile()
        self._build_indicators()
        self._build_tabs()

        get_xp_notifier().xp_gained.connect(self._on_xp_gained)

    # ---- construção ----

    def _build_profile(self) -> None:
        card = QFrame()
        card.setObjectName("evoHero")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(6)
        self.patente_label = _label("", "evoPatente", wrap=True)
        self.level_label = _label("", "evoMuted")
        self.level_bar = _bar(0, 1)
        self.next_label = _label("", "evoMuted", wrap=True)
        for widget in (self.patente_label, self.level_label, self.level_bar, self.next_label):
            layout.addWidget(widget)
        self.content_layout.addWidget(card)

    def _build_indicators(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.indicators: dict[str, QLabel] = {}
        for key, caption in (("today", "XP hoje"), ("week", "XP na semana"),
                             ("month", "XP no mês"), ("total", "XP total")):
            card = QFrame()
            card.setObjectName("evoCard")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(16, 10, 16, 10)
            value = _label("0", "evoValue")
            self.indicators[key] = value
            layout.addWidget(value)
            layout.addWidget(_label(caption, "evoMuted"))
            row.addWidget(card, 1)
        self.content_layout.addLayout(row)

    def _build_tabs(self) -> None:
        self.tabs = QTabWidget()
        self.tabs.setObjectName("evoTabs")

        # Conquistas
        page = QWidget()
        page.setObjectName("evoBody")
        layout = QVBoxLayout(page)
        top = QHBoxLayout()
        self.summary_label = _label("", "evoMuted", wrap=True)
        self.achievement_filter = QComboBox()
        self.achievement_filter.addItems(ACHIEVEMENT_FILTERS)
        self.achievement_filter.currentTextChanged.connect(lambda _t: self._fill_achievements())
        top.addWidget(self.summary_label, 1)
        top.addWidget(self.achievement_filter)
        layout.addLayout(top)
        area, body = _scroll_tab()
        self.achievements_layout = QVBoxLayout(body)
        self.achievements_layout.setSpacing(8)
        layout.addWidget(area)
        self.tabs.addTab(page, "Conquistas")

        # Badges
        area, body = _scroll_tab()
        self.badges_layout = QGridLayout(body)
        self.badges_layout.setSpacing(12)
        self.tabs.addTab(area, "Badges")

        # Histórico
        page = QWidget()
        page.setObjectName("evoBody")
        layout = QVBoxLayout(page)
        self.history_filter = QComboBox()
        self.history_filter.addItems(self.viewmodel.filters)
        self.history_filter.currentTextChanged.connect(self.viewmodel.set_history_filter)
        layout.addWidget(self.history_filter, alignment=Qt.AlignmentFlag.AlignLeft)
        self.history_empty = _label("Nenhum XP neste filtro ainda.", "evoMuted")
        layout.addWidget(self.history_empty)
        self.table = QTableWidget(0, 6)
        self.table.setObjectName("evoTable")
        self.table.setHorizontalHeaderLabels(
            ["Data e hora", "Descrição", "Módulo", "Tipo", "Referência", "XP"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        self.tabs.addTab(page, "Histórico")

        # Patentes
        area, body = _scroll_tab()
        self.patentes_layout = QVBoxLayout(body)
        self.patentes_layout.setSpacing(6)
        self.tabs.addTab(area, "Patentes")

        self.content_layout.addWidget(self.tabs, stretch=1)

    # ---- atualização ----

    def on_show(self) -> None:
        super().on_show()
        self.viewmodel.refresh()

    def _on_xp_gained(self, _result) -> None:
        if self.isVisible():
            self.viewmodel.refresh()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    def _apply(self) -> None:
        snap = self.viewmodel.snapshot
        self.error_label.hide()
        progress = snap.progress
        self.patente_label.setText(snap.patente)
        self.level_label.setText(
            f"Nível {progress.level}, com {_number(progress.xp_in_level)} de "
            f"{_number(progress.xp_for_next_level)} XP ({progress.percent:.0f}%)")
        self.level_bar.setValue(int(progress.percent * 10))
        missing = progress.xp_for_next_level - progress.xp_in_level
        self.next_label.setText(
            f"Faltam {_number(missing)} XP para o nível {progress.level + 1}: {snap.next_patente}"
            if snap.next_patente else "Você alcançou o título máximo.")
        for key, value in (("today", snap.xp_today), ("week", snap.xp_week),
                           ("month", snap.xp_month), ("total", progress.total_xp)):
            self.indicators[key].setText(_number(value))
        hours, minutes = divmod(snap.focus_minutes, 60)
        done = sum(1 for s in snap.achievements if s.unlocked)
        self.summary_label.setText(
            f"{done} de {len(snap.achievements)} desbloqueadas. Até agora: "
            f"{snap.tasks_done} tarefas, {hours}h {minutes:02d}min de foco, "
            f"{snap.courses_done} cursos.")
        self._fill_achievements()
        self._fill_badges()
        self._fill_history()
        self._fill_patentes()

    def _fill_achievements(self) -> None:
        snap = self.viewmodel.snapshot
        if snap is None:
            return
        _clear(self.achievements_layout)
        mode = self.achievement_filter.currentText()
        category = None
        for status in snap.achievements:
            if (mode == "Desbloqueadas" and not status.unlocked) or (
                    mode == "Pendentes" and status.unlocked):
                continue
            item = status.achievement
            if item.category != category:
                category = item.category
                self.achievements_layout.addWidget(_label(category, "evoSection"))
            card = QFrame()
            card.setObjectName("evoCard")
            grid = QGridLayout(card)
            grid.setContentsMargins(16, 10, 16, 10)
            grid.addWidget(_label(item.name, "evoName"), 0, 0)
            rarity = _label(f"{item.rarity}, +{_number(item.xp)} XP", "evoRarity")
            rarity.setProperty("rarity", item.rarity)
            grid.addWidget(rarity, 0, 1, Qt.AlignmentFlag.AlignRight)
            if status.unlocked:
                word = "Reconhecida" if status.retroactive else "Desbloqueada"
                extra = ", sem XP retroativo" if status.retroactive else ""
                text = f"{item.description}. {word} em {_date(status.unlocked_at)}{extra}."
            else:
                # arredonda para baixo: 9,99 h não pode aparecer como 10
                shown = int(status.current * 10) / 10
                shown = int(shown) if shown == int(shown) else str(shown).replace(".", ",")
                text = f"{item.description}. Progresso: {shown} de {item.target}."
            grid.addWidget(_label(text, "evoMuted", wrap=True), 1, 0, 1, 2)
            current = item.target if status.unlocked else status.current
            grid.addWidget(_bar(current, item.target), 2, 0, 1, 2)
            self.achievements_layout.addWidget(card)
        if category is None:
            self.achievements_layout.addWidget(_label("Nada por aqui neste filtro.", "evoMuted"))
        self.achievements_layout.addStretch(1)

    def _fill_badges(self) -> None:
        _clear(self.badges_layout)
        for index, status in enumerate(self.viewmodel.snapshot.achievements):
            item = status.achievement
            card = QFrame()
            card.setObjectName("evoBadge")
            card.setProperty("rarity", item.rarity if status.unlocked else "locked")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(14, 12, 14, 12)
            rarity = _label(item.rarity, "evoRarity")
            rarity.setProperty("rarity", item.rarity)
            layout.addWidget(rarity)
            layout.addWidget(_label(item.name, "evoName", wrap=True))
            layout.addWidget(_label(f"{item.category}: {item.description}", "evoMuted", wrap=True))
            state = (f"Desbloqueado em {_date(status.unlocked_at)}"
                     if status.unlocked else "Bloqueado")
            layout.addWidget(_label(state, "evoMuted"))
            self.badges_layout.addWidget(card, index // BADGE_COLUMNS, index % BADGE_COLUMNS)

    def _fill_history(self) -> None:
        history = self.viewmodel.snapshot.history
        self.history_empty.setVisible(not history)
        self.table.setRowCount(len(history))
        for row, event in enumerate(history):
            kind = event["activity_type"]
            cells = (
                _date(event["created_at"], with_time=True),
                event.get("title") or describe_activity(kind),
                MODULES.get(kind, "Outros"),
                "Conquista" if kind == "achievement" else describe_activity(kind),
                str(event["source_id"]) if event.get("source_id") is not None else "",
                f"+{event['xp']}",
            )
            for column, text in enumerate(cells):
                self.table.setItem(row, column, QTableWidgetItem(text))

    def _fill_patentes(self) -> None:
        snap = self.viewmodel.snapshot
        _clear(self.patentes_layout)
        if snap.next_patente:
            self.patentes_layout.addWidget(_label(
                f"Próxima: nível {snap.progress.level + 1}, {snap.next_patente}", "evoMuted"))
        for level, name, reached_at in snap.reached:
            when = f", alcançada em {_date(reached_at)}" if reached_at else ""
            self.patentes_layout.addWidget(_label(f"Nível {level}: {name}{when}", "evoName"))
        self.patentes_layout.addStretch(1)