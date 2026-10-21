"""
Seção "Resumo do dia": título + mensagem dinâmica + 3 cards de métrica
(última sessão, última task, curso atual).

Sem moldura externa: os cards respiram direto sobre o fundo da página.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import HeroViewData
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import ElidedLabel, MetricCard


class DashboardHeroWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        header_row = QHBoxLayout()
        header_row.setSpacing(16)

        title = QLabel("Resumo do dia")
        title.setObjectName("dbSectionTitle")
        header_row.addWidget(title)

        self.dynamic_message_label = ElidedLabel("Seu progresso aparece aqui.")
        self.dynamic_message_label.setObjectName("dbHint")
        self.dynamic_message_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        header_row.addWidget(self.dynamic_message_label, 1)
        root.addLayout(header_row)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        self.last_session_card = MetricCard("Última sessão")
        self.last_task_card = MetricCard("Última task")
        self.course_card = MetricCard("Curso atual")

        cards_row.addWidget(self.last_session_card, 1)
        cards_row.addWidget(self.last_task_card, 1)
        cards_row.addWidget(self.course_card, 1)
        root.addLayout(cards_row)

    def update_data(self, data: HeroViewData) -> None:
        self.dynamic_message_label.set_full_text(data.dynamic_message)

        self.last_session_card.set_value(data.last_session_value)
        self.last_session_card.set_subtitle(data.last_session_subtitle)

        self.last_task_card.set_value(data.last_task_value)
        self.last_task_card.set_subtitle(data.last_task_subtitle)

        self.course_card.set_value(data.course_value)
        self.course_card.set_subtitle(data.course_subtitle)