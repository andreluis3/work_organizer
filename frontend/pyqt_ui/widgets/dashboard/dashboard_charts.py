"""
Gráficos do Dashboard (últimos 7 dias): foco em minutos (área suave) e
sessões por dia (barras arredondadas).

Desenhados com QPainter, sem QtCharts: visual limpo e consistente com o tema,
rótulos sempre legíveis, destaque para "hoje" e tooltip ao passar o mouse.

Widget burro: recebe listas já prontas via ChartsViewData e apenas desenha.
Os textos ("1h 20m", "3 sessões") vêm formatados do ViewModel.
"""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import ChartsViewData
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import PALETTE


def _with_alpha(color: QColor, alpha: int) -> QColor:
    result = QColor(color)
    result.setAlpha(max(0, min(255, alpha)))
    return result


class _ChartBase(QWidget):
    """Eixo X com rótulos, grade discreta, hover e estado vazio."""

    PAD_LEFT = 8.0
    PAD_RIGHT = 8.0
    PAD_TOP = 30.0
    PAD_BOTTOM = 30.0

    def __init__(self, accent: QColor, empty_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accent = QColor(accent)
        self._empty_text = empty_text
        self._labels: list[str] = []
        self._values: list[float] = []
        self._texts: list[str] = []
        self._hover = -1

        self.setMouseTracking(True)
        self.setMinimumHeight(210)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # ---- dados ----

    def set_data(self, labels: list[str], values: list[int], texts: list[str]) -> None:
        count = min(len(labels), len(values))
        self._labels = [str(label) for label in labels[:count]]
        self._values = [float(value) for value in values[:count]]
        texts = list(texts[:count])
        texts += [str(int(value)) for value in values[len(texts):count]]
        self._texts = texts
        self._hover = -1
        self.update()

    # ---- geometria ----

    def _plot_rect(self) -> QRectF:
        return QRectF(
            self.PAD_LEFT,
            self.PAD_TOP,
            max(1.0, self.width() - self.PAD_LEFT - self.PAD_RIGHT),
            max(1.0, self.height() - self.PAD_TOP - self.PAD_BOTTOM),
        )

    def _slot_width(self, plot: QRectF) -> float:
        return plot.width() / max(1, len(self._values))

    def _center_x(self, plot: QRectF, index: int) -> float:
        return plot.left() + self._slot_width(plot) * (index + 0.5)

    def _max_value(self) -> float:
        peak = max(self._values, default=0.0)
        return peak * 1.2 if peak > 0 else 1.0

    def _has_data(self) -> bool:
        return any(value > 0 for value in self._values)

    # ---- pintura ----

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        plot = self._plot_rect()
        self._paint_grid(painter, plot)

        if self._values:
            self._paint_series(painter, plot)
            self._paint_x_labels(painter, plot)

        if not self._has_data():
            painter.setPen(PALETTE["text_faint"])
            painter.setFont(self._font(12))
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, self._empty_text)

        painter.end()

    def _paint_series(self, painter: QPainter, plot: QRectF) -> None:  # pragma: no cover
        raise NotImplementedError

    def _paint_grid(self, painter: QPainter, plot: QRectF) -> None:
        for fraction in (0.0, 0.5, 1.0):
            y = plot.bottom() - plot.height() * fraction
            if fraction == 0.0:
                pen = QPen(PALETTE["baseline"], 1.0)
            else:
                pen = QPen(PALETTE["grid"], 1.0, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

    def _paint_x_labels(self, painter: QPainter, plot: QRectF) -> None:
        slot = self._slot_width(plot)
        last = len(self._labels) - 1
        for index, label in enumerate(self._labels):
            is_last = index == last
            painter.setFont(self._font(11, bold=is_last or index == self._hover))
            painter.setPen(
                self._accent if is_last else
                PALETTE["text"] if index == self._hover else
                PALETTE["text_muted"]
            )
            rect = QRectF(
                self._center_x(plot, index) - slot / 2,
                plot.bottom() + 8,
                slot,
                18,
            )
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

    def _font(self, pixel_size: int, bold: bool = False) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(pixel_size)
        font.setBold(bold)
        return font

    # ---- hover ----

    def _index_at(self, x: float) -> int:
        if not self._values:
            return -1
        plot = self._plot_rect()
        index = int((x - plot.left()) // self._slot_width(plot))
        return index if 0 <= index < len(self._values) else -1

    def mouseMoveEvent(self, event) -> None:
        index = self._index_at(event.position().x())
        if index != self._hover:
            self._hover = index
            self.update()
        if index >= 0:
            QToolTip.showText(
                event.globalPosition().toPoint(),
                f"{self._labels[index]} · {self._texts[index]}",
                self,
            )
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = -1
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)


class AreaChart(_ChartBase):
    """Linha suave com área em degradê. O último ponto (hoje) fica em destaque."""

    def _points(self, plot: QRectF) -> list[QPointF]:
        maximum = self._max_value()
        return [
            QPointF(
                self._center_x(plot, index),
                plot.bottom() - (value / maximum) * plot.height(),
            )
            for index, value in enumerate(self._values)
        ]

    def _smooth_path(self, points: list[QPointF], plot: QRectF) -> QPainterPath:
        path = QPainterPath()
        path.moveTo(points[0])
        count = len(points)
        for index in range(count - 1):
            p0 = points[max(index - 1, 0)]
            p1 = points[index]
            p2 = points[index + 1]
            p3 = points[min(index + 2, count - 1)]
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6.0, p1.y() + (p2.y() - p0.y()) / 6.0)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6.0, p2.y() - (p3.y() - p1.y()) / 6.0)
            c1.setY(max(plot.top(), min(plot.bottom(), c1.y())))
            c2.setY(max(plot.top(), min(plot.bottom(), c2.y())))
            path.cubicTo(c1, c2, p2)
        return path

    def _paint_series(self, painter: QPainter, plot: QRectF) -> None:
        points = self._points(plot)
        line = self._smooth_path(points, plot)

        area = QPainterPath(line)
        area.lineTo(points[-1].x(), plot.bottom())
        area.lineTo(points[0].x(), plot.bottom())
        area.closeSubpath()

        gradient = QLinearGradient(0.0, plot.top(), 0.0, plot.bottom())
        gradient.setColorAt(0.0, _with_alpha(self._accent, 88))
        gradient.setColorAt(1.0, _with_alpha(self._accent, 0))
        painter.fillPath(area, QBrush(gradient))

        pen = QPen(self._accent, 2.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(line)

        if 0 <= self._hover < len(points):
            x = points[self._hover].x()
            painter.setPen(QPen(PALETTE["baseline"], 1.0))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))

        last = len(points) - 1
        for index, point in enumerate(points):
            emphasized = index == last or index == self._hover
            if emphasized:
                painter.setPen(QPen(self._accent, 2.2))
                painter.setBrush(QBrush(PALETTE["surface"]))
                painter.drawEllipse(point, 5.0, 5.0)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(_with_alpha(self._accent, 170)))
                painter.drawEllipse(point, 2.6, 2.6)

        for index in {last, self._hover}:
            if 0 <= index < len(points) and self._values[index] > 0:
                painter.setPen(PALETTE["text"] if index == self._hover else self._accent)
                painter.setFont(self._font(11, bold=True))
                slot = self._slot_width(plot)
                rect = QRectF(points[index].x() - slot / 2, points[index].y() - 26, slot, 16)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._texts[index])


