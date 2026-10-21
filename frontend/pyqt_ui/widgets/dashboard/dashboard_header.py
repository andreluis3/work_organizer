"""
Cabeçalho do Dashboard: card de XP em destaque.

Selo de nível, boas-vindas, "65 / 100 XP", barra animada, painel de streak e
as últimas atividades que renderam XP.

Widget burro: recebe um HeaderViewData já pronto do DashboardViewModel e
apenas atualiza labels/barra. Nenhum cálculo aqui.
"""

from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import (
    HeaderViewData,
    XpActivityViewData,
)
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import ElidedLabel, clear_layout

BAR_RESOLUTION = 1000  # a barra usa 0..1000 para animar suave
BAR_ANIMATION_MS = 520
ACTIVITY_SLOTS = 3


class _XpActivityItem(QFrame):
    def __init__(self, data: XpActivityViewData, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbActivityItem")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 14, 10)
        layout.setSpacing(12)

        xp_label = QLabel(data.xp_text)
        xp_label.setObjectName("dbActivityXp")
        xp_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(xp_label, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title = ElidedLabel(data.title)
        title.setObjectName("dbActivityTitle")
        text_col.addWidget(title)
        meta = ElidedLabel(data.meta_text)
        meta.setObjectName("dbActivityMeta")
        text_col.addWidget(meta)
        layout.addLayout(text_col, 1)


class DashboardHeaderWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbXpCard")
        self._bar_initialized = False

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 24, 26, 22)
        root.setSpacing(18)

        top = QHBoxLayout()
        top.setSpacing(22)

        self.level_badge = QLabel("1")
        self.level_badge.setObjectName("dbLevelBadge")
        self.level_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.level_badge.setFixedSize(72, 72)
        top.addWidget(self.level_badge, 0, Qt.AlignmentFlag.AlignTop)

        center = QVBoxLayout()
        center.setSpacing(4)

        self.welcome_label = QLabel("Bem-vindo de volta")
        self.welcome_label.setObjectName("dbWelcome")
        center.addWidget(self.welcome_label)

        self.level_title_label = QLabel("Nível 1")
        self.level_title_label.setObjectName("dbLevelTitle")
        center.addWidget(self.level_title_label)

        center.addSpacing(8)

        xp_row = QHBoxLayout()
        xp_row.setSpacing(12)
        self.xp_value_label = QLabel("0 / 100 XP")
        self.xp_value_label.setObjectName("dbXpValue")
        xp_row.addWidget(self.xp_value_label)
        xp_row.addStretch(1)
        self.xp_total_label = QLabel("0 XP no total")
        self.xp_total_label.setObjectName("dbXpTotal")
        xp_row.addWidget(self.xp_total_label)
        center.addLayout(xp_row)

        self.xp_bar = QProgressBar()
        self.xp_bar.setObjectName("dbXpBar")
        self.xp_bar.setRange(0, BAR_RESOLUTION)
        self.xp_bar.setTextVisible(False)
        self.xp_bar.setFixedHeight(12)
        center.addWidget(self.xp_bar)

        self.xp_caption = QLabel("")
        self.xp_caption.setObjectName("dbXpCaption")
        center.addWidget(self.xp_caption)

        top.addLayout(center, 1)

        streak_panel = QFrame()
        streak_panel.setObjectName("dbStreak")
        streak_panel.setMinimumWidth(210)
        streak_panel.setMaximumWidth(250)
        streak_layout = QVBoxLayout(streak_panel)
        streak_layout.setContentsMargins(18, 16, 18, 16)
        streak_layout.setSpacing(4)

        streak_title = QLabel("SEQUÊNCIA")
        streak_title.setObjectName("dbStreakTitle")
        streak_layout.addWidget(streak_title)

        self.streak_value_label = QLabel("0 dias")
        self.streak_value_label.setObjectName("dbStreakValue")
        streak_layout.addWidget(self.streak_value_label)

        self.streak_hint_label = QLabel("Mantenha o ritmo hoje.")
        self.streak_hint_label.setObjectName("dbStreakHint")
        self.streak_hint_label.setWordWrap(True)
        streak_layout.addWidget(self.streak_hint_label)
        streak_layout.addStretch(1)

        top.addWidget(streak_panel, 0)
        root.addLayout(top)

        divider = QFrame()
        divider.setObjectName("dbDivider")
        divider.setFixedHeight(1)
        root.addWidget(divider)

        recent_title = QLabel("ATIVIDADE RECENTE")
        recent_title.setObjectName("dbCaption")
        root.addWidget(recent_title)

        self.activity_row = QHBoxLayout()
        self.activity_row.setSpacing(12)
        root.addLayout(self.activity_row)

        self._bar_animation = QPropertyAnimation(self.xp_bar, b"value", self)
        self._bar_animation.setDuration(BAR_ANIMATION_MS)
        self._bar_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    # ------------------------------------------------------------------

    def update_data(self, data: HeaderViewData) -> None:
        self.welcome_label.setText(data.welcome_text)
        self.level_badge.setText(data.level_number_text)
        self.level_title_label.setText(data.level_title_text)
        self.xp_value_label.setText(data.xp_value_text)
        self.xp_total_label.setText(data.xp_total_text)
        self.xp_caption.setText(data.xp_caption)
        self.streak_value_label.setText(data.streak_value_text)
        self.streak_hint_label.setText(data.streak_hint_text)

        self._set_bar(int(round(data.xp_progress * BAR_RESOLUTION)))
        self._set_activity(data.recent_xp)

    def _set_bar(self, target: int) -> None:
        target = max(0, min(BAR_RESOLUTION, target))
        self._bar_animation.stop()
        current = self.xp_bar.value()
        # Primeira carga ou nível novo (valor menor): sem animação "para trás".
        if not self._bar_initialized or target <= current:
            self.xp_bar.setValue(target)
            self._bar_initialized = True
            return
        self._bar_animation.setStartValue(current)
        self._bar_animation.setEndValue(target)
        self._bar_animation.start()

    def _set_activity(self, items: tuple[XpActivityViewData, ...]) -> None:
        clear_layout(self.activity_row)
        if not items:
            hint = QLabel("Conclua tarefas, aulas e sessões de foco para ganhar XP.")
            hint.setObjectName("dbEmptyHint")
            self.activity_row.addWidget(hint, 1)
            return
        shown = items[:ACTIVITY_SLOTS]
        for item in shown:
            self.activity_row.addWidget(_XpActivityItem(item), 1)
        for _ in range(ACTIVITY_SLOTS - len(shown)):
            self.activity_row.addStretch(1)