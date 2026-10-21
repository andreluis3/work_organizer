"""
Painel "Floresta de foco": grid de árvores + estatísticas rápidas
(foco total, produtividade).
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import ForestViewData
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import (
    ElidedLabel,
    MetricCard,
    clear_layout,
)

TREES_PER_ROW = 4
TREE_CELL_SIZE = 52


class DashboardForestWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbCard")

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(10)

        title = QLabel("Floresta de foco")
        title.setObjectName("dbSectionTitle")
        root.addWidget(title)

        self.message_label = ElidedLabel("Plante sua primeira árvore.")
        self.message_label.setObjectName("dbHint")
        root.addWidget(self.message_label)

        self.forest_grid = QGridLayout()
        self.forest_grid.setSpacing(8)
        self.forest_grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        root.addLayout(self.forest_grid)

        root.addStretch(1)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.total_focus_card = MetricCard("Foco total")
        self.productivity_card = MetricCard("Produtividade")
        stats_row.addWidget(self.total_focus_card, 1)
        stats_row.addWidget(self.productivity_card, 1)
        root.addLayout(stats_row)

    def update_data(self, data: ForestViewData) -> None:
        self.message_label.set_full_text(data.message)

        clear_layout(self.forest_grid)

        if not data.trees:
            empty = QLabel("Sem árvores por enquanto.")
            empty.setObjectName("dbEmptyHint")
            self.forest_grid.addWidget(empty, 0, 0)
        else:
            for index, tree in enumerate(data.trees):
                cell = QFrame()
                cell.setObjectName("dbTreeCell")
                cell.setFixedSize(TREE_CELL_SIZE, TREE_CELL_SIZE)
                cell_layout = QVBoxLayout(cell)
                cell_layout.setContentsMargins(0, 0, 0, 0)
                emoji = QLabel(tree)
                emoji.setObjectName("dbTreeEmoji")
                emoji.setAlignment(Qt.AlignmentFlag.AlignCenter)
                cell_layout.addWidget(emoji)
                self.forest_grid.addWidget(
                    cell, index // TREES_PER_ROW, index % TREES_PER_ROW
                )

        self.total_focus_card.set_value(data.total_focus_text)
        self.total_focus_card.set_subtitle(data.total_focus_subtitle)
        self.productivity_card.set_value(data.productivity_text)
        self.productivity_card.set_subtitle(data.productivity_subtitle)