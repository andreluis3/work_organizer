"""
Página do Dashboard: orquestra o ViewModel e os widgets de cada seção.

Não contém regra de negócio nem formatação: monta o layout e repassa os DTOs
do DashboardViewModel para os widgets. O conteúdo fica numa área de rolagem
própria. Reage ao XP em tempo real (se estiver visível) e, a cada visita,
reproduz a animação de entrada; as atualizações por XP não reanimam a tela.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QGridLayout, QScrollArea, QWidget

from frontend.pyqt_ui.pages.base_page import BasePage
from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import DashboardViewModel
from frontend.pyqt_ui.viewmodels.xp_notifier import get_xp_notifier
from frontend.pyqt_ui.widgets.dashboard.dashboard_anim import fade_in
from frontend.pyqt_ui.widgets.dashboard.dashboard_focus import DashboardFocusWidget
from frontend.pyqt_ui.widgets.dashboard.dashboard_header import DashboardHeaderWidget
from frontend.pyqt_ui.widgets.dashboard.dashboard_panels import (
    DashboardAchievementsWidget,
    DashboardActivityWidget,
    DashboardCourseWidget,
)
from frontend.pyqt_ui.widgets.dashboard.dashboard_today import DashboardTodayWidget

GRID_COLUMNS = 12
CASCADE_STEP_MS = 90


class DashboardPage(BasePage):
    title = "Dashboard"

    evolution_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None, viewmodel: DashboardViewModel | None = None) -> None:
        super().__init__(parent)

        self.viewmodel = viewmodel or DashboardViewModel()
        self.viewmodel.updated.connect(self._apply_viewmodel)
        self._entrance_pending = False

        body = QWidget()
        body.setObjectName("dbScrollBody")
        grid = QGridLayout(body)
        grid.setContentsMargins(2, 4, 14, 28)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(18)
        for col in range(GRID_COLUMNS):
            grid.setColumnStretch(col, 1)

        self.header_widget = DashboardHeaderWidget()
        self.header_widget.evolution_requested.connect(self.evolution_requested)
        self.focus_widget = DashboardFocusWidget()
        self.today_widget = DashboardTodayWidget()
        self.course_widget = DashboardCourseWidget()
        self.achievements_widget = DashboardAchievementsWidget()
        self.activity_widget = DashboardActivityWidget()

        grid.addWidget(self.header_widget, 0, 0, 1, 12)
        grid.addWidget(self.focus_widget, 1, 0, 1, 7)
        grid.addWidget(self.today_widget, 1, 7, 1, 5)
        grid.addWidget(self.course_widget, 2, 0, 1, 4)
        grid.addWidget(self.achievements_widget, 2, 4, 1, 4)
        grid.addWidget(self.activity_widget, 2, 8, 1, 4)

        self.cards = (
            self.header_widget, self.focus_widget, self.today_widget,
            self.course_widget, self.achievements_widget, self.activity_widget,
        )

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
        self._entrance_pending = True
        self.viewmodel.refresh()

    def _on_xp_gained(self, _result) -> None:
        # Fora da tela, o on_show() já recarrega na próxima visita.
        if self.isVisible():
            self.viewmodel.refresh()

    def _apply_viewmodel(self) -> None:
        vm = self.viewmodel
        self.header_widget.update_data(vm.header)
        self.focus_widget.update_data(vm.focus)
        self.today_widget.update_data(vm.today)
        self.course_widget.update_data(vm.course)
        self.achievements_widget.update_data(vm.achievements)
        self.activity_widget.update_data(vm.activity)
        if self._entrance_pending:
            self._entrance_pending = False
            self._play_entrance()

    def _play_entrance(self) -> None:
        """Cards entram em cascata e cada widget anima o seu conteúdo."""
        for index, card in enumerate(self.cards):
            fade_in(card, delay_ms=index * CASCADE_STEP_MS)
        self.header_widget.play()
        self.focus_widget.play()
        self.course_widget.play()
        self.achievements_widget.play()