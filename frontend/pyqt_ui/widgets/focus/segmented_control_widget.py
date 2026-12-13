from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from frontend.pyqt_ui.styles.fonts import ui_font
from frontend.pyqt_ui.widgets.focus import focus_theme as theme
from PyQt6.QtGui import QFont


class SegmentedControl(QWidget):
    """Seletor segmentado compacto com destaque deslizante (Foco Livre | Pomodoro).

    `set_current()` não emite sinal — só ações do usuário emitem
    `selection_changed(key)`, para a página poder sincronizar sem laço.
    """

    selection_changed = pyqtSignal(str)

    def __init__(self, options: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("segmentedControl")
        self._options = options
        self._index = 0
        self._highlight = 0.0  # posição (em índices) do destaque, animada
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        self._font = ui_font(13, QFont.Weight.DemiBold)
        metrics = QFontMetrics(self._font)
        self._segment_width = max(metrics.horizontalAdvance(label) for _, label in options) + 40
        self.setFixedWidth(self._segment_width * len(options) + 8)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_highlight)

    # ---- API ----

    @property
    def current_key(self) -> str:
        return self._options[self._index][0]

    def set_current(self, key: str, animate: bool = True) -> None:
        for index, (option_key, _label) in enumerate(self._options):
            if option_key == key:
                self._move_to(index, animate)
                return

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width(), self.height())

    # ---- interação ----

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if not self.isEnabled():
            return
        index = int((event.position().x() - 4) // self._segment_width)
        self._select(max(0, min(len(self._options) - 1, index)))

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self._select(max(0, self._index - 1))
        elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self._select(min(len(self._options) - 1, self._index + 1))
        else:
            super().keyPressEvent(event)

    def _select(self, index: int) -> None:
        if index == self._index:
            return
        self._move_to(index, animate=True)
        self.selection_changed.emit(self._options[index][0])

    def _move_to(self, index: int, animate: bool) -> None:
        self._index = index
        self._anim.stop()
        if animate:
            self._anim.setStartValue(self._highlight)
            self._anim.setEndValue(float(index))
            self._anim.start()
        else:
            self._highlight = float(index)
            self.update()

    def _on_highlight(self, value) -> None:
        self._highlight = float(value)
        self.update()

    # ---- desenho ----

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        enabled = self.isEnabled()
        radius = self.height() / 2

        track = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.setBrush(QColor(255, 255, 255, 10))
        painter.drawRoundedRect(track, radius, radius)

        pill = QRectF(4 + self._highlight * self._segment_width, 4, self._segment_width, self.height() - 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.with_alpha(theme.BLUE, 0.95 if enabled else 0.4))
        painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)

        painter.setFont(self._font)
        for index, (_key, label) in enumerate(self._options):
            cell = QRectF(4 + index * self._segment_width, 4, self._segment_width, self.height() - 8)
            closeness = max(0.0, 1.0 - abs(self._highlight - index))  # 1 sob o destaque
            color = theme.lerp_color(theme.TEXT_MUTED, QColor("#FFFFFF"), closeness)
            if not enabled:
                color = theme.with_alpha(color, 0.55)
            painter.setPen(color)
            painter.drawText(cell, Qt.AlignmentFlag.AlignCenter, label)

        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(theme.with_alpha(theme.TEXT, 0.5), 1.2, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(track.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)