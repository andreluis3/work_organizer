from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from PyQt6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget

from frontend.pyqt_ui.widgets.focus import focus_theme as theme

COUNT_UP_MS = 750
_WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


class AnimatedNumber(QObject):
    """Inteiro que "conta" até o valor-alvo (contagem animada das métricas)."""

    value_changed = pyqtSignal(int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._value = 0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(COUNT_UP_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_value)

    @property
    def value(self) -> int:
        return self._value

    def set_target(self, target: int, animate: bool = True) -> None:
        target = int(target)
        if not animate:
            self._animation.stop()
            self._set(target)
            return
        if self._animation.state() == QVariantAnimation.State.Running and self._animation.endValue() == target:
            return
        if target == self._value and self._animation.state() != QVariantAnimation.State.Running:
            return
        self._animation.stop()
        self._animation.setStartValue(self._value)
        self._animation.setEndValue(target)
        self._animation.start()

    def reset(self) -> None:
        """Volta a 0 sem animar (para a contagem recomeçar ao carregar a tela)."""
        self._animation.stop()
        self._set(0)

    def _on_value(self, value) -> None:
        self._set(int(round(value)))

    def _set(self, value: int) -> None:
        if value != self._value:
            self._value = value
            self.value_changed.emit(value)
        elif value == 0:
            self.value_changed.emit(value)


class SparklineWidget(QWidget):
    """Linha suave com área preenchida: minutos focados nos últimos 7 dias."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sparkline")
        self.setMinimumHeight(44)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._values: tuple[int, ...] = ()
        self._reveal = 1.0
        self._reveal_anim = QVariantAnimation(self)
        self._reveal_anim.setDuration(COUNT_UP_MS)
        self._reveal_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._reveal_anim.setStartValue(0.0)
        self._reveal_anim.setEndValue(1.0)
        self._reveal_anim.valueChanged.connect(self._on_reveal)

    def set_values(self, values: tuple[int, ...], animate: bool = False) -> None:
        values = tuple(int(v) for v in values)
        if values == self._values and not animate:
            return
        self._values = values
        self._update_tooltip()
        if animate:
            self._reveal_anim.stop()
            self._reveal = 0.0
            self._reveal_anim.start()
        self.update()

    def replay(self) -> None:
        self.set_values(self._values, animate=True)

    def _on_reveal(self, value) -> None:
        self._reveal = float(value)
        self.update()

    def _update_tooltip(self) -> None:
        if not self._values:
            self.setToolTip("")
            return
        today = date.today()
        lines = []
        for offset, minutes in enumerate(self._values):
            day = today - timedelta(days=len(self._values) - 1 - offset)
            lines.append(f"{_WEEKDAYS[day.weekday()]} {day:%d/%m} · {theme.format_minutes(minutes)}")
        self.setToolTip("\n".join(lines))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect()).adjusted(3, 6, -3, -4)
        values = self._values or (0,) * 7
        peak = max(values)
        if len(values) < 2:
            return

        step = rect.width() / (len(values) - 1)
        points = []
        for index, value in enumerate(values):
            ratio = (value / peak) if peak > 0 else 0.0
            ratio *= self._reveal
            points.append(QPointF(rect.left() + index * step, rect.bottom() - ratio * rect.height()))

        line = QPainterPath(points[0])
        for before, after in zip(points, points[1:]):
            mid = (before.x() + after.x()) / 2
            line.cubicTo(QPointF(mid, before.y()), QPointF(mid, after.y()), after)

        area = QPainterPath(line)
        area.lineTo(points[-1].x(), rect.bottom() + 2)
        area.lineTo(points[0].x(), rect.bottom() + 2)
        area.closeSubpath()
        fill = QLinearGradient(0, rect.top(), 0, rect.bottom())
        fill.setColorAt(0.0, theme.with_alpha(theme.BLUE, 0.34 if peak > 0 else 0.0))
        fill.setColorAt(1.0, theme.with_alpha(theme.BLUE, 0.0))
        painter.fillPath(area, fill)

        color = theme.BLUE if peak > 0 else theme.with_alpha(theme.TEXT, 0.18)
        painter.setPen(QPen(color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(line)

        if peak > 0:
            tip = points[-1]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.with_alpha(theme.BLUE, 0.28))
            painter.drawEllipse(tip, 6.0, 6.0)
            painter.setBrush(QColor("#EAF1FF"))
            painter.drawEllipse(tip, 3.0, 3.0)


class _MetricCard(QFrame):
    """Card com título, valor grande (animado) e linha de apoio opcional."""

    def __init__(
        self,
        title: str,
        formatter: Callable[[int], str],
        subtitle_formatter: Callable[[int], str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("metricCard")
        self._formatter = formatter
        self._subtitle_formatter = subtitle_formatter

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(2)

        title_label = QLabel(title)
        title_label.setObjectName("metricTitle")
        layout.addWidget(title_label)

        self._value_label = QLabel(formatter(0))
        self._value_label.setObjectName("metricValue")
        layout.addWidget(self._value_label)

        self._subtitle_label = QLabel("")
        self._subtitle_label.setObjectName("metricSubtitle")
        self._subtitle_label.setVisible(subtitle_formatter is not None)
        layout.addWidget(self._subtitle_label)

        self._number = AnimatedNumber(self)
        self._number.value_changed.connect(self._on_number)
        self._secondary = AnimatedNumber(self)
        self._secondary.value_changed.connect(self._on_secondary)
        self._on_secondary(0)

    def add_widget(self, widget: QWidget) -> None:
        self.layout().addWidget(widget)

    def set_values(self, primary: int, secondary: int = 0, animate: bool = True) -> None:
        self._number.set_target(primary, animate)
        self._secondary.set_target(secondary, animate)

    def reset_display(self) -> None:
        self._number.reset()
        self._secondary.reset()

    def _on_number(self, value: int) -> None:
        self._value_label.setText(self._formatter(value))

    def _on_secondary(self, value: int) -> None:
        if self._subtitle_formatter is not None:
            self._subtitle_label.setText(self._subtitle_formatter(value))


class MetricsPanelWidget(QFrame):
    """Painel 'burro': recebe valores prontos e só atualiza os cards.

    Os números contam de 0 até o valor real ao carregar a tela
    (`reset_display()` + `update_data()`); depois só animam quando mudam.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("metricsPanel")
        self.setMinimumWidth(170)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QLabel("MÉTRICAS")
        header.setObjectName("panelHeader")
        layout.addWidget(header)

        self._total_card = _MetricCard("Tempo total de foco", theme.format_minutes)
        self._sparkline = SparklineWidget()
        self._total_card.add_widget(self._sparkline)
        caption = QLabel("Últimos 7 dias")
        caption.setObjectName("metricCaption")
        self._total_card.add_widget(caption)
        layout.addWidget(self._total_card)

        self._sessions_card = _MetricCard("Sessões concluídas", str)
        layout.addWidget(self._sessions_card)

        self._today_card = _MetricCard(
            "Hoje",
            lambda n: f"{n} {'sessão' if n == 1 else 'sessões'}",
            lambda minutes: f"{theme.format_minutes(minutes)} focados",
        )
        layout.addWidget(self._today_card)
        layout.addStretch(1)

    def update_data(
        self,
        total_minutes: int,
        completed_sessions: int,
        today_sessions: int,
        today_minutes: int,
        week_minutes: tuple[int, ...],
    ) -> None:
        self._total_card.set_values(total_minutes)
        self._sessions_card.set_values(completed_sessions)
        self._today_card.set_values(today_sessions, today_minutes)
        self._sparkline.set_values(week_minutes)

    def reset_display(self) -> None:
        """Zera os contadores na tela; o próximo update_data() conta até o valor real."""
        for card in (self._total_card, self._sessions_card, self._today_card):
            card.reset_display()
        self._sparkline.set_values(self._sparkline._values, animate=True)