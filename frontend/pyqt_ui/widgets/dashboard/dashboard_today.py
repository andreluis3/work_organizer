"""Card "Hoje": tarefas (pendentes, pausadas e concluídas hoje) e próximos eventos."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import (
    EventRowViewData,
    TaskRowViewData,
    TodayViewData,
)
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import ElidedLabel, clear_layout


class _TaskRow(QWidget):
    def __init__(self, data: TaskRowViewData, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(10)
        dot = QLabel()
        dot.setObjectName("dbTaskDot")
        dot.setProperty("state", data.state)
        dot.setFixedSize(12, 12)
        layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        title = ElidedLabel(data.title)
        title.setObjectName("dbRowTitle")
        title.setProperty("state", data.state)
        layout.addWidget(title, 1)
        status = QLabel(data.status_text)
        status.setObjectName("dbRowMeta")
        layout.addWidget(status)


class _EventRow(QWidget):
    def __init__(self, data: EventRowViewData, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(10)
        title = ElidedLabel(data.title)
        title.setObjectName("dbRowTitle")
        layout.addWidget(title, 1)
        when = QLabel(data.when_text)
        when.setObjectName("dbRowMeta")
        layout.addWidget(when)


class DashboardTodayWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbCard")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(4)

        title = QLabel("Hoje")
        title.setObjectName("dbSectionTitle")
        root.addWidget(title)
        root.addSpacing(8)

        self.tasks_caption = QLabel("Tarefas")
        self.tasks_caption.setObjectName("dbSubhead")
        root.addWidget(self.tasks_caption)
        self.tasks_box = QVBoxLayout()
        self.tasks_box.setSpacing(0)
        root.addLayout(self.tasks_box)

        root.addSpacing(12)
        events_caption = QLabel("Agenda")
        events_caption.setObjectName("dbSubhead")
        root.addWidget(events_caption)
        self.events_box = QVBoxLayout()
        self.events_box.setSpacing(0)
        root.addLayout(self.events_box)
        root.addStretch(1)

    def update_data(self, data: TodayViewData) -> None:
        self.tasks_caption.setText(data.tasks_caption)
        self._fill(self.tasks_box, [_TaskRow(item) for item in data.tasks], data.tasks_empty_text)
        self._fill(self.events_box, [_EventRow(item) for item in data.events], data.events_empty_text)

    @staticmethod
    def _fill(box: QVBoxLayout, rows: list[QWidget], empty_text: str) -> None:
        clear_layout(box)
        if not rows:
            hint = QLabel(empty_text)
            hint.setObjectName("dbEmptyHint")
            hint.setWordWrap(True)
            box.addWidget(hint)
            return
        for row in rows:
            box.addWidget(row)