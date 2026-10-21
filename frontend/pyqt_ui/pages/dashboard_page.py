"""
Página do Dashboard: orquestra o ViewModel e os widgets de cada seção.

Não contém regra de negócio nem formatação — apenas monta o layout e
repassa os DTOs do DashboardViewModel para os widgets corretos.

O conteúdo fica dentro de uma área de rolagem própria: em janelas baixas
nada é espremido nem cortado, a página só rola.

Reage ao XP em tempo real: quando qualquer parte do app concede XP e o
dashboard está visível, ele se atualiza na hora.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QGridLayout, QScrollArea, QWidget

from frontend.pyqt_ui.pages.base_page import BasePage
from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import DashboardViewModel
from frontend.pyqt_ui.viewmodels.xp_notifier import get_xp_notifier
from frontend.pyqt_ui.widgets.dashboard.dashboard_charts import DashboardChartsWidget
from frontend.pyqt_ui.widgets.dashboard.dashboard_forest import DashboardForestWidget
from frontend.pyqt_ui.widgets.dashboard.dashboard_goal import DashboardGoalWidget
from frontend.pyqt_ui.widgets.dashboard.dashboard_header import DashboardHeaderWidget
from frontend.pyqt_ui.widgets.dashboard.dashboard_hero import DashboardHeroWidget


class DashboardPage(BasePage):
    title = "Dashboard"

    def __init__(self, parent: QWidget | None = None, viewmodel: DashboardViewModel | None = None) -> None:
        super().__init__(parent)

        self.viewmodel = viewmodel or DashboardViewModel()
        self.viewmodel.updated.connect(self._apply_viewmodel)

        body = QWidget()
        body.setObjectName("dbScrollBody")
        grid = QGridLayout(body)
        grid.setContentsMargins(2, 4, 14, 28)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(18)
        for col in range(3):
            grid.setColumnStretch(col, 1)

        self.header_widget = DashboardHeaderWidget()
        grid.addWidget(self.header_widget, 0, 0, 1, 3)

        self.hero_widget = DashboardHeroWidget()
        grid.addWidget(self.hero_widget, 1, 0, 1, 3)

        self.charts_widget = DashboardChartsWidget()
        grid.addWidget(self.charts_widget, 2, 0, 1, 3)

        self.goal_widget = DashboardGoalWidget()
        grid.addWidget(self.goal_widget, 3, 0, 1, 2)

        self.forest_widget = DashboardForestWidget()
        grid.addWidget(self.forest_widget, 3, 2, 1, 1)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("dbScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(body)
        self.content_layout.addWidget(self.scroll, stretch=1)

        get_xp_notifier().xp_gained.connect(self._on_xp_gained)

    def on_show(self) -> None:
        super().on_show()
        self.viewmodel.refresh()

    def _on_xp_gained(self, _result) -> None:
        # Fora da tela, o on_show() já recarrega na próxima visita.
        if self.isVisible():
            self.viewmodel.refresh()

    def _apply_viewmodel(self) -> None:
        self.header_widget.update_data(self.viewmodel.header)
        self.hero_widget.update_data(self.viewmodel.hero)
        self.goal_widget.update_data(self.viewmodel.goal)
        self.forest_widget.update_data(self.viewmodel.forest)
        self.charts_widget.update_data(self.viewmodel.charts)