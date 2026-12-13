from __future__ import annotations

import math

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient
from PyQt6.QtWidgets import (
    QAbstractButton,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.widgets.focus import focus_theme as theme

# Reset só pede confirmação se a sessão já passou deste tempo efetivo.
CONFIRM_RESET_AFTER_SECONDS = 60
CONFIRM_AUTO_DISMISS_MS = 6000


class _CircleButton(QAbstractButton):
    """Botão circular com transição suave de hover/pressionado/escala.

    Subclasses só desenham o ícone (`paint_icon`) e escolhem as cores.
    """

    def __init__(self, diameter: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._diameter = diameter
        self.setFixedSize(diameter + 12, diameter + 12)  # folga para brilho/escala
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._hover = 0.0
        self._press = 0.0
        self._hover_anim = self._make_anim(lambda v: self._set("_hover", v), 140)
        self._press_anim = self._make_anim(lambda v: self._set("_press", v), 90)

    def _make_anim(self, setter, duration: int) -> QVariantAnimation:
        anim = QVariantAnimation(self)
        anim.setDuration(duration)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(setter)
        return anim

    def _set(self, name: str, value) -> None:
        setattr(self, name, float(value))
        self.update()

    def _animate(self, anim: QVariantAnimation, target: float, current: float) -> None:
        anim.stop()
        anim.setStartValue(current)
        anim.setEndValue(target)
        anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled():
            self._animate(self._hover_anim, 1.0, self._hover)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate(self._hover_anim, 0.0, self._hover)
        self._animate(self._press_anim, 0.0, self._press)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled():
            self._animate(self._press_anim, 1.0, self._press)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._animate(self._press_anim, 0.0, self._press)
        super().mouseReleaseEvent(event)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    # ---- desenho ----

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = 1.0 + 0.05 * self._hover - 0.07 * self._press
        center = QPointF(self.width() / 2, self.height() / 2)
        painter.translate(center)
        painter.scale(scale, scale)
        radius = self._diameter / 2
        rect = QRectF(-radius, -radius, self._diameter, self._diameter)
        self.paint_button(painter, rect)
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(theme.with_alpha(theme.TEXT, 0.6), 1.5, Qt.PenStyle.DashLine))
            painter.drawEllipse(rect.adjusted(-4, -4, 4, 4))

    def paint_button(self, painter: QPainter, rect: QRectF) -> None:  # pragma: no cover
        raise NotImplementedError


class _ResetButton(_CircleButton):
    """Cancelar sessão: círculo neutro vazado com seta de retorno (↻)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(52, parent)

    def paint_button(self, painter: QPainter, rect: QRectF) -> None:
        enabled = self.isEnabled()
        alpha = 1.0 if enabled else 0.32
        border = theme.lerp_color(theme.with_alpha(theme.TEXT, 0.22), theme.with_alpha(theme.TEXT, 0.55), self._hover)
        fill = theme.with_alpha(theme.TEXT, 0.04 + 0.05 * self._hover)
        painter.setPen(QPen(theme.with_alpha(border, border.alphaF() * alpha), 1.6))
        painter.setBrush(theme.with_alpha(fill, fill.alphaF() * alpha))
        painter.drawEllipse(rect)

        color = theme.with_alpha(theme.lerp_color(theme.TEXT_MUTED, theme.TEXT, self._hover), alpha)
        painter.setPen(QPen(color, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        r = rect.width() * 0.22
        arc = QRectF(-r, -r, 2 * r, 2 * r)
        painter.drawArc(arc, 70 * 16, 290 * 16)
        # ponta da seta no início do arco
        angle = math.radians(70)
        tip = QPointF(r * math.cos(angle), -r * math.sin(angle))
        size = r * 0.62
        head = QPolygonF([tip, QPointF(tip.x() + size, tip.y() - size * 0.25), QPointF(tip.x() + size * 0.25, tip.y() + size)])
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(head)


class _PrimaryButton(_CircleButton):
    """Play/Pause: o ícone faz morph suave entre os dois estados."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(76, parent)
        self._morph = 0.0  # 0 = play, 1 = pause
        self._morph_target = 0.0
        self._morph_anim = QVariantAnimation(self)
        self._morph_anim.setDuration(220)
        self._morph_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._morph_anim.valueChanged.connect(lambda v: self._set("_morph", v))

    def set_playing(self, playing: bool, animate: bool = True) -> None:
        target = 1.0 if playing else 0.0
        if target == self._morph_target:
            return
        self._morph_target = target
        if not animate:
            self._morph_anim.stop()
            self._set("_morph", target)
            return
        self._animate(self._morph_anim, target, self._morph)

    def paint_button(self, painter: QPainter, rect: QRectF) -> None:
        base = theme.lerp_color(theme.BLUE, theme.BLUE.lighter(112), self._hover)
        # brilho externo, mais forte enquanto está tocando
        # (o brilho fica dentro dos limites do widget para não ser cortado)
        glow_radius = rect.width() / 2 + 5
        glow = QRadialGradient(QPointF(0, 0), glow_radius)
        glow.setColorAt(0.82, theme.with_alpha(theme.BLUE, 0.10 + 0.22 * self._morph))
        glow.setColorAt(1.0, theme.with_alpha(theme.BLUE, 0.0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(0, 0), glow_radius, glow_radius)

        painter.setPen(QPen(theme.with_alpha(QColor("#BFD3FF"), 0.55), 1.4))
        painter.setBrush(base)
        painter.drawEllipse(rect)

        # morph: play = dois quadriláteros formando o triângulo; pause = duas barras
        s = rect.width() * 0.17
        play = [
            [(-0.55, -1.0), (0.0, -0.5), (0.0, 0.5), (-0.55, 1.0)],
            [(0.0, -0.5), (1.0, 0.0), (1.0, 0.0), (0.0, 0.5)],
        ]
        pause = [
            [(-0.80, -1.0), (-0.28, -1.0), (-0.28, 1.0), (-0.80, 1.0)],
            [(0.28, -1.0), (0.80, -1.0), (0.80, 1.0), (0.28, 1.0)],
        ]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F4F8FF"))
        shift = 0.12 * (1.0 - self._morph)  # triângulo parece mais centrado
        icon = QPainterPath()
        for quad_play, quad_pause in zip(play, pause):
            points = [
                QPointF(
                    (theme.lerp(px, qx, self._morph) + shift) * s,
                    theme.lerp(py, qy, self._morph) * s,
                )
                for (px, py), (qx, qy) in zip(quad_play, quad_pause)
            ]
            icon.addPolygon(QPolygonF(points))
            icon.closeSubpath()
        # união dos quadriláteros: sem a "costura" clara entre eles
        painter.drawPath(icon.simplified())


class _FinishButton(_CircleButton):
    """Finalizar: círculo PREENCHIDO em verde-água com check (✓)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(52, parent)

    def paint_button(self, painter: QPainter, rect: QRectF) -> None:
        if self.isEnabled():
            fill = theme.lerp_color(theme.CYAN, theme.CYAN.lighter(115), self._hover)
            painter.setPen(QPen(theme.with_alpha(QColor("#D9FFF8"), 0.5), 1.4))
            painter.setBrush(fill)
            icon_color = QColor("#06231F")
        else:
            painter.setPen(QPen(theme.with_alpha(theme.CYAN, 0.18), 1.4, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            icon_color = theme.with_alpha(theme.CYAN, 0.28)
        painter.drawEllipse(rect)

        w = rect.width()
        path = QPainterPath()
        path.moveTo(-w * 0.17, w * 0.01)
        path.lineTo(-w * 0.04, w * 0.14)
        path.lineTo(w * 0.19, -w * 0.12)
        painter.setPen(QPen(icon_color, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


class SessionControlsWidget(QWidget):
    """Reset (esquerda) · Play/Pause (centro) · Finalizar (direita).

    Cada botão tem uma legenda embaixo para que Reset (descarta) e Finalizar
    (grava) nunca sejam confundidos. "Burro": só emite sinais e desenha o que
    `update_data()` manda.
    """

    primary_clicked = pyqtSignal()
    reset_confirmed = pyqtSignal()
    finish_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sessionControls")
        self._elapsed_seconds = 0
        self._is_idle = True

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_buttons_page())
        self._stack.addWidget(self._build_confirm_page())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._stack)

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.setInterval(CONFIRM_AUTO_DISMISS_MS)
        self._dismiss_timer.timeout.connect(self.cancel_confirmation)

        self._fade_effect: QGraphicsOpacityEffect | None = None
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(180)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.valueChanged.connect(self._on_fade_value)
        self._fade.finished.connect(self._on_fade_finished)

        self.update_data(is_running=False, is_paused=False, can_finish=False, elapsed_seconds=0)

    # ---- construção ----

    def _caption_column(self, button: QWidget, caption: QLabel) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(2)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(button, alignment=Qt.AlignmentFlag.AlignHCenter)
        caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        caption.setObjectName("controlCaption")
        column.addWidget(caption, alignment=Qt.AlignmentFlag.AlignHCenter)
        return column

    def _build_buttons_page(self) -> QWidget:
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(26)
        row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._reset_button = _ResetButton()
        self._reset_button.setToolTip("Cancelar a sessão atual (nada é registrado)")
        self._reset_button.clicked.connect(self._on_reset_clicked)
        self._reset_caption = QLabel("Resetar")

        self._primary_button = _PrimaryButton()
        self._primary_button.clicked.connect(self.primary_clicked)
        self._primary_caption = QLabel("Iniciar")

        self._finish_button = _FinishButton()
        self._finish_button.setToolTip("Encerrar agora e registrar o tempo focado até aqui")
        self._finish_button.clicked.connect(self.finish_clicked)
        self._finish_caption = QLabel("Finalizar")

        row.addLayout(self._caption_column(self._reset_button, self._reset_caption))
        row.addLayout(self._caption_column(self._primary_button, self._primary_caption))
        row.addLayout(self._caption_column(self._finish_button, self._finish_caption))
        return page

    def _build_confirm_page(self) -> QWidget:
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        question = QLabel("Descartar sessão?")
        question.setObjectName("confirmQuestion")
        row.addWidget(question)

        discard = QPushButton("Descartar")
        discard.setObjectName("confirmDiscard")
        discard.setCursor(Qt.CursorShape.PointingHandCursor)
        discard.clicked.connect(self._on_discard_confirmed)
        row.addWidget(discard)

        keep = QPushButton("Manter")
        keep.setObjectName("confirmKeep")
        keep.setCursor(Qt.CursorShape.PointingHandCursor)
        keep.clicked.connect(self.cancel_confirmation)
        row.addWidget(keep)

        page.setMinimumHeight(self._primary_button.height() + 22)
        return page

    # ---- API pública ----

    def update_data(self, is_running: bool, is_paused: bool, can_finish: bool, elapsed_seconds: int) -> None:
        self._elapsed_seconds = elapsed_seconds
        self._is_idle = not is_running and not is_paused

        self._primary_button.set_playing(is_running)
        self._primary_caption.setText("Pausar" if is_running else "Retomar" if is_paused else "Iniciar")
        self._reset_button.setEnabled(not self._is_idle)
        self._finish_button.setEnabled(can_finish)
        self._reset_caption.setEnabled(not self._is_idle)
        self._finish_caption.setEnabled(can_finish)
        self._primary_button.setToolTip("Pausar" if is_running else "Retomar" if is_paused else "Iniciar")

        if self._is_idle and self._stack.currentIndex() == 1:
            self.cancel_confirmation()

    def cancel_confirmation(self) -> None:
        self._dismiss_timer.stop()
        self._show_page(0)

    @property
    def is_confirming(self) -> bool:
        return self._stack.currentIndex() == 1

    # ---- eventos internos ----

    def _on_reset_clicked(self) -> None:
        if self._elapsed_seconds >= CONFIRM_RESET_AFTER_SECONDS:
            self._show_page(1)
            self._dismiss_timer.start()
        else:
            self.reset_confirmed.emit()

    def _on_discard_confirmed(self) -> None:
        self.cancel_confirmation()
        self.reset_confirmed.emit()

    def _show_page(self, index: int) -> None:
        if self._stack.currentIndex() == index:
            return
        # Um efeito novo a cada troca: setGraphicsEffect(None) destrói o anterior.
        self._fade.stop()
        effect = QGraphicsOpacityEffect(self._stack)
        effect.setOpacity(0.0)
        self._stack.setGraphicsEffect(effect)
        self._fade_effect = effect
        self._stack.setCurrentIndex(index)
        self._fade.start()

    def _on_fade_value(self, value) -> None:
        if self._fade_effect is not None:
            self._fade_effect.setOpacity(float(value))

    def _on_fade_finished(self) -> None:
        self._stack.setGraphicsEffect(None)
        self._fade_effect = None