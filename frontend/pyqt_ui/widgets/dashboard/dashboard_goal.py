"""
Card de meta diária: sessões concluídas hoje vs meta configurada.

A cor (verde -> ciano ao completar) é decidida via propriedade dinâmica
de QSS ("completed"), não por lógica Python de cor — isso é 100%
responsabilidade visual do tema.
"""

from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import GoalViewData
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import refresh_style

BAR_RESOLUTION = 1000
BAR_ANIMATION_MS = 480


class DashboardGoalWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbCard")
        self._bar_initialized = False

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(10)

        header_row = QHBoxLayout()
        header_row.setSpacing(12)

        title = QLabel("Meta diária")
        title.setObjectName("dbSectionTitle")
        header_row.addWidget(title)
        header_row.addStretch(1)

        self.goal_percent_label = QLabel("0%")
        self.goal_percent_label.setObjectName("dbGoalPercent")
        self.goal_percent_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_row.addWidget(self.goal_percent_label)
        root.addLayout(header_row)

        self.goal_label = QLabel("0/5 sessões")
        self.goal_label.setObjectName("dbGoalCount")
        root.addWidget(self.goal_label)

        root.addSpacing(4)

        self.goal_bar = QProgressBar()
        self.goal_bar.setObjectName("dbGoalBar")
        self.goal_bar.setRange(0, BAR_RESOLUTION)
        self.goal_bar.setTextVisible(False)
        self.goal_bar.setFixedHeight(12)
        root.addWidget(self.goal_bar)

        self.goal_hint_label = QLabel("Cada sessão concluída empurra sua meta para frente.")
        self.goal_hint_label.setObjectName("dbHint")
        self.goal_hint_label.setWordWrap(True)
        root.addWidget(self.goal_hint_label)

        root.addStretch(1)

        self._bar_animation = QPropertyAnimation(self.goal_bar, b"value", self)
        self._bar_animation.setDuration(BAR_ANIMATION_MS)
        self._bar_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def update_data(self, data: GoalViewData) -> None:
        self.goal_label.setText(data.goal_label)
        self.goal_percent_label.setText(data.goal_percent_text)
        self.goal_hint_label.setText(data.goal_hint)
        self._set_bar(int(round(data.goal_progress * BAR_RESOLUTION)))

        state = "true" if data.is_completed else "false"
        self.goal_bar.setProperty("completed", state)
        self.goal_percent_label.setProperty("completed", state)
        refresh_style(self.goal_bar)
        refresh_style(self.goal_percent_label)

    def _set_bar(self, target: int) -> None:
        target = max(0, min(BAR_RESOLUTION, target))
        self._bar_animation.stop()
        current = self.goal_bar.value()
        if not self._bar_initialized or target <= current:
            self.goal_bar.setValue(target)
            self._bar_initialized = True
            return
        self._bar_animation.setStartValue(current)
        self._bar_animation.setEndValue(target)
        self._bar_animation.start()