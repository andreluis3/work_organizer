"""
Cabeçalho do Dashboard: avatar com anel de progresso, patente, nível e XP.

Widget burro: recebe um HeaderViewData pronto e só desenha. O anel é pintado
com QPainter e "se desenha" na entrada, enquanto a porcentagem sobe contando.
"""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import HeaderViewData
from frontend.pyqt_ui.widgets.dashboard.dashboard_anim import Reveal, ease_out_cubic
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import PALETTE

RING_SIZE = 108
RING_WIDTH = 6.0


class AvatarRing(QWidget):
    """Círculo do avatar (ícone simples por enquanto) com o anel de progresso."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(RING_SIZE, RING_SIZE)
        self._progress = 0.0
        self._factor = 1.0
        self._badge = "Nv 1"

    def set_data(self, progress: float, badge_text: str) -> None:
        self._progress = max(0.0, min(1.0, progress))
        self._badge = badge_text
        self.update()

    def set_factor(self, factor: float) -> None:
        """0 a 1: quanto do anel já foi desenhado na animação de entrada."""
        self._factor = ease_out_cubic(factor)
        self.update()

    def swept_fraction(self) -> float:
        return self._progress * self._factor

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        side = float(RING_SIZE)
        rect = QRectF(RING_WIDTH, RING_WIDTH, side - 2 * RING_WIDTH, side - 2 * RING_WIDTH)

        painter.setPen(QPen(PALETTE["grid"], RING_WIDTH))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(rect)

        fraction = self.swept_fraction()
        if fraction > 0:
            gradient = QConicalGradient(QPointF(side / 2, side / 2), 90)
            gradient.setColorAt(0.0, PALETTE["cyan"])
            gradient.setColorAt(1.0, PALETTE["violet"])
            pen = QPen(QBrush(gradient), RING_WIDTH)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(rect, 90 * 16, int(-fraction * 360 * 16))

        inner = rect.adjusted(10, 10, -10, -10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor("#1B2029")))
        painter.drawEllipse(inner)

        # ícone de pessoa: cabeça + ombros
        icon_pen = QPen(PALETTE["text_muted"], 1.8)
        icon_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(icon_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cx, cy = side / 2, side / 2
        painter.drawEllipse(QPointF(cx, cy - 7), 7.5, 7.5)
        shoulders = QPainterPath()
        shoulders.moveTo(cx - 15, cy + 20)
        shoulders.quadTo(cx, cy - 2, cx + 15, cy + 20)
        painter.drawPath(shoulders)

        font = QFont(self.font())
        font.setPixelSize(12)
        font.setBold(True)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(self._badge) + 16
        pill = QRectF(side - width - 2, side - 24, width, 20)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(PALETTE["cyan"]))
        painter.drawRoundedRect(pill, 10, 10)
        painter.setPen(QColor("#0B0E12"))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, self._badge)
        painter.end()


class _Stat(QWidget):
    def __init__(self, caption: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        label = QLabel(caption)
        label.setObjectName("dbHint")
        self.value = QLabel("0")
        self.value.setObjectName("dbStatValue")
        layout.addWidget(label)
        layout.addWidget(self.value)


class DashboardHeaderWidget(QFrame):
    evolution_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbXpCard")
        self._data: HeaderViewData | None = None

        root = QHBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(24)

        self.ring = AvatarRing()
        root.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignVCenter)

        text = QVBoxLayout()
        text.setSpacing(2)
        caption = QLabel("Patente atual")
        caption.setObjectName("dbHint")
        self.patente_label = QLabel("Novato")
        self.patente_label.setObjectName("dbPatente")
        self.detail_label = QLabel("")
        self.detail_label.setObjectName("dbHint")
        self.detail_label.setTextFormat(Qt.TextFormat.RichText)
        text.addWidget(caption)
        text.addWidget(self.patente_label)
        text.addWidget(self.detail_label)
        root.addLayout(text, 1)

        self.stat_today = _Stat("XP hoje")
        self.stat_week = _Stat("Semana")
        self.stat_total = _Stat("Total")
        for stat in (self.stat_today, self.stat_week, self.stat_total):
            root.addWidget(stat, 0, Qt.AlignmentFlag.AlignVCenter)
            root.addSpacing(8)

        self.evolution_button = QPushButton("Evolução")
        self.evolution_button.setObjectName("dbLinkButton")
        self.evolution_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.evolution_button.clicked.connect(self.evolution_requested)
        root.addWidget(self.evolution_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self._reveal = Reveal(self, self._step, 1400)

    # ------------------------------------------------------------------

    def update_data(self, data: HeaderViewData) -> None:
        self._data = data
        self.patente_label.setText(data.patente_text)
        self.ring.set_data(data.ring_progress, data.level_badge_text)
        self.stat_today.value.setText(data.xp_today_text)
        self.stat_week.value.setText(data.xp_week_text)
        self.stat_total.value.setText(data.xp_total_text)
        self._step(1.0)

    def play(self) -> None:
        self._reveal.play()

    def _step(self, progress: float) -> None:
        self.ring.set_factor(progress)
        data = self._data
        if data is None:
            return
        percent = int(round(data.percent_value * ease_out_cubic(progress)))
        strong = "color:#F3F6FB;font-weight:700"
        text = f"<span style='{strong}'>{percent}%</span> do nível · {data.remaining_text}"
        if data.next_patente_text:
            text += f" <span style='{strong}'>{data.next_patente_text}</span>"
        if data.streak_text:
            text += f" · {data.streak_text}"
        self.detail_label.setText(text)