class BarChart(_ChartBase):
    """Barras arredondadas com degradê. A barra de hoje (última) fica em destaque."""

    def _paint_series(self, painter: QPainter, plot: QRectF) -> None:
        slot = self._slot_width(plot)
        bar_width = max(10.0, min(slot * 0.46, 38.0))
        maximum = self._max_value()
        last = len(self._values) - 1

        painter.setPen(Qt.PenStyle.NoPen)
        for index, value in enumerate(self._values):
            center = self._center_x(plot, index)
            emphasized = index == last or index == self._hover

            if value <= 0:
                stub = QRectF(center - bar_width / 2, plot.bottom() - 5, bar_width, 5)
                painter.setBrush(QBrush(PALETTE["bar_empty"]))
                painter.drawRoundedRect(stub, 2.5, 2.5)
                continue

            height = max(8.0, (value / maximum) * plot.height())
            rect = QRectF(center - bar_width / 2, plot.bottom() - height, bar_width, height)

            gradient = QLinearGradient(0.0, rect.top(), 0.0, rect.bottom())
            top_alpha = 255 if emphasized else 175
            gradient.setColorAt(0.0, _with_alpha(self._accent, top_alpha))
            gradient.setColorAt(1.0, _with_alpha(self._accent, int(top_alpha * 0.55)))
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(rect, 7.0, 7.0)

            painter.setPen(PALETTE["text"] if emphasized else PALETTE["text_muted"])
            painter.setFont(self._font(11, bold=emphasized))
            label_rect = QRectF(center - slot / 2, rect.top() - 20, slot, 16)
            painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, str(int(value)))
            painter.setPen(Qt.PenStyle.NoPen)


class _ChartCard(QFrame):
    def __init__(self, title: str, chart: _ChartBase, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbCard")
        self.chart = chart

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 14)
        root.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(12)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("dbSectionTitle")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("dbChartSummary")
        header.addWidget(self.summary_label)
        root.addLayout(header)

        root.addWidget(chart, 1)

    def set_summary(self, text: str) -> None:
        self.summary_label.setText(text)


class DashboardChartsWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        self.minutes_chart = AreaChart(PALETTE["cyan"], "Sem foco registrado ainda")
        self.sessions_chart = BarChart(PALETTE["violet"], "Sem sessões registradas ainda")

        self.minutes_card = _ChartCard("Foco da semana", self.minutes_chart)
        self.sessions_card = _ChartCard("Sessões por dia", self.sessions_chart)

        root.addWidget(self.minutes_card, 3)
        root.addWidget(self.sessions_card, 2)

    def update_data(self, data: ChartsViewData) -> None:
        self.minutes_chart.set_data(data.week_labels, data.week_minutes, data.week_minutes_text)
        self.sessions_chart.set_data(data.week_labels, data.week_sessions, data.week_sessions_text)
        self.minutes_card.set_summary(data.minutes_summary)
        self.sessions_card.set_summary(data.sessions_summary)