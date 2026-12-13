from __future__ import annotations

import math

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PyQt6.QtGui import QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QWidget

from frontend.pyqt_ui.widgets.focus import focus_theme as theme


class IconToolButton(QAbstractButton):
    """Botão de ícone discreto (engrenagem, expandir, recolher), desenhado à mão.

    Evita depender de fontes de emoji ou de arquivos de ícone.
    """

    KINDS = ("gear", "expand", "collapse")

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind
        self.setCheckable(kind == "gear")
        self.setFixedSize(36, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._hover = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_hover)

    def set_kind(self, kind: str) -> None:
        self._kind = kind
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(36, 36)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._fade_to(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._fade_to(0.0)
        super().leaveEvent(event)

    def _fade_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = self.isChecked()
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.with_alpha(theme.BLUE if active else theme.TEXT, 0.22 if active else 0.06 * self._hover * 2))
        painter.drawEllipse(rect)

        color = theme.lerp_color(theme.TEXT_MUTED, theme.TEXT, max(self._hover, 1.0 if active else 0.0))
        pen = QPen(color, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.translate(self.width() / 2, self.height() / 2)
        {"gear": self._paint_gear, "expand": self._paint_expand, "collapse": self._paint_collapse}[self._kind](painter)

        if self.hasFocus():
            painter.resetTransform()
            painter.setPen(QPen(theme.with_alpha(theme.TEXT, 0.5), 1.2, Qt.PenStyle.DashLine))
            painter.drawEllipse(rect.adjusted(-1, -1, 1, 1))

    def _paint_gear(self, painter: QPainter) -> None:
        outer, inner, teeth = 7.6, 5.6, 8
        path = QPainterPath()
        for i in range(teeth * 2):
            angle = math.pi * i / teeth
            radius = outer if i % 2 == 0 else inner
            half = math.pi / teeth * 0.5
            for a, r in ((angle - half * 0.55, radius), (angle + half * 0.55, radius)):
                point = QPointF(math.cos(a) * r, math.sin(a) * r)
                if path.elementCount() == 0:
                    path.moveTo(point)
                else:
                    path.lineTo(point)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawEllipse(QPointF(0, 0), 2.4, 2.4)

    def _paint_expand(self, painter: QPainter) -> None:
        a, b = 8.0, 3.6  # cantos apontando para fora
        for sx in (-1, 1):
            for sy in (-1, 1):
                path = QPainterPath(QPointF(sx * a, sy * b))
                path.lineTo(sx * a, sy * a)
                path.lineTo(sx * b, sy * a)
                painter.drawPath(path)

    def _paint_collapse(self, painter: QPainter) -> None:
        a, b = 8.0, 3.6  # cantos apontando para dentro
        for sx in (-1, 1):
            for sy in (-1, 1):
                path = QPainterPath(QPointF(sx * a, sy * b))
                path.lineTo(sx * b, sy * b)
                path.lineTo(sx * b, sy * a)
                painter.drawPath(path)