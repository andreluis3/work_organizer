from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QSizePolicy, QWidget

from frontend.pyqt_ui.styles.fonts import mono_font
from frontend.pyqt_ui.widgets.focus import focus_theme as theme

FLIP_DURATION_MS = 280


class _FlapDigit(QObject):
    """Um dígito do Split-Flap.

    Guarda o caractere atual, o anterior e o progresso da virada (0..1).
    A animação só roda quando o caractere MUDA e é puramente visual: ela não
    conta tempo, só desenha a transição de um valor que já veio da ViewModel.
    """

    changed = pyqtSignal()

    def __init__(self, char: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.current = char
        self.previous = char
        self.progress = 1.0  # 1.0 = parado
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(FLIP_DURATION_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._animation.valueChanged.connect(self._on_value)
        self._animation.finished.connect(self._on_finished)

    @property
    def is_flipping(self) -> bool:
        return self.progress < 1.0

    def set_char(self, char: str, animate: bool = True) -> None:
        if char == self.current:
            return
        self._animation.stop()
        if not animate:
            self.previous = self.current = char
            self.progress = 1.0
            self.changed.emit()
            return
        self.previous = self.current
        self.current = char
        self.progress = 0.0
        self._animation.start()
        self.changed.emit()

    def set_progress_for_preview(self, progress: float) -> None:
        """Congela a virada num ponto (usado por testes/capturas)."""
        self._animation.stop()
        self.progress = progress
        self.changed.emit()

    def _on_value(self, value) -> None:
        self.progress = float(value)
        self.changed.emit()

    def _on_finished(self) -> None:
        self.previous = self.current
        self.progress = 1.0
        self.changed.emit()


class SplitFlapClockWidget(QWidget):
    """Relógio Split-Flap (MM:SS) com anel de progresso fino ao fundo.

    "Burro": só desenha o que `update_data()` manda. Os dígitos viram (rotação
    vertical) apenas quando o valor muda.
    """

    RING_COLOR_FOCUS = theme.CYAN
    RING_COLOR_BREAK = theme.BLUE
    RING_COLOR_PAUSED = QColor("#6F7A8C")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("splitFlapClock")
        self.setMinimumSize(360, 190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._digits: list[_FlapDigit] = []
        self._minute_count = 2
        self._progress = 0.0
        self._is_running = False
        self._is_paused = False
        self._is_break = False
        self._font_cache: tuple[int, QFont] | None = None

        self._build_digits("25:00")

    # ---- API pública ----

    def update_data(
        self,
        timer_text: str,
        progress: float,
        is_running: bool,
        is_paused: bool,
        is_break: bool = False,
    ) -> None:
        self._set_text(timer_text)
        self._progress = max(0.0, min(1.0, progress))
        self._is_running = is_running
        self._is_paused = is_paused
        self._is_break = is_break
        self.setAccessibleDescription(timer_text)
        self.update()

    def text(self) -> str:
        minutes = "".join(d.current for d in self._digits[: self._minute_count])
        seconds = "".join(d.current for d in self._digits[self._minute_count :])
        return f"{minutes}:{seconds}"

    # ---- dígitos ----

    def _build_digits(self, text: str) -> None:
        for digit in self._digits:
            digit.deleteLater()
        minutes, _, seconds = text.partition(":")
        chars = list(minutes) + list(seconds)
        self._minute_count = len(minutes)
        self._digits = [_FlapDigit(ch, self) for ch in chars]
        for digit in self._digits:
            digit.changed.connect(self.update)

    def _set_text(self, text: str) -> None:
        minutes, _, seconds = text.partition(":")
        if len(minutes) != self._minute_count or len(seconds) != 2:
            self._build_digits(text)  # ex.: 99:59 -> 100:00 (raro) — sem animação
            return
        for digit, char in zip(self._digits, list(minutes) + list(seconds)):
            digit.set_char(char, animate=True)

    # ---- layout ----

    def _geometry(self) -> tuple[QRectF, float, float, float, float]:
        """(retângulo do anel, largura da placa, altura da placa, vão, largura dos dois-pontos)."""
        w, h = float(self.width()), float(self.height())
        ring = max(60.0, min(h - 10.0, w * 0.78))
        plate_h = ring * 0.52
        plate_w = plate_h * 0.68
        gap = plate_w * 0.08
        colon_w = plate_w * 0.36
        count = len(self._digits)
        total = count * plate_w + (count - 2) * gap + colon_w
        available = w - 16.0
        if total > available:
            k = available / total
            plate_w, plate_h, gap, colon_w = plate_w * k, plate_h * k, gap * k, colon_w * k
        ring_rect = QRectF((w - ring) / 2, (h - ring) / 2, ring, ring)
        return ring_rect, plate_w, plate_h, gap, colon_w

    def _digit_font(self, plate_h: float) -> QFont:
        pixel_size = max(10, int(plate_h * 0.80))
        if self._font_cache is None or self._font_cache[0] != pixel_size:
            self._font_cache = (pixel_size, mono_font(pixel_size, QFont.Weight.Bold))
        return self._font_cache[1]

    # ---- desenho ----

    def paintEvent(self, event) -> None:  # noqa: N802 - assinatura Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        ring_rect, plate_w, plate_h, gap, colon_w = self._geometry()
        self._paint_ring(painter, ring_rect)

        count = len(self._digits)
        total = count * plate_w + (count - 2) * gap + colon_w
        x = (self.width() - total) / 2
        top = (self.height() - plate_h) / 2
        font = self._digit_font(plate_h)

        for index, digit in enumerate(self._digits):
            if index == self._minute_count:
                self._paint_colon(painter, QRectF(x, top, colon_w, plate_h))
                x += colon_w
            plate = QRectF(x, top, plate_w, plate_h)
            self._paint_digit(painter, digit, plate, font)
            x += plate_w
            is_last_in_group = index == self._minute_count - 1 or index == count - 1
            if not is_last_in_group:
                x += gap

    def _ring_color(self) -> QColor:
        if self._is_paused:
            return self.RING_COLOR_PAUSED
        return self.RING_COLOR_BREAK if self._is_break else self.RING_COLOR_FOCUS

    def _paint_ring(self, painter: QPainter, rect: QRectF) -> None:
        width = max(3.0, rect.width() * 0.016)
        painter.save()
        track = QPen(QColor(255, 255, 255, 18), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(rect)

        if self._progress > 0.0:
            color = self._ring_color()
            span = int(-360 * 16 * self._progress)
            glow = QPen(theme.with_alpha(color, 0.16), width * 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(glow)
            painter.drawArc(rect, 90 * 16, span)
            painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(rect, 90 * 16, span)
        painter.restore()

    def _paint_colon(self, painter: QPainter, rect: QRectF) -> None:
        radius = max(2.5, rect.width() * 0.17)
        cx = rect.center().x()
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.with_alpha(theme.TEXT, 0.92))
        for cy in (rect.center().y() - rect.height() * 0.17, rect.center().y() + rect.height() * 0.17):
            painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.restore()

    # ---- uma placa ----

    def _paint_digit(self, painter: QPainter, digit: _FlapDigit, plate: QRectF, font: QFont) -> None:
        radius = plate.width() * 0.12
        self._paint_drop_shadow(painter, plate, radius)

        progress = digit.progress
        flipping = digit.is_flipping
        top_char = digit.current                      # metade de cima já mostra o novo
        bottom_char = digit.previous if flipping else digit.current  # a de baixo ainda o antigo

        self._paint_half(painter, plate, radius, top_char, font, top=True)
        self._paint_half(painter, plate, radius, bottom_char, font, top=False)

        if flipping:
            if progress < 0.5:
                fold = 1.0 - progress / 0.5           # 1 -> 0: a aba de cima (antiga) desce
                self._paint_shadow_cast(painter, plate, radius, strength=(progress / 0.5) * 0.45)
                self._paint_flap(painter, plate, radius, digit.previous, font, top=True, scale=fold, shade=(1 - fold) * 0.5)
            else:
                unfold = (progress - 0.5) / 0.5       # 0 -> 1: a aba de baixo (nova) se abre
                self._paint_flap(painter, plate, radius, digit.current, font, top=False, scale=unfold, shade=(1 - unfold) * 0.45)

        self._paint_split_line(painter, plate)
        self._paint_edge(painter, plate, radius)

    def _plate_path(self, plate: QRectF, radius: float) -> QPainterPath:
        path = QPainterPath()
        path.addRoundedRect(plate, radius, radius)
        return path

    def _half_rect(self, plate: QRectF, top: bool) -> QRectF:
        half = plate.height() / 2
        return QRectF(plate.left(), plate.top() if top else plate.top() + half, plate.width(), half)

    def _paint_half(self, painter: QPainter, plate: QRectF, radius: float, char: str, font: QFont, top: bool) -> None:
        painter.save()
        painter.setClipRect(self._half_rect(plate, top))
        gradient = QLinearGradient(plate.topLeft(), plate.bottomLeft())
        gradient.setColorAt(0.0, theme.FLAP_TOP)
        gradient.setColorAt(1.0, theme.FLAP_BOTTOM)
        painter.fillPath(self._plate_path(plate, radius), gradient)
        painter.setFont(font)
        painter.setPen(theme.TEXT)
        painter.drawText(plate, Qt.AlignmentFlag.AlignCenter, char)
        painter.restore()

    def _paint_flap(
        self,
        painter: QPainter,
        plate: QRectF,
        radius: float,
        char: str,
        font: QFont,
        top: bool,
        scale: float,
        shade: float,
    ) -> None:
        if scale < 0.02:
            return
        cy = plate.center().y()
        painter.save()
        painter.translate(0, cy)
        painter.scale(1.0, scale)
        painter.translate(0, -cy)
        self._paint_half(painter, plate, radius, char, font, top)
        if shade > 0:
            painter.setClipRect(self._half_rect(plate, top))
            painter.fillPath(self._plate_path(plate, radius), QColor(0, 0, 0, int(255 * min(1.0, shade))))
        painter.restore()

    def _paint_shadow_cast(self, painter: QPainter, plate: QRectF, radius: float, strength: float) -> None:
        """Sombra suave da aba que cai, projetada na metade de baixo."""
        if strength <= 0:
            return
        painter.save()
        painter.setClipRect(self._half_rect(plate, top=False))
        gradient = QLinearGradient(plate.center().x(), plate.center().y(), plate.center().x(), plate.bottom())
        gradient.setColorAt(0.0, QColor(0, 0, 0, int(255 * strength)))
        gradient.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillPath(self._plate_path(plate, radius), gradient)
        painter.restore()

    def _paint_drop_shadow(self, painter: QPainter, plate: QRectF, radius: float) -> None:
        """Sombra discreta sob a placa, para dar profundidade sem pesar."""
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        for spread, alpha in ((7.0, 14), (4.0, 22), (1.5, 34)):
            shadow = plate.adjusted(-spread * 0.4, spread * 0.5, spread * 0.4, spread)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(shadow, radius + spread * 0.3, radius + spread * 0.3)
        painter.restore()

    def _paint_split_line(self, painter: QPainter, plate: QRectF) -> None:
        y = plate.center().y()
        thickness = max(1.6, plate.height() * 0.009)
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(4, 6, 10, 235))
        painter.drawRect(QRectF(plate.left(), y - thickness / 2, plate.width(), thickness))
        painter.setBrush(QColor(255, 255, 255, 12))
        painter.drawRect(QRectF(plate.left(), y + thickness / 2, plate.width(), 1.0))
        # pequenos encaixes nas laterais (dobradiças), sempre dentro da placa
        notch = max(2.0, plate.height() * 0.018)
        painter.setBrush(QColor(4, 6, 10, 235))
        painter.drawEllipse(QPointF(plate.left() + notch * 0.6, y), notch, notch)
        painter.drawEllipse(QPointF(plate.right() - notch * 0.6, y), notch, notch)
        painter.restore()

    def _paint_edge(self, painter: QPainter, plate: QRectF, radius: float) -> None:
        painter.save()
        painter.setPen(QPen(theme.FLAP_EDGE, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(plate.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        painter.restore()