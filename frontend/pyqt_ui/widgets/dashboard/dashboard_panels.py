"""Cards menores do Dashboard: curso em andamento, próximas conquistas e atividade."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import (
    AchievementsViewData,
    CourseViewData,
    XpActivityViewData,
)
from frontend.pyqt_ui.widgets.dashboard.dashboard_anim import AnimatedBar
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import ElidedLabel, clear_layout, refresh_style

BAR_STAGGER_MS = 140


def _setup(card: QFrame, title: str) -> QVBoxLayout:
    """Transforma o próprio widget em card com título e devolve o layout."""
    card.setObjectName("dbCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(24, 20, 24, 20)
    layout.setSpacing(4)
    heading = QLabel(title)
    heading.setObjectName("dbSectionTitle")
    layout.addWidget(heading)
    layout.addSpacing(8)
    return layout


class DashboardCourseWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = _setup(self, "Curso em andamento")
        self.name_label = ElidedLabel("")
        self.name_label.setObjectName("dbRowTitle")
        self.detail_label = QLabel("")
        self.detail_label.setObjectName("dbHint")
        self.detail_label.setWordWrap(True)
        self.bar = AnimatedBar()
        self.footer_label = QLabel("")
        self.footer_label.setObjectName("dbHint")
        for widget in (self.name_label, self.detail_label, self.bar, self.footer_label):
            layout.addWidget(widget)
        layout.addStretch(1)

    def update_data(self, data: CourseViewData) -> None:
        self.name_label.set_full_text(data.name)
        self.detail_label.setText(data.detail)
        self.footer_label.setText(data.footer)
        self.footer_label.setVisible(bool(data.footer))
        self.bar.setVisible(data.has_course)
        self.bar.set_progress(data.progress)

    def play(self) -> None:
        self.bar.play(delay_ms=300)


class DashboardAchievementsWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = _setup(self, "Próximas conquistas")
        self._rows = QVBoxLayout()
        self._rows.setSpacing(12)
        self._layout.addLayout(self._rows)
        self._layout.addStretch(1)
        self._bars: list[AnimatedBar] = []

    def update_data(self, data: AchievementsViewData) -> None:
        clear_layout(self._rows)
        self._bars = []
        if not data.items:
            hint = QLabel(data.empty_text)
            hint.setObjectName("dbEmptyHint")
            hint.setWordWrap(True)
            self._rows.addWidget(hint)
            return
        for item in data.items:
            head = QHBoxLayout()
            head.setSpacing(8)
            name = ElidedLabel(item.name)
            name.setObjectName("dbRowTitle")
            rarity = QLabel(item.rarity)
            rarity.setObjectName("dbRarity")
            rarity.setProperty("rarity", item.rarity)
            refresh_style(rarity)
            progress = QLabel(item.progress_text)
            progress.setObjectName("dbRowMeta")
            head.addWidget(name, 1)
            head.addWidget(rarity)
            head.addWidget(progress)
            bar = AnimatedBar()
            bar.set_progress(item.progress)
            self._bars.append(bar)
            box = QVBoxLayout()
            box.setSpacing(6)
            box.addLayout(head)
            box.addWidget(bar)
            self._rows.addLayout(box)

    def play(self) -> None:
        for index, bar in enumerate(self._bars):
            bar.play(delay_ms=300 + index * BAR_STAGGER_MS)


class DashboardActivityWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = _setup(self, "Atividade recente")
        self._rows = QVBoxLayout()
        self._rows.setSpacing(0)
        self._layout.addLayout(self._rows)
        self._layout.addStretch(1)

    def update_data(self, items: tuple[XpActivityViewData, ...]) -> None:
        clear_layout(self._rows)
        if not items:
            hint = QLabel("Conclua tarefas, aulas e sessões de foco para ganhar XP.")
            hint.setObjectName("dbEmptyHint")
            hint.setWordWrap(True)
            self._rows.addWidget(hint)
            return
        for item in items:
            row = QHBoxLayout()
            row.setContentsMargins(0, 5, 0, 5)
            title = ElidedLabel(item.title)
            title.setObjectName("dbRowTitle")
            title.setToolTip(item.meta_text)
            xp = QLabel(item.xp_text)
            xp.setObjectName("dbActivityXp")
            row.addWidget(title, 1)
            row.addWidget(xp, 0, Qt.AlignmentFlag.AlignRight)
            holder = QWidget()
            holder.setLayout(row)
            self._rows.addWidget(holder)